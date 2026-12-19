"""Автоматические интеграционные тесты интерфейса для MainWindow, Canvas, Sidebar, Inspector, Simulator и диалогов."""

from __future__ import annotations

from pathlib import Path
import sys

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.core.models import DocumentTransform, FillSettings, OptimizationSettings, WorkflowMode
from app.ui.dialogs.calibration_wizard import PenCalibrationWizard
from app.ui.dialogs.resize_dialog import ResizeDrawingDialog
from app.ui.dialogs.settings_dialog import SettingsDialog
from app.ui.dialogs.validation_dialog import ValidationAndGcodeDialog
from app.ui.main_window import MainWindow


EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv[:1])
    return app


def test_main_window_startup_and_pipeline(qapp):
    win = MainWindow(check_recovery=False, synchronous_pipeline=True)
    win.show()
    qapp.processEvents()

    # Должна быть загружена калибровочная мишень по умолчанию
    assert win.project.svg_document is not None
    assert len(win.project.toolpath_moves) > 0
    assert "G21" in win.current_gcode
    assert "G90" in win.current_gcode

    # Проверка загрузки квадрата 20x20 мм через метод UI
    win.load_svg_file(str(EXAMPLES_DIR / "01_square_20x20mm.svg"), mark_dirty=False)
    assert abs(win.current_stats.drawing_width_mm - 20.0) < 1e-2
    assert abs(win.current_stats.drawing_height_mm - 20.0) < 1e-2

    # Проверка отмены / повтора (Undo / Redo) для трансформации
    old_x = win.project.doc_transform.pos_x_mm
    new_t = DocumentTransform.from_dict(win.project.doc_transform.to_dict())
    new_t.pos_x_mm = 55.0
    win._on_inspector_transform_changed(new_t)
    assert abs(win.project.doc_transform.pos_x_mm - 55.0) < 1e-3
    assert win.undo_stack.canUndo()

    win.undo_stack.undo()
    assert abs(win.project.doc_transform.pos_x_mm - old_x) < 1e-3

    win.undo_stack.redo()
    assert abs(win.project.doc_transform.pos_x_mm - 55.0) < 1e-3

    # Проверка кнопок центрирования на столе и выравнивания по безопасной зоне
    win.action_center_on_plate()
    assert abs(win.project.doc_transform.pos_x_mm - 80.0) < 1e-2
    win.action_align_safe_origin()
    assert abs(win.project.doc_transform.pos_x_mm - win.project.machine_profile.usable_min_x) < 1e-2

    # Проверка смены режима заливки и оптимизации
    win._on_fill_settings_changed(FillSettings(mode="hatch", hatch_spacing_mm=2.0))
    win._on_optimization_settings_changed(OptimizationSettings(strategy="min_travel_2opt"))
    win._on_workflow_mode_changed(WorkflowMode.STANDARD_GCODE)
    assert len(win.project.toolpath_moves) > 0

    # Проверка элементов управления панели симулятора
    win.simulator_bar.on_step_forward()
    assert win.simulator_bar.simulator.state.current_move_index == 1
    win.simulator_bar.on_restart()
    assert win.simulator_bar.simulator.state.current_move_index == 0
    win.simulator_bar.on_exit_simulation_view()

    win.close()


def test_dialogs_instantiation_and_logic(qapp):
    win = MainWindow(check_recovery=False, synchronous_pipeline=True)

    # 1. Мастер калибровки пера (6 шагов)
    wiz = PenCalibrationWizard(win.project.pen_profile, win.project.machine_profile, win)
    assert wiz.stack.count() == 6
    for step_idx in range(5):
        assert wiz.stack.currentIndex() == step_idx
        wiz._go_next()
    assert wiz.stack.currentIndex() == 5
    wiz.spn_draw_z.setValue(14.5)
    wiz.spn_up_z.setValue(19.0)
    wiz._go_next()  # Шаг 6 -> принять и отметить как откалиброванное
    cal_pen = wiz.calibrated_pen()
    assert cal_pen.is_calibrated
    assert abs(cal_pen.drawing_z_mm - 14.5) < 1e-3

    # 2. Диалог проверки безопасности и инспектора G-Code
    val_dlg = ValidationAndGcodeDialog(win.current_validation, win.current_gcode, initial_tab=0, parent=win)
    assert val_dlg.report is not None
    val_dlg.close()

    # 3. Диалог настроек
    set_dlg = SettingsDialog(win.settings_manager.settings, win.profile_manager, parent=win)
    idx_slate = set_dlg.cmb_theme.findData("slate_engineering")
    assert idx_slate >= 0
    set_dlg.cmb_theme.setCurrentIndex(idx_slate)
    set_dlg._on_save()
    assert set_dlg.settings.theme == "slate_engineering"
    set_dlg.close()

    # 4. Диалог изменения размеров и компоновки
    nb = win.project.svg_document.compute_native_bounds()
    resize_dlg = ResizeDrawingDialog(
        current_bounds=win.current_drawing_bounds,
        native_bounds=nb,
        current_transform=win.project.doc_transform,
        machine=win.project.machine_profile,
        parent=win,
    )
    assert resize_dlg.tabs.count() == 3

    # Вкладка 1: Режим размеров
    resize_dlg.spn_width.setValue(76.0)
    assert abs(resize_dlg.spn_width.value() - 76.0) < 1e-2
    assert resize_dlg.target_width == 76.0

    # Вкладка 2: Режим процентов
    resize_dlg.spn_pct_uniform.setValue(150.0)
    assert abs(resize_dlg.spn_pct_uniform.value() - 150.0) < 1e-2

    # Вкладка 3: Режим пресетов
    resize_dlg._on_preset_selected(0)  # Безопасная зона 150x150
    res_t = resize_dlg.result_transform()
    assert res_t is not None
    assert res_t.scale_x > 0
    assert res_t.scale_y > 0
    resize_dlg.close()

    win.close()


def test_ui_comprehensive_button_and_shortcut_behavior(qapp, monkeypatch):
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QMessageBox

    win = MainWindow(check_recovery=False, synchronous_pipeline=True)
    win.show()
    qapp.processEvents()

    # 1. Горячие клавиши масштабирования холста (+, -, =)
    initial_zoom = win.canvas.zoom_px_per_mm
    evt_plus = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Plus, Qt.KeyboardModifier.NoModifier)
    win.canvas.keyPressEvent(evt_plus)
    assert win.canvas.zoom_px_per_mm > initial_zoom

    evt_minus = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Minus, Qt.KeyboardModifier.NoModifier)
    win.canvas.keyPressEvent(evt_minus)
    assert abs(win.canvas.zoom_px_per_mm - initial_zoom) < 1e-2

    evt_equal = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Equal, Qt.KeyboardModifier.NoModifier)
    win.canvas.keyPressEvent(evt_equal)
    assert win.canvas.zoom_px_per_mm > initial_zoom

    # 2. CRUD профилей принтера (дублирование, переименование, защита от удаления)
    sb = win.left_sidebar
    orig_count = len(win.profile_manager.machines)
    sb._on_duplicate_machine()
    assert len(win.profile_manager.machines) == orig_count + 1
    dup_m = sb.current_machine_profile()
    assert "(Copy)" in dup_m.name or "(Копия)" in dup_m.name

    # Переименование
    win.profile_manager.rename_machine(dup_m.id, "Custom Mini Unit 2")
    sb.refresh_profiles_ui(select_machine_id=dup_m.id)
    assert sb.current_machine_profile().name == "Custom Mini Unit 2"

    # Удаление пользовательского принтера
    sb._on_delete_machine()
    assert len(win.profile_manager.machines) == orig_count

    # Проверка, что профиль по умолчанию bambu_a1_mini нельзя удалить
    default_m = win.profile_manager.get_default_machine()
    assert not win.profile_manager.delete_machine(default_m.id)

    # 3. Состояния панели симулятора на пустом проекте
    win.action_new_project()
    qapp.processEvents()
    assert not win.simulator_bar.btn_play_pause.isEnabled()
    assert not win.simulator_bar.slider_progress.isEnabled()
    assert not win.simulator_bar.btn_restart.isEnabled()

    # 4. Безопасное предупреждение при экспорте пустого проекта без траекторий
    warn_calls = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, msg: warn_calls.append(title))

    win.action_export_gcode()
    win.action_export_3mf()
    win.action_export_optimized_svg()
    win.action_export_report()
    win.action_export_preview_png()

    assert len(warn_calls) == 5
    assert all("Нет данных для экспорта" in t for t in warn_calls)

    # 5. Пропорциональное редактирование ширины/высоты в правом инспекторе
    win.load_svg_file(str(EXAMPLES_DIR / "01_square_20x20mm.svg"), mark_dirty=False)
    insp = win.right_inspector
    old_w = insp.spn_width.value()
    insp._on_width_edited(40.0)
    assert abs(insp.spn_scale_x.value() - 2.0) < 1e-2
    assert abs(insp.spn_scale_y.value() - 2.0) < 1e-2

    win.close()


def test_canvas_smooth_dragging_and_batched_paint(qapp):
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtCore import QEvent, QPointF

    win = MainWindow(check_recovery=False, synchronous_pipeline=True)
    win.show()
    qapp.processEvents()

    win.load_svg_file(str(EXAMPLES_DIR / "01_square_20x20mm.svg"), mark_dirty=False)
    qapp.processEvents()

    canvas = win.canvas
    initial_t = win.project.doc_transform
    initial_x = initial_t.pos_x_mm
    initial_y = initial_t.pos_y_mm

    # Поиск экранной координаты внутри границ рисунка
    b = canvas.drawing_bounds
    center_screen = canvas.mm_to_screen(b.center_x, b.center_y)

    # 1. Нажатие кнопки мыши внутри границ рисунка
    press_event = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        center_screen,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    canvas.mousePressEvent(press_event)
    assert canvas._is_dragging_drawing

    # 2. Перемещение мыши на 10 мм вправо и 10 мм вверх
    delta_x_px = 10.0 * canvas.zoom_px_per_mm
    delta_y_px = -10.0 * canvas.zoom_px_per_mm  # экранная ось Y инвертирована
    move_screen = QPointF(center_screen.x() + delta_x_px, center_screen.y() + delta_y_px)

    move_event = QMouseEvent(
        QEvent.Type.MouseMove,
        move_screen,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    canvas.mouseMoveEvent(move_event)

    # Проверка, что смещение перетаскивания в мм составляет около (+10, +10)
    assert abs(canvas._drag_delta_mm[0] - 10.0) < 0.2
    assert abs(canvas._drag_delta_mm[1] - 10.0) < 0.2

    # Проверка плавного обновления предпросмотра в инспекторе без пересчёта конвейера
    assert abs(win.right_inspector.spn_pos_x.value() - (initial_x + 10.0)) < 0.2
    assert abs(win.right_inspector.spn_pos_y.value() - (initial_y + 10.0)) < 0.2

    # 3. Отпускание кнопки мыши
    release_event = QMouseEvent(
        QEvent.Type.MouseButtonRelease,
        move_screen,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    canvas.mouseReleaseEvent(release_event)
    assert not canvas._is_dragging_drawing
    assert canvas._drag_delta_mm == (0.0, 0.0)

    # Проверка обновления трансформации проекта и регистрации команды отмены
    assert abs(win.project.doc_transform.pos_x_mm - (initial_x + 10.0)) < 0.2
    assert abs(win.project.doc_transform.pos_y_mm - (initial_y + 10.0)) < 0.2
    assert win.undo_stack.count() >= 1

    # Отмена (Undo)
    win.undo_stack.undo()
    assert abs(win.project.doc_transform.pos_x_mm - initial_x) < 1e-3

    win.close()


def test_canvas_interactive_corner_resize_tool(qapp):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent
    from app.ui.canvas import CanvasTool

    win = MainWindow(check_recovery=False, synchronous_pipeline=True)
    win.show()
    qapp.processEvents()

    canvas = win.canvas
    assert canvas.btn_resize_tool is not None
    assert canvas.btn_resize_tool.isCheckable()

    # 1. Активация инструмента изменения размера через кнопку
    canvas.btn_resize_tool.click()
    assert canvas.active_tool == CanvasTool.RESIZE
    assert canvas.btn_resize_tool.isChecked()

    # 2. Проверка переключения режимов: пропорциональный и произвольный
    assert canvas.is_proportional_scale is True
    canvas.set_proportional_scaling(False)
    assert canvas.is_proportional_scale is False
    assert not win.right_inspector.chk_lock_aspect.isChecked()

    canvas.set_proportional_scaling(True)
    assert canvas.is_proportional_scale is True
    assert win.right_inspector.chk_lock_aspect.isChecked()

    # 3. Определение угловых маркеров
    handles = canvas._get_handles()
    assert "TL" in handles and "TR" in handles and "BL" in handles and "BR" in handles
    tr_pt = handles["TR"]
    assert canvas._hit_test_handle(tr_pt) == "TR"

    # 4. Интерактивное перетаскивание угла (увеличение за верхний правый маркер TR)
    initial_w = win.current_stats.drawing_width_mm
    old_scale_x = win.project.doc_transform.scale_x

    press_ev = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        tr_pt,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    canvas.mousePressEvent(press_ev)
    assert canvas._is_resizing_drawing is True
    assert canvas._resize_handle == "TR"

    # Перетаскивание TR на 20 мм вправо (+X) и 20 мм вверх (+Y)
    dx_px = 20.0 * canvas.zoom_px_per_mm
    dy_px = -20.0 * canvas.zoom_px_per_mm
    drag_pt = QPointF(tr_pt.x() + dx_px, tr_pt.y() + dy_px)

    move_ev = QMouseEvent(
        QEvent.Type.MouseMove,
        drag_pt,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    canvas.mouseMoveEvent(move_ev)
    assert canvas._resize_preview_bounds is not None
    assert canvas._resize_preview_bounds.width > initial_w

    # Отпускание
    release_ev = QMouseEvent(
        QEvent.Type.MouseButtonRelease,
        drag_pt,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    canvas.mouseReleaseEvent(release_ev)
    assert not canvas._is_resizing_drawing
    assert win.project.doc_transform.scale_x > old_scale_x

    # Проверка отмены (Undo)
    assert win.undo_stack.canUndo()
    win.undo_stack.undo()
    assert abs(win.project.doc_transform.scale_x - old_scale_x) < 1e-3

    win.close()
