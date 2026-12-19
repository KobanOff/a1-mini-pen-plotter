"""Диалоговое окно точного изменения размеров, масштабирования и компоновки рисунка для A1 Mini Pen Plotter."""

from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.core.models import BoundingBox, DocumentTransform
from app.core.platform_utils import get_mono_font_family, get_system_font_family
from app.machine.a1_mini import MachineProfile
from app.ui.icons import make_icon
from app.ui.theme import get_theme_tokens


# Стандартные пресеты форматов для плоттера и бумаги (ширина_мм, высота_мм, название)
STANDARD_PRESETS: list[tuple[float, float, str]] = [
    (150.0, 150.0, "Безопасная зона Bambu Lab (150 × 150 мм)"),
    (76.0, 76.0, "Стикер для заметок / Post-it (76 × 76 мм)"),
    (105.0, 148.0, "Открытка / Карточка A6 (105 × 148 мм)"),
    (105.0, 150.0, "Лист A5 по размеру зоны (105 × 150 мм)"),
    (85.6, 54.0, "Визитка / Пластиковая карта (85.6 × 54 мм)"),
    (127.0, 76.2, 'Карточка 3×5" (127 × 76.2 мм)'),
    (90.0, 90.0, "Круглая подставка / костер (90 × 90 мм)"),
    (50.0, 50.0, "Квадрат 50 мм (50 × 50 мм)"),
    (80.0, 80.0, "Квадрат 80 мм (80 × 80 мм)"),
    (100.0, 100.0, "Квадрат 100 мм (100 × 100 мм)"),
    (120.0, 120.0, "Квадрат 120 мм (120 × 120 мм)"),
    (180.0, 180.0, "Вся поверхность стола (180 × 180 мм)"),
]


class ResizeDrawingDialog(QDialog):
    """Полноценное CAD-окно для точного изменения размеров в миллиметрах,

    масштабирования в процентах, выбора форматов бумаги и привязки к опорным точкам.
    """

    def __init__(
        self,
        current_bounds: BoundingBox,
        native_bounds: BoundingBox,
        current_transform: DocumentTransform,
        machine: MachineProfile,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Изменение размера и компоновка рисунка")
        self.setMinimumWidth(540)
        self.setModal(True)

        self.current_bounds = current_bounds
        self.native_bounds = native_bounds
        self.initial_transform = DocumentTransform.from_dict(current_transform.to_dict())
        self.machine = machine

        self._updating = False
        self._target_w: float = max(0.1, current_bounds.width if current_bounds.is_valid else 50.0)
        self._target_h: float = max(0.1, current_bounds.height if current_bounds.is_valid else 50.0)
        self._native_w: float = max(0.1, native_bounds.width if native_bounds.is_valid else self._target_w)
        self._native_h: float = max(0.1, native_bounds.height if native_bounds.is_valid else self._target_h)
        self._aspect_ratio: float = self._target_w / max(0.001, self._target_h)

        self._init_ui()
        self._sync_to_dimensions(self._target_w, self._target_h)
        self._recalculate_preview()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # 1. Карточка заголовка с текущими параметрами
        header_card = QFrame(self)
        header_card.setObjectName("SectionCard")
        hc_layout = QHBoxLayout(header_card)
        hc_layout.setContentsMargins(12, 10, 12, 10)
        hc_layout.setSpacing(12)

        t = get_theme_tokens()
        lbl_icon = QLabel(header_card)
        lbl_icon.setPixmap(make_icon("resize", t["color_travel"], 28).pixmap(28, 28))
        hc_layout.addWidget(lbl_icon)

        v_head = QVBoxLayout()
        v_head.setSpacing(2)
        lbl_title = QLabel("ИЗМЕНЕНИЕ РАЗМЕРА И МАСШТАБА", header_card)
        lbl_title.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {t['text_primary']}; letter-spacing: 0.5px;")
        v_head.addWidget(lbl_title)

        cur_text = (
            f"Текущий размер: {self.current_bounds.width:.2f} × {self.current_bounds.height:.2f} мм   "
            f"(Исходный: {self._native_w:.1f} × {self._native_h:.1f} мм)   "
            f"Пропорции: {self._aspect_ratio:.2f}:1"
        )
        self.lbl_current_metrics = QLabel(cur_text, header_card)
        self.lbl_current_metrics.setObjectName("MutedLabel")
        v_head.addWidget(self.lbl_current_metrics)
        hc_layout.addLayout(v_head)
        hc_layout.addStretch(1)
        main_layout.addWidget(header_card)

        # 2. Основные вкладки режимов (Точные мм, Проценты, Пресеты)
        self.tabs = QTabWidget(self)

        # --- ВКЛАДКА 1: Точные миллиметры ---
        tab_dim = QWidget()
        td_layout = QVBoxLayout(tab_dim)
        td_layout.setContentsMargins(12, 12, 12, 12)
        td_layout.setSpacing(10)

        form_dim = QFormLayout()
        form_dim.setSpacing(8)

        self.spn_width = QDoubleSpinBox(tab_dim)
        self.spn_width.setRange(0.5, 300.0)
        self.spn_width.setDecimals(2)
        self.spn_width.setSuffix(" мм")
        self.spn_width.setValue(self._target_w)
        self.spn_width.valueChanged.connect(self._on_width_changed)
        form_dim.addRow("Новая ширина (W):", self.spn_width)

        self.spn_height = QDoubleSpinBox(tab_dim)
        self.spn_height.setRange(0.5, 300.0)
        self.spn_height.setDecimals(2)
        self.spn_height.setSuffix(" мм")
        self.spn_height.setValue(self._target_h)
        self.spn_height.valueChanged.connect(self._on_height_changed)
        form_dim.addRow("Новая высота (H):", self.spn_height)

        self.chk_lock_aspect = QCheckBox("Сохранять пропорции (пропорциональный масштаб)", tab_dim)
        self.chk_lock_aspect.setChecked(True)
        form_dim.addRow("", self.chk_lock_aspect)
        td_layout.addLayout(form_dim)

        # Кнопки быстрого выбора размера на вкладке миллиметров
        row_chips = QHBoxLayout()
        row_chips.setSpacing(6)
        btn_chip_150 = QPushButton("150 мм (Макс.)", tab_dim)
        btn_chip_150.clicked.connect(lambda: self._apply_quick_dimension(150.0))
        row_chips.addWidget(btn_chip_150)

        btn_chip_100 = QPushButton("100 мм", tab_dim)
        btn_chip_100.clicked.connect(lambda: self._apply_quick_dimension(100.0))
        row_chips.addWidget(btn_chip_100)

        btn_chip_76 = QPushButton("76 мм (Стикер)", tab_dim)
        btn_chip_76.clicked.connect(lambda: self._apply_quick_dimension(76.0))
        row_chips.addWidget(btn_chip_76)

        btn_chip_50 = QPushButton("50 мм", tab_dim)
        btn_chip_50.clicked.connect(lambda: self._apply_quick_dimension(50.0))
        row_chips.addWidget(btn_chip_50)

        btn_chip_reset = QPushButton("Сброс 1:1", tab_dim)
        btn_chip_reset.clicked.connect(self._reset_to_native)
        row_chips.addWidget(btn_chip_reset)
        td_layout.addLayout(row_chips)

        self.tabs.addTab(tab_dim, "По размерам (мм)")

        # --- ВКЛАДКА 2: Масштабирование в процентах (%) ---
        tab_pct = QWidget()
        tp_layout = QVBoxLayout(tab_pct)
        tp_layout.setContentsMargins(12, 12, 12, 12)
        tp_layout.setSpacing(10)

        form_pct = QFormLayout()
        form_pct.setSpacing(8)

        self.spn_pct_uniform = QDoubleSpinBox(tab_pct)
        self.spn_pct_uniform.setRange(1.0, 1000.0)
        self.spn_pct_uniform.setDecimals(1)
        self.spn_pct_uniform.setSuffix(" %")
        self.spn_pct_uniform.setValue(100.0)
        self.spn_pct_uniform.valueChanged.connect(self._on_pct_uniform_changed)
        form_pct.addRow("Единый масштаб:", self.spn_pct_uniform)

        self.chk_non_uniform = QCheckBox("Независимый масштаб по X / Y (растяжение)", tab_pct)
        self.chk_non_uniform.setChecked(False)
        self.chk_non_uniform.toggled.connect(self._on_non_uniform_toggled)
        form_pct.addRow("", self.chk_non_uniform)

        self.spn_pct_x = QDoubleSpinBox(tab_pct)
        self.spn_pct_x.setRange(1.0, 1000.0)
        self.spn_pct_x.setDecimals(1)
        self.spn_pct_x.setSuffix(" %")
        self.spn_pct_x.setValue(100.0)
        self.spn_pct_x.setEnabled(False)
        self.spn_pct_x.valueChanged.connect(self._on_pct_xy_changed)
        form_pct.addRow("Масштаб X:", self.spn_pct_x)

        self.spn_pct_y = QDoubleSpinBox(tab_pct)
        self.spn_pct_y.setRange(1.0, 1000.0)
        self.spn_pct_y.setDecimals(1)
        self.spn_pct_y.setSuffix(" %")
        self.spn_pct_y.setValue(100.0)
        self.spn_pct_y.setEnabled(False)
        self.spn_pct_y.valueChanged.connect(self._on_pct_xy_changed)
        form_pct.addRow("Масштаб Y:", self.spn_pct_y)
        tp_layout.addLayout(form_pct)

        # Кнопки быстрого выбора процентов
        row_pct_buttons = QHBoxLayout()
        row_pct_buttons.setSpacing(4)
        for pct_val in [25.0, 50.0, 75.0, 100.0, 150.0, 200.0]:
            btn_p = QPushButton(f"{pct_val:.0f}%", tab_pct)
            btn_p.clicked.connect(lambda checked=False, val=pct_val: self.spn_pct_uniform.setValue(val))
            row_pct_buttons.addWidget(btn_p)
        tp_layout.addLayout(row_pct_buttons)

        self.tabs.addTab(tab_pct, "В процентах (%)")

        # --- ВКЛАДКА 3: Стандартные форматы бумаги ---
        tab_presets = QWidget()
        tpr_layout = QVBoxLayout(tab_presets)
        tpr_layout.setContentsMargins(12, 12, 12, 12)
        tpr_layout.setSpacing(10)

        form_pre = QFormLayout()
        form_pre.setSpacing(8)

        self.cmb_presets = QComboBox(tab_presets)
        for w, h, lbl in STANDARD_PRESETS:
            self.cmb_presets.addItem(lbl, (w, h))
        self.cmb_presets.currentIndexChanged.connect(self._on_preset_selected)
        form_pre.addRow("Формат носителя:", self.cmb_presets)

        self.rad_fit_contain = QRadioButton("Вписать пропорционально (без искажений)", tab_presets)
        self.rad_fit_contain.setChecked(True)
        self.rad_fit_contain.toggled.connect(self._on_preset_selected)
        form_pre.addRow("Режим вписывания:", self.rad_fit_contain)

        self.rad_fit_fill = QRadioButton("Растянуть точно по ширине и высоте", tab_presets)
        self.rad_fit_fill.toggled.connect(self._on_preset_selected)
        form_pre.addRow("", self.rad_fit_fill)

        tpr_layout.addLayout(form_pre)
        tpr_layout.addStretch(1)

        btn_apply_preset = QPushButton("Применить выбранный формат", tab_presets)
        btn_apply_preset.clicked.connect(self._on_preset_selected)
        tpr_layout.addWidget(btn_apply_preset)

        self.tabs.addTab(tab_presets, "Форматы бумаги")
        main_layout.addWidget(self.tabs)

        # 3. Выбор опорной точки и параметров размещения
        opt_card = QFrame(self)
        opt_card.setObjectName("SectionCard")
        oc_layout = QHBoxLayout(opt_card)
        oc_layout.setContentsMargins(12, 10, 12, 10)
        oc_layout.setSpacing(16)

        # Группа опорной точки масштабирования
        v_anchor = QVBoxLayout()
        v_anchor.setSpacing(4)
        lbl_anchor = QLabel("ОПОРНАЯ ТОЧКА МАСШТАБА", opt_card)
        lbl_anchor.setObjectName("SectionHeader")
        v_anchor.addWidget(lbl_anchor)

        grid_anchor = QGridLayout()
        grid_anchor.setSpacing(4)
        self.anchor_group = QButtonGroup(self)

        # Внутренние коды (TL, C, BR...) сохранены для логики расчёта координат, подписи на русском
        anchors = [
            ("TL", "ВЛ", 0, 0, "Верхний левый угол"),
            ("TC", "ВЦ", 0, 1, "Верхний центр"),
            ("TR", "ВП", 0, 2, "Верхний правый угол"),
            ("ML", "СЛ", 1, 0, "Середина слева"),
            ("C", "Ц", 1, 1, "Центр"),
            ("MR", "СП", 1, 2, "Середина справа"),
            ("BL", "НЛ", 2, 0, "Нижний левый угол"),
            ("BC", "НЦ", 2, 1, "Нижний центр"),
            ("BR", "НП", 2, 2, "Нижний правый угол"),
        ]
        for code, label, r, c, tip in anchors:
            btn_a = QPushButton(label, opt_card)
            btn_a.setProperty("anchor_code", code)
            btn_a.setCheckable(True)
            btn_a.setFixedSize(38, 26)
            btn_a.setToolTip(f"Масштабировать от точки: {tip}")
            self.anchor_group.addButton(btn_a)
            grid_anchor.addWidget(btn_a, r, c)
            if code == "C":
                btn_a.setChecked(True)

        self.anchor_group.buttonClicked.connect(lambda _: self._recalculate_preview())
        v_anchor.addLayout(grid_anchor)
        oc_layout.addLayout(v_anchor)

        # Вертикальный разделитель
        sep = QFrame(opt_card)
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setStyleSheet(f"color: {get_theme_tokens()['border_subtle']};")
        oc_layout.addWidget(sep)

        # Флажки размещения на столе
        v_pos = QVBoxLayout()
        v_pos.setSpacing(6)
        lbl_pos = QLabel("РАЗМЕЩЕНИЕ И ГРАНИЦЫ", opt_card)
        lbl_pos.setObjectName("SectionHeader")
        v_pos.addWidget(lbl_pos)

        self.chk_center_on_bed = QCheckBox("Отцентрировать на столе 180×180 мм после изменения", opt_card)
        self.chk_center_on_bed.setChecked(True)
        self.chk_center_on_bed.toggled.connect(self._recalculate_preview)
        v_pos.addWidget(self.chk_center_on_bed)

        self.chk_clamp_safe = QCheckBox("Удерживать внутри безопасной зоны 150×150 мм", opt_card)
        self.chk_clamp_safe.setChecked(True)
        self.chk_clamp_safe.toggled.connect(self._recalculate_preview)
        v_pos.addWidget(self.chk_clamp_safe)

        v_pos.addStretch(1)
        oc_layout.addLayout(v_pos)
        main_layout.addWidget(opt_card)

        # 4. Карточка предпросмотра расчётов и проверки безопасности
        self.preview_card = QFrame(self)
        self.preview_card.setObjectName("SectionCard")
        pv_layout = QVBoxLayout(self.preview_card)
        pv_layout.setContentsMargins(12, 10, 12, 10)
        pv_layout.setSpacing(4)

        t = get_theme_tokens()
        row_stat = QHBoxLayout()
        self.lbl_new_size = QLabel("Новый размер: 0.00 × 0.00 мм", self.preview_card)
        self.lbl_new_size.setStyleSheet(f"font-weight: 700; color: {t['text_primary']};")
        row_stat.addWidget(self.lbl_new_size)

        self.lbl_new_pos = QLabel("Позиция: X: 0.00 мм, Y: 0.00 мм", self.preview_card)
        self.lbl_new_pos.setObjectName("MonoValueLabel")
        row_stat.addWidget(self.lbl_new_pos)
        pv_layout.addLayout(row_stat)

        row_badge = QHBoxLayout()
        self.lbl_scale_info = QLabel("Масштаб: 1.000×   Заполнение стола: 0.0%", self.preview_card)
        self.lbl_scale_info.setObjectName("MutedLabel")
        row_badge.addWidget(self.lbl_scale_info)

        row_badge.addStretch(1)

        self.lbl_safety_badge = QLabel("✅ ВМЕЩАЕТСЯ В БЕЗОПАСНУЮ ЗОНУ", self.preview_card)
        self.lbl_safety_badge.setStyleSheet(
            f"background: {t['badge_bg']}; color: {t['accent_primary']}; font-weight: 700; font-size: 11px; padding: 2px 8px; border-radius: 4px;"
        )
        row_badge.addWidget(self.lbl_safety_badge)
        pv_layout.addLayout(row_badge)

        main_layout.addWidget(self.preview_card)

        # 5. Кнопки диалогового окна
        btn_box = QDialogButtonBox(self)
        self.btn_apply = QPushButton("Применить размер", self)
        self.btn_apply.setObjectName("PrimaryButton")
        self.btn_apply.setIcon(make_icon("resize", t["accent_contrast"], 16))
        self.btn_apply.setStyleSheet("padding: 6px 18px;")
        btn_box.addButton(self.btn_apply, QDialogButtonBox.ButtonRole.AcceptRole)

        btn_cancel = QPushButton("Отмена", self)
        btn_box.addButton(btn_cancel, QDialogButtonBox.ButtonRole.RejectRole)

        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        main_layout.addWidget(btn_box)

    # ==========================================================================
    # Синхронизация и обработчики событий
    # ==========================================================================

    def _sync_to_dimensions(self, w: float, h: float) -> None:
        self._target_w = max(0.1, round(w, 2))
        self._target_h = max(0.1, round(h, 2))

        self._updating = True
        try:
            self.spn_width.setValue(self._target_w)
            self.spn_height.setValue(self._target_h)

            pct_x = (self._target_w / self._native_w) * 100.0
            pct_y = (self._target_h / self._native_h) * 100.0

            if not self.chk_non_uniform.isChecked():
                self.spn_pct_uniform.setValue(round(pct_x, 1))
            self.spn_pct_x.setValue(round(pct_x, 1))
            self.spn_pct_y.setValue(round(pct_y, 1))
        finally:
            self._updating = False

    def _on_width_changed(self, val: float) -> None:
        if self._updating:
            return
        self._target_w = max(0.1, val)
        if self.chk_lock_aspect.isChecked():
            self._target_h = max(0.1, round(self._target_w / self._aspect_ratio, 2))
            self._updating = True
            self.spn_height.setValue(self._target_h)
            self._updating = False
        self._sync_to_dimensions(self._target_w, self._target_h)
        self._recalculate_preview()

    def _on_height_changed(self, val: float) -> None:
        if self._updating:
            return
        self._target_h = max(0.1, val)
        if self.chk_lock_aspect.isChecked():
            self._target_w = max(0.1, round(self._target_h * self._aspect_ratio, 2))
            self._updating = True
            self.spn_width.setValue(self._target_w)
            self._updating = False
        self._sync_to_dimensions(self._target_w, self._target_h)
        self._recalculate_preview()

    def _apply_quick_dimension(self, target_max_dim: float) -> None:
        if self._aspect_ratio >= 1.0:
            w = target_max_dim
            h = w / self._aspect_ratio
        else:
            h = target_max_dim
            w = h * self._aspect_ratio
        self._sync_to_dimensions(w, h)
        self._recalculate_preview()

    def _reset_to_native(self) -> None:
        self._sync_to_dimensions(self._native_w, self._native_h)
        self._recalculate_preview()

    def _on_pct_uniform_changed(self, pct: float) -> None:
        if self._updating:
            return
        ratio = max(0.001, pct / 100.0)
        w = self._native_w * ratio
        h = self._native_h * ratio
        self._sync_to_dimensions(w, h)
        self._recalculate_preview()

    def _on_pct_xy_changed(self) -> None:
        if self._updating or not self.chk_non_uniform.isChecked():
            return
        rx = max(0.001, self.spn_pct_x.value() / 100.0)
        ry = max(0.001, self.spn_pct_y.value() / 100.0)
        w = self._native_w * rx
        h = self._native_h * ry
        self._sync_to_dimensions(w, h)
        self._recalculate_preview()

    def _on_non_uniform_toggled(self, checked: bool) -> None:
        self.spn_pct_x.setEnabled(checked)
        self.spn_pct_y.setEnabled(checked)
        self.spn_pct_uniform.setEnabled(not checked)
        if not checked:
            self.chk_lock_aspect.setChecked(True)
            self._on_pct_uniform_changed(self.spn_pct_uniform.value())
        else:
            self.chk_lock_aspect.setChecked(False)

    def _on_preset_selected(self, *args: object, **kwargs: object) -> None:
        idx = self.cmb_presets.currentIndex()
        if idx < 0 or idx >= len(STANDARD_PRESETS):
            return
        target_box_w, target_box_h, _ = STANDARD_PRESETS[idx]

        if self.rad_fit_contain.isChecked():
            scale = min(target_box_w / self._native_w, target_box_h / self._native_h)
            new_w = self._native_w * scale
            new_h = self._native_h * scale
        else:
            new_w = target_box_w
            new_h = target_box_h

        self._sync_to_dimensions(new_w, new_h)
        self._recalculate_preview()

    # ==========================================================================
    # Расчёт предпросмотра и итоговой трансформации
    # ==========================================================================

    def _recalculate_preview(self) -> None:
        new_t = self.result_transform()
        w = self._target_w
        h = self._target_h

        self.lbl_new_size.setText(f"Новый размер: {w:.2f} × {h:.2f} мм")
        self.lbl_new_pos.setText(f"Позиция: X: {new_t.pos_x_mm:.2f} мм, Y: {new_t.pos_y_mm:.2f} мм")

        sx = w / self._native_w
        sy = h / self._native_h
        safe_area = self.machine.usable_width_mm * self.machine.usable_height_mm
        occupancy = ((w * h) / max(1.0, safe_area)) * 100.0
        self.lbl_scale_info.setText(f"Масштаб: {sx:.3f}× / {sy:.3f}×   Заполнение безопасной зоны: {occupancy:.1f}%")

        # Проверка попадания границ внутрь безопасной зоны
        m = self.machine
        out_of_bounds = (
            new_t.pos_x_mm < m.usable_min_x
            or new_t.pos_y_mm < m.usable_min_y
            or (new_t.pos_x_mm + w) > m.usable_max_x
            or (new_t.pos_y_mm + h) > m.usable_max_y
        )
        t = get_theme_tokens()
        if out_of_bounds:
            self.lbl_safety_badge.setText("⚠️ ВЫХОДИТ ЗА БЕЗОПАСНЫЕ ОТСТУПЫ")
            self.lbl_safety_badge.setStyleSheet(
                f"background: {t['danger_bg']}; color: {t['danger_text']}; font-weight: 700; font-size: 11px; padding: 2px 8px; border-radius: 4px;"
            )
        else:
            self.lbl_safety_badge.setText("✅ ВМЕЩАЕТСЯ В БЕЗОПАСНУЮ ЗОНУ")
            self.lbl_safety_badge.setStyleSheet(
                f"background: {t['badge_bg']}; color: {t['accent_primary']}; font-weight: 700; font-size: 11px; padding: 2px 8px; border-radius: 4px;"
            )

    def result_transform(self) -> DocumentTransform:
        """Вычисляет итоговый объект DocumentTransform с учётом целевого масштаба, опорной точки и центрирования."""
        new_t = DocumentTransform.from_dict(self.initial_transform.to_dict())

        # Коэффициенты масштабирования относительно исходных границ SVG
        new_t.scale_x = round(self._target_w / self._native_w, 4)
        new_t.scale_y = round(self._target_h / self._native_h, 4)

        if self.chk_center_on_bed.isChecked():
            # Автоматическое центрирование на рабочем столе 180×180 мм
            new_t.pos_x_mm = round((self.machine.nominal_x_mm - self._target_w) * 0.5, 2)
            new_t.pos_y_mm = round((self.machine.nominal_y_mm - self._target_h) * 0.5, 2)
        else:
            # Пересчёт позиции относительно выбранной опорной точки
            btn = self.anchor_group.checkedButton()
            anchor_name = str(btn.property("anchor_code")) if btn else "C"

            cur_b = self.current_bounds
            old_w = cur_b.width if cur_b.is_valid else self._target_w
            old_h = cur_b.height if cur_b.is_valid else self._target_h
            old_x = new_t.pos_x_mm
            old_y = new_t.pos_y_mm

            # Определяем неподвижную координату опорной точки в мм
            if "L" in anchor_name:
                fixed_x = old_x
            elif "R" in anchor_name:
                fixed_x = old_x + old_w
            else:  # Центр
                fixed_x = old_x + old_w * 0.5

            if "B" in anchor_name:
                fixed_y = old_y
            elif "T" in anchor_name:
                fixed_y = old_y + old_h
            else:  # Центр
                fixed_y = old_y + old_h * 0.5

            # Вычисляем новые координаты левого нижнего угла pos_x_mm, pos_y_mm от опорной точки
            if "L" in anchor_name:
                new_x = fixed_x
            elif "R" in anchor_name:
                new_x = fixed_x - self._target_w
            else:
                new_x = fixed_x - self._target_w * 0.5

            if "B" in anchor_name:
                new_y = fixed_y
            elif "T" in anchor_name:
                new_y = fixed_y - self._target_h
            else:
                new_y = fixed_y - self._target_h * 0.5

            if self.chk_clamp_safe.isChecked():
                new_x = max(self.machine.usable_min_x, min(self.machine.usable_max_x - self._target_w, new_x))
                new_y = max(self.machine.usable_min_y, min(self.machine.usable_max_y - self._target_h, new_y))

            new_t.pos_x_mm = round(new_x, 2)
            new_t.pos_y_mm = round(new_y, 2)

        return new_t

    @property
    def target_width(self) -> float:
        return self._target_w

    @property
    def target_height(self) -> float:
        return self._target_h
