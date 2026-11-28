"""Stem mixer widget with per-stem sliders, M/S toggles, master, and presets."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from bts.i18n import stem_display_name, tr
from bts.player import VALID_CHANNEL_MODES


class StemRowWidget(QWidget):
    gain_changed = Signal(str, float)
    mute_changed = Signal(str, bool)
    solo_changed = Signal(str, bool)
    channel_mode_changed = Signal(str, str)

    def __init__(self, stem_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.stem_name = stem_name
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)

        self.name_label = QLabel(stem_display_name(stem_name))
        self.name_label.setMinimumWidth(85)
        layout.addWidget(self.name_label)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 150)
        self.slider.setValue(100)
        layout.addWidget(self.slider, 1)

        self.pct_label = QLabel("100%")
        self.pct_label.setMinimumWidth(42)
        self.pct_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.pct_label)

        self.channel_combo = QComboBox()
        for mode in VALID_CHANNEL_MODES:
            self.channel_combo.addItem(tr(f"ch_{mode}"), mode)
        self.channel_combo.setMinimumWidth(95)
        layout.addWidget(self.channel_combo)

        self.mute_btn = QPushButton(tr("btn_mute"))
        self.mute_btn.setCheckable(True)
        self.mute_btn.setFixedWidth(32)
        self.mute_btn.setObjectName("muteBtn")
        layout.addWidget(self.mute_btn)

        self.solo_btn = QPushButton(tr("btn_solo"))
        self.solo_btn.setCheckable(True)
        self.solo_btn.setFixedWidth(32)
        self.solo_btn.setObjectName("soloBtn")
        layout.addWidget(self.solo_btn)

        self.slider.valueChanged.connect(self._on_slider)
        self.channel_combo.currentIndexChanged.connect(self._on_channel_changed)
        self.mute_btn.toggled.connect(lambda checked: self.mute_changed.emit(self.stem_name, checked))
        self.solo_btn.toggled.connect(lambda checked: self.solo_changed.emit(self.stem_name, checked))

    def _on_slider(self, value: int) -> None:
        self.pct_label.setText(f"{value}%")
        self.gain_changed.emit(self.stem_name, value / 100.0)

    def _on_channel_changed(self) -> None:
        mode = self.channel_combo.currentData()
        if mode:
            self.channel_mode_changed.emit(self.stem_name, mode)

    def set_values(
        self, gain: float, mute: bool, solo: bool, channel_mode: str = "stereo"
    ) -> None:
        self.slider.blockSignals(True)
        self.mute_btn.blockSignals(True)
        self.solo_btn.blockSignals(True)
        self.channel_combo.blockSignals(True)
        pct = int(round(gain * 100))
        self.slider.setValue(pct)
        self.pct_label.setText(f"{pct}%")
        self.mute_btn.setChecked(mute)
        self.solo_btn.setChecked(solo)
        idx = self.channel_combo.findData(channel_mode)
        if idx >= 0:
            self.channel_combo.setCurrentIndex(idx)
        self.slider.blockSignals(False)
        self.mute_btn.blockSignals(False)
        self.solo_btn.blockSignals(False)
        self.channel_combo.blockSignals(False)


class MixerWidget(QGroupBox):
    gain_changed = Signal(str, float)
    mute_changed = Signal(str, bool)
    solo_changed = Signal(str, bool)
    channel_mode_changed = Signal(str, str)
    master_changed = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(tr("mixer_group"), parent)
        self._rows: dict[str, StemRowWidget] = {}
        self._stem_names: list[str] = []

        root = QVBoxLayout(self)

        # Presets bar
        preset_row = QHBoxLayout()
        self.preset_buttons: dict[str, QPushButton] = {}
        preset_defs = [
            ("karaoke", "preset_karaoke", "vocals"),
            ("no_drums", "preset_no_drums", "drums"),
            ("no_bass", "preset_no_bass", "bass"),
            ("no_guitar", "preset_no_guitar", "guitar"),
            ("no_piano", "preset_no_piano", "piano"),
            ("all", "preset_all", None),
        ]
        self._preset_stem_map = {k: stem for k, _, stem in preset_defs}
        for key, label_key, _ in preset_defs:
            btn = QPushButton(tr(label_key))
            btn.setEnabled(False)
            btn.clicked.connect(lambda _=False, k=key: self.apply_preset(k))
            self.preset_buttons[key] = btn
            preset_row.addWidget(btn)
        preset_row.addStretch(1)
        root.addLayout(preset_row)

        # Stem rows container
        self.empty_label = QLabel(tr("no_stems_loaded"))
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setStyleSheet("color: #9aa0a6; padding: 14px;")
        root.addWidget(self.empty_label)

        self.rows_container = QWidget()
        self.rows_layout = QVBoxLayout(self.rows_container)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(4)
        self.rows_container.setVisible(False)
        root.addWidget(self.rows_container)

        # Divider + Master volume
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        root.addWidget(line)

        master_row = QHBoxLayout()
        master_lbl = QLabel(tr("master_volume"))
        master_lbl.setMinimumWidth(85)
        master_row.addWidget(master_lbl)

        self.master_slider = QSlider(Qt.Orientation.Horizontal)
        self.master_slider.setRange(0, 150)
        self.master_slider.setValue(100)
        master_row.addWidget(self.master_slider, 1)

        self.master_pct = QLabel("100%")
        self.master_pct.setMinimumWidth(42)
        self.master_pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        master_row.addWidget(self.master_pct)
        self.master_slider.valueChanged.connect(self._on_master_changed)
        root.addLayout(master_row)

    def _on_master_changed(self, value: int) -> None:
        self.master_pct.setText(f"{value}%")
        self.master_changed.emit(value / 100.0)

    def set_stems(self, stem_names: list[str]) -> None:
        """Rebuild mixer rows for the given stem names."""
        while self.rows_layout.count():
            item = self.rows_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._rows.clear()
        self._stem_names = list(stem_names)

        if not self._stem_names:
            self.empty_label.setVisible(True)
            self.rows_container.setVisible(False)
            for btn in self.preset_buttons.values():
                btn.setEnabled(False)
            return

        self.empty_label.setVisible(False)
        self.rows_container.setVisible(True)

        for name in self._stem_names:
            row = StemRowWidget(name)
            row.gain_changed.connect(self.gain_changed)
            row.mute_changed.connect(self.mute_changed)
            row.solo_changed.connect(self.solo_changed)
            row.channel_mode_changed.connect(self.channel_mode_changed)
            self._rows[name] = row
            self.rows_layout.addWidget(row)

        stem_set = set(self._stem_names)
        for key, btn in self.preset_buttons.items():
            req = self._preset_stem_map[key]
            btn.setEnabled(True if req is None else (req in stem_set))

    def apply_preset(self, preset_key: str) -> None:
        """Apply a preset ('karaoke', 'no_drums', 'no_bass', 'no_guitar', 'no_piano', 'all')."""
        target_mute = self._preset_stem_map.get(preset_key)
        for name, row in self._rows.items():
            if preset_key == "all":
                row.set_values(1.0, False, False, "stereo")
                self.gain_changed.emit(name, 1.0)
                self.mute_changed.emit(name, False)
                self.solo_changed.emit(name, False)
                self.channel_mode_changed.emit(name, "stereo")
            else:
                muted = name == target_mute
                mode = row.channel_combo.currentData() or "stereo"
                row.set_values(1.0, muted, False, mode)
                self.gain_changed.emit(name, 1.0)
                self.mute_changed.emit(name, muted)
                self.solo_changed.emit(name, False)

    def muted_stems(self) -> list[str]:
        return [name for name, row in self._rows.items() if row.mute_btn.isChecked()]

    def toggle_mute_index(self, idx: int) -> None:
        if 0 <= idx < len(self._stem_names):
            name = self._stem_names[idx]
            row = self._rows.get(name)
            if row is not None:
                row.mute_btn.setChecked(not row.mute_btn.isChecked())

    def restore_states(self, states: dict, master: float = 1.0) -> None:
        for name, row in self._rows.items():
            st = states.get(name)
            if st is not None:
                row.set_values(
                    st.gain, st.mute, st.solo, getattr(st, "channel_mode", "stereo")
                )
        self.master_slider.blockSignals(True)
        pct = int(round(master * 100))
        self.master_slider.setValue(pct)
        self.master_pct.setText(f"{pct}%")
        self.master_slider.blockSignals(False)
