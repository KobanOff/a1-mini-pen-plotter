"""Панель управления симулятором траектории в реальном времени: запуск, пауза, перезапуск, пошаговый просмотр, скорость, координаты и текущая команда G-Code."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core.models import ToolpathMove
from app.core.simulator import SimulationState, ToolpathSimulator
from app.ui.icons import make_icon
from app.ui.theme import get_theme_tokens


class SimulatorControlBar(QFrame):
    """Нижняя интерактивная панель воспроизведения для анимации сгенерированной траектории движения пера."""

    simulation_updated = Signal(SimulationState, bool)
    inspect_gcode_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("SimulatorBar")
        self.setFixedHeight(74)

        self.simulator = ToolpathSimulator()
        self._sim_active = False
        self._updating_slider = False
        self._last_pen_down: Optional[bool] = None
        self._last_is_playing: Optional[bool] = None

        self.timer = QTimer(self)
        self.timer.setInterval(33)  # Анимация ~30 кадров в секунду (FPS)
        self.timer.timeout.connect(self._on_timer_tick)

        self._build_ui()

    def _build_ui(self) -> None:
        vbox = QVBoxLayout(self)
        vbox.setContentsMargins(10, 6, 10, 6)
        vbox.setSpacing(4)

        # Строка 1: Кнопки управления воспроизведением, ползунок прогресса, скорость
        row1 = QHBoxLayout()
        row1.setSpacing(6)

        self.btn_restart = QToolButton(self)
        self.btn_restart.setIcon(make_icon("restart", size=15))
        self.btn_restart.setToolTip("Перезапустить симуляцию с начала")
        self.btn_restart.clicked.connect(self.on_restart)
        row1.addWidget(self.btn_restart)

        self.btn_step_back = QToolButton(self)
        self.btn_step_back.setIcon(make_icon("step_back", size=15))
        self.btn_step_back.setToolTip("Шаг назад на одно движение")
        self.btn_step_back.clicked.connect(self.on_step_backward)
        row1.addWidget(self.btn_step_back)

        t = get_theme_tokens()
        self.btn_play_pause = QPushButton("Симуляция", self)
        self.btn_play_pause.setObjectName("PrimaryButton")
        self.btn_play_pause.setIcon(make_icon("play", t["accent_contrast"], size=14))
        self.btn_play_pause.setFixedWidth(106)
        self.btn_play_pause.clicked.connect(self.on_toggle_play)
        row1.addWidget(self.btn_play_pause)

        self.btn_step_fwd = QToolButton(self)
        self.btn_step_fwd.setIcon(make_icon("step_forward", size=15))
        self.btn_step_fwd.setToolTip("Шаг вперёд на одно движение")
        self.btn_step_fwd.clicked.connect(self.on_step_forward)
        row1.addWidget(self.btn_step_fwd)

        self.slider_progress = QSlider(Qt.Orientation.Horizontal, self)
        self.slider_progress.setRange(0, 1000)
        self.slider_progress.setValue(0)
        self.slider_progress.valueChanged.connect(self._on_slider_scrubbed)
        row1.addWidget(self.slider_progress, 1)

        lbl_spd = QLabel("Скорость:", self)
        lbl_spd.setObjectName("MutedLabel")
        row1.addWidget(lbl_spd)

        self.cmb_speed = QComboBox(self)
        for spd in (0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 25.0):
            self.cmb_speed.addItem(f"{spd:g}×", spd)
        self.cmb_speed.setCurrentIndex(2)  # 1×
        self.cmb_speed.currentIndexChanged.connect(self._on_speed_changed)
        row1.addWidget(self.cmb_speed)

        self.btn_exit_sim = QPushButton("Весь рисунок", self)
        self.btn_exit_sim.setToolTip("Выйти из режима пошаговой симуляции и показать всю траекторию целиком")
        self.btn_exit_sim.clicked.connect(self.on_exit_simulation_view)
        row1.addWidget(self.btn_exit_sim)

        vbox.addLayout(row1)

        # Строка 2: Координаты X/Y/Z в реальном времени, индикатор положения пера и текущая команда G-Code
        row2 = QHBoxLayout()
        row2.setSpacing(12)

        self.lbl_pen_state = QLabel("ПЕРО ПОДНЯТО", self)
        self.lbl_pen_state.setStyleSheet(
            f"background-color: rgba(56, 189, 248, 0.16); color: {t['color_travel']}; "
            f"border: 1px solid {t['color_travel']}; border-radius: 3px; padding: 1px 8px; font-weight: 700;"
        )
        row2.addWidget(self.lbl_pen_state)

        self.lbl_xyz = QLabel("X:   0.00 мм   Y:   0.00 мм   Z:  18.00 мм", self)
        self.lbl_xyz.setObjectName("MonoValueLabel")
        row2.addWidget(self.lbl_xyz)

        self.lbl_step_info = QLabel("Шаг: 0 / 0  (00:00 / 00:00)", self)
        self.lbl_step_info.setObjectName("MutedLabel")
        row2.addWidget(self.lbl_step_info)

        self.lbl_gcode_cmd = QLabel("G90 ; Готово к симуляции", self)
        self.lbl_gcode_cmd.setObjectName("MonoValueLabel")
        self.lbl_gcode_cmd.setStyleSheet(
            f"color: {t['accent_primary']}; background-color: {t['bg_input']}; "
            f"border: 1px solid {t['border_subtle']}; padding: 2px 8px; border-radius: 3px;"
        )
        row2.addWidget(self.lbl_gcode_cmd, 1)

        btn_view_gcode = QPushButton("Просмотр G-Code", self)
        btn_view_gcode.setFixedHeight(22)
        btn_view_gcode.clicked.connect(self.inspect_gcode_requested.emit)
        row2.addWidget(btn_view_gcode)

        vbox.addLayout(row2)

    def load_moves(self, moves: list[ToolpathMove], initial_z: float = 18.0) -> None:
        self.timer.stop()
        self._sim_active = False
        self.simulator.load_moves(moves, initial_z=initial_z)
        has_moves = len(moves) > 0
        self.slider_progress.setEnabled(has_moves)
        self.slider_progress.setRange(0, max(0, len(moves) - 1))
        self.btn_play_pause.setEnabled(has_moves)
        self.btn_restart.setEnabled(has_moves)
        self.btn_step_back.setEnabled(has_moves)
        self.btn_step_fwd.setEnabled(has_moves)
        self.btn_exit_sim.setEnabled(has_moves)
        self._sync_ui_from_state()

    def on_toggle_play(self) -> None:
        if not self.simulator.moves:
            return
        self._sim_active = True
        if self.simulator.state.is_playing:
            self.simulator.state.is_playing = False
            self.timer.stop()
        else:
            if self.simulator.overall_progress_ratio >= 0.999:
                self.simulator.restart()
            self.simulator.state.is_playing = True
            self.timer.start()
        self._sync_ui_from_state()
        self.simulation_updated.emit(self.simulator.state, self._sim_active)

    def on_restart(self) -> None:
        self.timer.stop()
        self._sim_active = True
        self.simulator.restart()
        self._sync_ui_from_state()
        self.simulation_updated.emit(self.simulator.state, self._sim_active)

    def on_step_forward(self) -> None:
        self.timer.stop()
        self.simulator.state.is_playing = False
        self._sim_active = True
        self.simulator.step_forward()
        self._sync_ui_from_state()
        self.simulation_updated.emit(self.simulator.state, self._sim_active)

    def on_step_backward(self) -> None:
        self.timer.stop()
        self.simulator.state.is_playing = False
        self._sim_active = True
        self.simulator.step_backward()
        self._sync_ui_from_state()
        self.simulation_updated.emit(self.simulator.state, self._sim_active)

    def on_exit_simulation_view(self) -> None:
        self.timer.stop()
        self.simulator.state.is_playing = False
        self._sim_active = False
        self._sync_ui_from_state()
        self.simulation_updated.emit(self.simulator.state, False)

    def _on_slider_scrubbed(self, val: int) -> None:
        if self._updating_slider or not self.simulator.moves:
            return
        self.timer.stop()
        self.simulator.state.is_playing = False
        self._sim_active = True
        self.simulator.seek_to_move(val, progress=1.0)
        self._sync_ui_from_state()
        self.simulation_updated.emit(self.simulator.state, self._sim_active)

    def _on_speed_changed(self) -> None:
        spd = float(self.cmb_speed.currentData() or 1.0)
        self.simulator.state.playback_speed = spd

    def _on_timer_tick(self) -> None:
        st = self.simulator.advance_time(0.033)
        if not st.is_playing:
            self.timer.stop()
        self._sync_ui_from_state()
        self.simulation_updated.emit(st, self._sim_active)

    def refresh_theme(self) -> None:
        """Обновляет иконки управления, индикатор состояния пера и стиль строки G-code при смене темы."""
        t = get_theme_tokens()
        self.btn_restart.setIcon(make_icon("restart", size=15))
        self.btn_step_back.setIcon(make_icon("step_back", size=15))
        self.btn_step_fwd.setIcon(make_icon("step_forward", size=15))
        is_playing = self.simulator.state.is_playing
        self.btn_play_pause.setIcon(
            make_icon("pause" if is_playing else "play", t["accent_contrast"], size=14)
        )
        self.lbl_gcode_cmd.setStyleSheet(
            f"color: {t['accent_primary']}; background-color: {t['bg_input']}; "
            f"border: 1px solid {t['border_subtle']}; padding: 2px 8px; border-radius: 3px;"
        )
        self._apply_pen_state_style(self.simulator.state.is_pen_down)

    def _apply_pen_state_style(self, is_pen_down: bool) -> None:
        t = get_theme_tokens()
        if is_pen_down:
            self.lbl_pen_state.setText("ПЕРО ОПУЩЕНО (РИСУЕТ)")
            self.lbl_pen_state.setStyleSheet(
                f"background-color: {t['badge_bg']}; color: {t['accent_primary']}; "
                f"border: 1px solid {t['accent_primary']}; border-radius: 3px; padding: 1px 8px; font-weight: 700;"
            )
        else:
            self.lbl_pen_state.setText("ПЕРО ПОДНЯТО (ПЕРЕЕЗД)")
            self.lbl_pen_state.setStyleSheet(
                f"background-color: rgba(56, 189, 248, 0.16); color: {t['color_travel']}; "
                f"border: 1px solid {t['color_travel']}; border-radius: 3px; padding: 1px 8px; font-weight: 700;"
            )

    def _sync_ui_from_state(self) -> None:
        t = get_theme_tokens()
        st = self.simulator.state
        if self._last_is_playing != st.is_playing:
            self._last_is_playing = st.is_playing
            if st.is_playing:
                self.btn_play_pause.setText("Пауза")
                self.btn_play_pause.setIcon(make_icon("pause", t["accent_contrast"], size=14))
            else:
                self.btn_play_pause.setText("Симуляция")
                self.btn_play_pause.setIcon(make_icon("play", t["accent_contrast"], size=14))

        self._updating_slider = True
        self.slider_progress.setValue(st.current_move_index)
        self._updating_slider = False

        if self._last_pen_down != st.is_pen_down:
            self._last_pen_down = st.is_pen_down
            self._apply_pen_state_style(st.is_pen_down)

        self.lbl_xyz.setText(f"X: {st.x:6.2f} мм   Y: {st.y:6.2f} мм   Z: {st.z:6.2f} мм")

        total_moves = len(self.simulator.moves)
        e_min, e_sec = divmod(int(round(st.elapsed_time_seconds)), 60)
        t_min, t_sec = divmod(int(round(st.total_time_seconds)), 60)
        self.lbl_step_info.setText(
            f"Шаг: {st.current_move_index + (1 if total_moves else 0)} / {total_moves}  "
            f"({e_min:02d}:{e_sec:02d} / {t_min:02d}:{t_sec:02d})"
        )
        self.lbl_gcode_cmd.setText(f"[Строка {st.current_gcode_line}]  {st.current_gcode_command}")
