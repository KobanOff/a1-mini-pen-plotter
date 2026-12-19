"""6-шаговый мастер калибровки пера для Bambu Lab A1 Mini (Раздел 6)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.machine.a1_mini import MachineProfile
from app.machine.profiles import PenProfile


class PenCalibrationWizard(QDialog):
    """Пошагово проводит пользователя через установку держателя пера, настройку высоты касания Z, высоты подъёма, пробный рисунок и сохранение профиля."""

    def __init__(
        self,
        pen: PenProfile,
        machine: MachineProfile,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Мастер калибровки пера A1 Mini (6 шагов)")
        self.resize(680, 540)

        self.pen = PenProfile.from_dict(pen.to_dict())
        self.machine = machine

        self._build_ui()
        self._update_step_header()

    def _build_ui(self) -> None:
        vbox = QVBoxLayout(self)
        vbox.setContentsMargins(16, 16, 16, 16)
        vbox.setSpacing(12)

        # Баннер заголовка
        hdr_card = QFrame(self)
        hdr_card.setObjectName("SectionCard")
        h_layout = QVBoxLayout(hdr_card)
        h_layout.setContentsMargins(12, 10, 12, 10)

        self.lbl_step_title = QLabel("Шаг 1 из 6 — Установка держателя пера", hdr_card)
        self.lbl_step_title.setObjectName("AppTitleLabel")
        h_layout.addWidget(self.lbl_step_title)

        self.lbl_safety_banner = QLabel(
            "КРИТИЧЕСКОЕ ПРАВИЛО БЕЗОПАСНОСТИ: Никогда не считайте, что Z = 0.00 мм соответствует касанию бумаги! "
            "Реальную геометрию держателя и физические зазоры необходимо проверить вручную на вашем A1 Mini.",
            hdr_card,
        )
        self.lbl_safety_banner.setStyleSheet("color: #F59E0B; font-weight: 600;")
        self.lbl_safety_banner.setWordWrap(True)
        h_layout.addWidget(self.lbl_safety_banner)
        vbox.addWidget(hdr_card)

        # Стек из 6 шагов
        self.stack = QStackedWidget(self)
        self.stack.addWidget(self._build_step1_mount())
        self.stack.addWidget(self._build_step2_tip_position())
        self.stack.addWidget(self._build_step3_contact_z())
        self.stack.addWidget(self._build_step4_lifted_z())
        self.stack.addWidget(self._build_step5_test_move())
        self.stack.addWidget(self._build_step6_save())
        vbox.addWidget(self.stack, 1)

        # Нижняя панель навигации
        nav = QHBoxLayout()
        btn_cancel = QPushButton("Отмена", self)
        btn_cancel.clicked.connect(self.reject)
        nav.addWidget(btn_cancel)
        nav.addStretch(1)

        self.btn_back = QPushButton("← Назад", self)
        self.btn_back.clicked.connect(self._go_prev)
        nav.addWidget(self.btn_back)

        self.btn_next = QPushButton("Далее →", self)
        self.btn_next.setObjectName("PrimaryButton")
        self.btn_next.clicked.connect(self._go_next)
        nav.addWidget(self.btn_next)

        vbox.addLayout(nav)

    def _build_step1_mount(self) -> QWidget:
        page = QFrame()
        page.setObjectName("SectionCard")
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(16, 16, 16, 16)
        vbox.setSpacing(10)

        lbl = QLabel(
            "1. Установка физического держателя пера\n\n"
            "• Выгрузите филамент из экструдера Bambu Lab A1 Mini и убедитесь, что сопло и стол полностью остыли (0 °C).\n\n"
            "• Надёжно закрепите кронштейн держателя пера на печатающей головке A1 Mini.\n\n"
            "• Закрепите ровный лист бумаги на пластине PEI 180 × 180 мм тонким малярным скотчем "
            "(не используйте толстые канцелярские зажимы, которые могут задеть портал оси X или очиститель сопла).\n\n"
            "• Выполните парковку осей на экране A1 Mini (Управление → Домой / Home) ДО того, как опустите ручку в зажим.",
            page,
        )
        lbl.setWordWrap(True)
        vbox.addWidget(lbl)

        self.chk_step1_done = QCheckBox(
            "Я выгрузил филамент, закрепил держатель пера и проверил свободный ход над столом.",
            page,
        )
        self.chk_step1_done.setChecked(True)
        vbox.addWidget(self.chk_step1_done)
        vbox.addStretch(1)
        return page

    def _build_step2_tip_position(self) -> QWidget:
        page = QFrame()
        page.setObjectName("SectionCard")
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(16, 16, 16, 16)
        vbox.setSpacing(10)

        lbl = QLabel(
            "2. Проверка положения кончика пера и смещения по XY\n\n"
            "• Поднимите ось Z на экране принтера минимум до Z = 35 мм.\n\n"
            "• Вставьте ручку в держатель так, чтобы её кончик выступал ниже сопла экструдера (обычно на 4–8 мм ниже кончика сопла) — "
            "так сопло гарантированно не поцарапает бумагу.\n\n"
            "• Замерьте или проверьте горизонтальное смещение X/Y от центра сопла до кончика пера:",
            page,
        )
        lbl.setWordWrap(True)
        vbox.addWidget(lbl)

        form = QFormLayout()
        self.spn_tip_diam = QDoubleSpinBox(page)
        self.spn_tip_diam.setRange(0.05, 10.0)
        self.spn_tip_diam.setDecimals(2)
        self.spn_tip_diam.setSuffix(" мм")
        self.spn_tip_diam.setValue(self.pen.tip_diameter_mm)

        self.spn_off_x = QDoubleSpinBox(page)
        self.spn_off_x.setRange(-60.0, 60.0)
        self.spn_off_x.setDecimals(2)
        self.spn_off_x.setSuffix(" мм")
        self.spn_off_x.setValue(self.pen.x_offset_mm)

        self.spn_off_y = QDoubleSpinBox(page)
        self.spn_off_y.setRange(-60.0, 60.0)
        self.spn_off_y.setDecimals(2)
        self.spn_off_y.setSuffix(" мм")
        self.spn_off_y.setValue(self.pen.y_offset_mm)

        form.addRow("Диаметр наконечника:", self.spn_tip_diam)
        form.addRow("Точное смещение пера X:", self.spn_off_x)
        form.addRow("Точное смещение пера Y:", self.spn_off_y)
        vbox.addLayout(form)
        vbox.addStretch(1)
        return page

    def _build_step3_contact_z(self) -> QWidget:
        page = QFrame()
        page.setObjectName("SectionCard")
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(16, 16, 16, 16)
        vbox.setSpacing(10)

        lbl = QLabel(
            "3. Поиск точной высоты касания (Высота рисования Z)\n\n"
            "• Переместите печатающую головку в центр стола (X = 90 мм, Y = 90 мм) через сенсорный экран принтера.\n\n"
            "• Медленно опускайте ось Z шагами по 1.0 мм, а затем по 0.1 мм, слегка покачивая лист бумаги.\n\n"
            "• Остановитесь, как только кончик пера уверенно коснётся бумаги и оставит след (или сожмёт пружинный держатель на ~0.5–1.0 мм).\n\n"
            "• Считайте точное значение Z с экрана A1 Mini и введите его ниже (НИКОГДА не ставьте Z = 0):",
            page,
        )
        lbl.setWordWrap(True)
        vbox.addWidget(lbl)

        form = QFormLayout()
        self.spn_draw_z = QDoubleSpinBox(page)
        self.spn_draw_z.setRange(0.5, 150.0)
        self.spn_draw_z.setDecimals(2)
        self.spn_draw_z.setSingleStep(0.1)
        self.spn_draw_z.setSuffix(" мм")
        self.spn_draw_z.setValue(self.pen.drawing_z_mm)
        self.spn_draw_z.valueChanged.connect(self._on_draw_z_changed)

        self.spn_pen_down_z = QDoubleSpinBox(page)
        self.spn_pen_down_z.setRange(0.5, 150.0)
        self.spn_pen_down_z.setDecimals(2)
        self.spn_pen_down_z.setSingleStep(0.1)
        self.spn_pen_down_z.setSuffix(" мм")
        self.spn_pen_down_z.setValue(self.pen.pen_down_z_mm)

        form.addRow("Измеренная высота рисования Z:", self.spn_draw_z)
        form.addRow("Высота касания Z (Pen-Down):", self.spn_pen_down_z)
        vbox.addLayout(form)
        vbox.addStretch(1)
        return page

    def _build_step4_lifted_z(self) -> QWidget:
        page = QFrame()
        page.setObjectName("SectionCard")
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(16, 16, 16, 16)
        vbox.setSpacing(10)

        lbl = QLabel(
            "4. Настройка безопасной высоты подъёма (Высота подъёма Z)\n\n"
            "• Установите высоту подъёма пера (Pen-Up Z) так, чтобы при быстрых холостых переездах кончик гарантированно не задевал бумагу, края скотча и неровности листа "
            "(рекомендуется: на 3.0–5.0 мм выше высоты рисования Z).\n\n"
            "• Настройте скорость подъёма/опускания по Z и задержку стабилизации пера:",
            page,
        )
        lbl.setWordWrap(True)
        vbox.addWidget(lbl)

        form = QFormLayout()
        self.spn_lift_h = QDoubleSpinBox(page)
        self.spn_lift_h.setRange(1.0, 50.0)
        self.spn_lift_h.setDecimals(2)
        self.spn_lift_h.setSuffix(" мм")
        self.spn_lift_h.setValue(self.pen.lift_height_mm)
        self.spn_lift_h.valueChanged.connect(self._on_lift_h_changed)

        self.spn_up_z = QDoubleSpinBox(page)
        self.spn_up_z.setRange(1.5, 160.0)
        self.spn_up_z.setDecimals(2)
        self.spn_up_z.setSuffix(" мм")
        self.spn_up_z.setValue(self.pen.pen_up_z_mm)

        self.spn_z_spd = QDoubleSpinBox(page)
        self.spn_z_spd.setRange(1.0, 50.0)
        self.spn_z_spd.setDecimals(1)
        self.spn_z_spd.setSuffix(" мм/с")
        self.spn_z_spd.setValue(self.pen.z_speed_mm_s)

        self.spn_dwell = QSpinBox(page)
        self.spn_dwell.setRange(0, 1000)
        self.spn_dwell.setSuffix(" мс")
        self.spn_dwell.setValue(self.pen.stabilization_delay_ms)

        form.addRow("Высота подъёма над листом (ΔZ):", self.spn_lift_h)
        form.addRow("Итоговая высота подъёма Z:", self.spn_up_z)
        form.addRow("Скорость перемещения по Z:", self.spn_z_spd)
        form.addRow("Пауза стабилизации пера:", self.spn_dwell)
        vbox.addLayout(form)
        vbox.addStretch(1)
        return page

    def _build_step5_test_move(self) -> QWidget:
        page = QFrame()
        page.setObjectName("SectionCard")
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(16, 16, 16, 16)
        vbox.setSpacing(8)

        lbl = QLabel(
            "5. Пробный тестовый рисунок\n\n"
            "Проверьте сгенерированный ниже G-код калибровочного квадрата 20 × 20 мм. "
            "Вы можете сохранить этот тестовый файл на карту MicroSD, чтобы проверить качество линии и зазор по Z на бумаге.",
            page,
        )
        lbl.setWordWrap(True)
        vbox.addWidget(lbl)

        self.txt_test_gcode = QPlainTextEdit(page)
        self.txt_test_gcode.setReadOnly(True)
        self.txt_test_gcode.setStyleSheet('font-family: "Cascadia Mono", "Consolas", monospace; font-size: 11px;')
        vbox.addWidget(self.txt_test_gcode, 1)

        btn_export_test = QPushButton("Экспортировать калибровочный квадрат (.gcode)...", page)
        btn_export_test.clicked.connect(self._export_test_gcode)
        vbox.addWidget(btn_export_test)
        return page

    def _build_step6_save(self) -> QWidget:
        page = QFrame()
        page.setObjectName("SectionCard")
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(16, 16, 16, 16)
        vbox.setSpacing(10)

        lbl = QLabel(
            "6. Сохранение откалиброванного профиля пера\n\n"
            "Проверьте ваши откалиброванные параметры ниже и сохраните профиль. "
            "После сохранения профиль получит статус «Откалибровано» для проверки безопасности:",
            page,
        )
        lbl.setWordWrap(True)
        vbox.addWidget(lbl)

        form = QFormLayout()
        self.edt_prof_name = QLineEdit(self.pen.name, page)
        self.spn_draw_spd = QDoubleSpinBox(page)
        self.spn_draw_spd.setRange(2.0, 200.0)
        self.spn_draw_spd.setSuffix(" мм/с")
        self.spn_draw_spd.setValue(self.pen.draw_speed_mm_s)

        self.spn_trav_spd = QDoubleSpinBox(page)
        self.spn_trav_spd.setRange(10.0, 350.0)
        self.spn_trav_spd.setSuffix(" мм/с")
        self.spn_trav_spd.setValue(self.pen.travel_speed_mm_s)

        self.lbl_final_summary = QLabel("", page)
        self.lbl_final_summary.setObjectName("MonoValueLabel")

        form.addRow("Название профиля пера:", self.edt_prof_name)
        form.addRow("Скорость рисования:", self.spn_draw_spd)
        form.addRow("Скорость холостого хода:", self.spn_trav_spd)
        form.addRow("Откалиброванные высоты:", self.lbl_final_summary)
        vbox.addLayout(form)
        vbox.addStretch(1)
        return page

    def _on_draw_z_changed(self, val: float) -> None:
        self.spn_pen_down_z.setValue(round(val + 0.2, 2))
        self.spn_up_z.setValue(round(val + self.spn_lift_h.value(), 2))

    def _on_lift_h_changed(self, val: float) -> None:
        self.spn_up_z.setValue(round(self.spn_draw_z.value() + val, 2))

    def _generate_short_test_gcode(self) -> str:
        dz = self.spn_draw_z.value()
        uz = self.spn_up_z.value()
        zf = self.spn_z_spd.value() * 60.0
        df = self.spn_draw_spd.value() * 60.0
        tf = self.spn_trav_spd.value() * 60.0
        dw = self.spn_dwell.value()
        return (
            "; --- A1 Mini Pen Plotter - Калибровочный тест 20x20 мм ---\n"
            "G21 ; Миллиметры\n"
            "G90 ; Абсолютные координаты\n"
            "M104 S0 ; Выключить нагрев хотэнда\n"
            "M140 S0 ; Выключить нагрев стола\n"
            "G28 ; Безопасная парковка осей\n"
            f"G0 Z{uz:.3f} F{zf:.0f} ; 1. Вертикальный подъём на калиброванную высоту Pen-Up Z\n"
            f"G0 X80.000 Y80.000 F{tf:.0f} ; 2. Быстрый переезд по XY (перо поднято)\n"
            f"G1 Z{dz:.3f} F{zf:.0f} ; 3. Плавное вертикальное опускание на высоту рисования Z\n"
            f"G4 P{dw} ; 4. Пауза стабилизации пера\n"
            f"G1 X100.000 Y80.000 F{df:.0f} ; Рисуем нижнюю сторону 20 мм\n"
            f"G1 X100.000 Y100.000 F{df:.0f} ; Рисуем правую сторону 20 мм\n"
            f"G1 X80.000 Y100.000 F{df:.0f} ; Рисуем верхнюю сторону 20 мм\n"
            f"G1 X80.000 Y80.000 F{df:.0f} ; Замыкаем квадрат 20x20 мм\n"
            f"G0 Z{uz:.3f} F{zf:.0f} ; 5. Вертикальный подъём на высоту Pen-Up Z\n"
            f"G0 X0.000 Y178.000 F{tf:.0f} ; 6. Выдвигаем стол вперёд для осмотра рисунка\n"
            "M84 ; Отключить моторы\n"
        )

    def _export_test_gcode(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить тестовый G-code калибровки",
            "a1_mini_calibration_test_20mm.gcode",
            "Файлы G-Code (*.gcode)",
        )
        if path:
            Path(path).write_text(self._generate_short_test_gcode(), encoding="utf-8")
            QMessageBox.information(self, "Экспортировано", f"Тестовый G-код калибровки сохранён в:\n{path}")

    def _update_step_header(self) -> None:
        idx = self.stack.currentIndex()
        titles = [
            "Шаг 1 из 6 — Установка физического держателя пера",
            "Шаг 2 из 6 — Проверка положения кончика пера и смещений",
            "Шаг 3 из 6 — Поиск точной высоты касания (Высота рисования Z)",
            "Шаг 4 из 6 — Настройка безопасной высоты подъёма (Pen-Up Z)",
            "Шаг 5 из 6 — Пробный тестовый рисунок",
            "Шаг 6 из 6 — Сохранение откалиброванного профиля пера",
        ]
        self.lbl_step_title.setText(titles[idx])
        self.btn_back.setEnabled(idx > 0)
        self.btn_next.setText("Сохранить профиль" if idx == 5 else "Далее →")

        if idx == 4:
            self.txt_test_gcode.setPlainText(self._generate_short_test_gcode())
        elif idx == 5:
            self.lbl_final_summary.setText(
                f"Высота рисования Z = {self.spn_draw_z.value():.2f} мм  |  "
                f"Подъём пера Z = {self.spn_up_z.value():.2f} мм  |  "
                f"Подъём ΔZ = {self.spn_lift_h.value():.2f} мм"
            )

    def _go_prev(self) -> None:
        idx = self.stack.currentIndex()
        if idx > 0:
            self.stack.setCurrentIndex(idx - 1)
            self._update_step_header()

    def _go_next(self) -> None:
        idx = self.stack.currentIndex()
        if idx == 3 and self.spn_up_z.value() <= self.spn_draw_z.value():
            QMessageBox.critical(
                self,
                "Некорректные высоты Z",
                "Высота подъёма пера (Pen-Up Z) должна быть строго больше высоты рисования (Drawing Z), чтобы перо отрывалось от бумаги.",
            )
            return

        if idx < 5:
            self.stack.setCurrentIndex(idx + 1)
            self._update_step_header()
        else:
            # Финализируем откалиброванный профиль пера
            self.pen.name = self.edt_prof_name.text().strip() or self.pen.name
            self.pen.tip_diameter_mm = self.spn_tip_diam.value()
            self.pen.x_offset_mm = self.spn_off_x.value()
            self.pen.y_offset_mm = self.spn_off_y.value()
            self.pen.drawing_z_mm = self.spn_draw_z.value()
            self.pen.pen_down_z_mm = self.spn_pen_down_z.value()
            self.pen.lift_height_mm = self.spn_lift_h.value()
            self.pen.pen_up_z_mm = self.spn_up_z.value()
            self.pen.z_speed_mm_s = self.spn_z_spd.value()
            self.pen.stabilization_delay_ms = self.spn_dwell.value()
            self.pen.draw_speed_mm_s = self.spn_draw_spd.value()
            self.pen.travel_speed_mm_s = self.spn_trav_spd.value()
            self.pen.is_calibrated = True
            self.accept()

    def calibrated_pen(self) -> PenProfile:
        return self.pen
