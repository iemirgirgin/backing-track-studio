"""Main application window for Backing Track Studio."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import numpy as np
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QDragEnterEvent, QDropEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from bts import __version__
from bts.analysis import format_key_display
from bts.audio_io import DEFAULT_SR
from bts.cache import ResultCache, compute_file_hash, make_cache_key
from bts.downloader import sanitize_name
from bts.i18n import set_language, tr
from bts.jobs import (
    AnalysisWorker,
    BaseWorker,
    DownloadWorker,
    ExportWorker,
    SeparateWorker,
    UpdateCheckWorker,
    start_worker_in_thread,
)
from bts.player import AudioDeviceError, MixerEngine
from bts.separator import MODELS, Separator, load_project, should_warn_vram
from bts.settings import Settings, record_recent_project, save_settings
from bts.ui.batch_widget import BatchWidget
from bts.ui.mixer_widget import MixerWidget
from bts.ui.settings_dialog import SettingsDialog
from bts.ui.waveform_widget import WaveformWidget, compute_peaks

AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".wma", ".mp4"}


def _fmt_time(sec: float) -> str:
    s = max(0, int(sec))
    return f"{s // 60:02d}:{s % 60:02d}"


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings | None = None) -> None:
        super().__init__()
        self.settings = settings or Settings()
        self.separator = Separator()
        self.mixer = MixerEngine(sr=DEFAULT_SR)

        self._source_path: str = ""
        self._song_name: str = ""
        self._project_dir: Path | None = None
        self._original_stems: dict[str, np.ndarray] = {}
        self._analysis_data: dict[str, Any] | None = None
        self._peaks: np.ndarray = np.zeros(0, dtype=np.float32)

        self._active_thread = None
        self._active_worker: BaseWorker | None = None
        self._analysis_thread = None
        self._analysis_worker: AnalysisWorker | None = None
        self._update_thread = None
        self._update_worker: UpdateCheckWorker | None = None
        self._shortcuts: list[QShortcut] = []
        self._recent_menu: QMenu | None = None

        self.setWindowTitle(tr("app_title"))
        self.resize(940, 760)
        self.setAcceptDrops(True)

        self._mixer_save_timer = QTimer(self)
        self._mixer_save_timer.setSingleShot(True)
        self._mixer_save_timer.setInterval(1000)
        self._mixer_save_timer.timeout.connect(self._save_mixer_state)

        self._build_menu()
        self._build_ui()
        self._setup_shortcuts()

        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._update_transport_ui)
        self._timer.start()

        if self.settings.check_updates_on_start and self.settings.update_repo.strip():
            QTimer.singleShot(500, lambda: self._check_updates(manual=False))

    # ------------------------------------------------------------------
    # Menu & UI Construction
    # ------------------------------------------------------------------
    def _build_menu(self) -> None:
        menubar = self.menuBar()
        menubar.clear()

        file_menu = menubar.addMenu(tr("menu_file"))

        open_proj_act = QAction(tr("menu_open_project"), self)
        open_proj_act.triggered.connect(self._open_saved_project)
        file_menu.addAction(open_proj_act)

        self._recent_menu = file_menu.addMenu(tr("menu_recent"))
        self._rebuild_recent_menu()

        open_out_act = QAction(tr("menu_open_output"), self)
        open_out_act.triggered.connect(self._open_output_folder)
        file_menu.addAction(open_out_act)

        file_menu.addSeparator()

        settings_act = QAction(tr("menu_settings"), self)
        settings_act.triggered.connect(self._open_settings)
        file_menu.addAction(settings_act)

        help_menu = menubar.addMenu(tr("menu_help"))
        shortcuts_act = QAction(tr("menu_shortcuts"), self)
        shortcuts_act.triggered.connect(
            lambda: QMessageBox.information(self, tr("shortcuts_title"), tr("shortcuts_body"))
        )
        help_menu.addAction(shortcuts_act)

        update_act = QAction(tr("menu_check_updates"), self)
        update_act.triggered.connect(lambda: self._check_updates(manual=True))
        help_menu.addAction(update_act)

        about_act = QAction(tr("menu_about"), self)
        about_act.triggered.connect(
            lambda: QMessageBox.information(
                self, tr("about_title"), tr("about_body", version=__version__)
            )
        )
        help_menu.addAction(about_act)

    def _rebuild_recent_menu(self) -> None:
        if self._recent_menu is None:
            return
        self._recent_menu.clear()
        valid = [p for p in self.settings.recent_projects if (Path(p) / "project.json").is_file()]
        if not valid:
            empty_act = QAction(tr("menu_recent_empty"), self)
            empty_act.setEnabled(False)
            self._recent_menu.addAction(empty_act)
            return
        for proj_path in valid:
            p = Path(proj_path)
            act = QAction(p.name, self)
            act.setToolTip(str(p))
            act.triggered.connect(lambda _=False, path=str(p): self._load_project_dir(path))
            self._recent_menu.addAction(act)

    def _build_ui(self) -> None:
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)

        studio = QWidget()
        studio_layout = QVBoxLayout(studio)

        # 1) Source group
        src_group = QGroupBox(tr("source_group"))
        src_layout = QVBoxLayout(src_group)

        file_row = QHBoxLayout()
        self.open_file_btn = QPushButton(tr("btn_open_file"))
        self.file_label = QLabel(
            Path(self._source_path).name if self._source_path else tr("no_file_selected")
        )
        self.file_label.setStyleSheet("color: #bdc1c6;")
        file_row.addWidget(self.open_file_btn)
        file_row.addWidget(self.file_label, 1)
        src_layout.addLayout(file_row)

        url_row = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText(tr("url_placeholder"))
        self.download_btn = QPushButton(tr("btn_download"))
        url_row.addWidget(self.url_edit, 1)
        url_row.addWidget(self.download_btn)
        src_layout.addLayout(url_row)

        legal_lbl = QLabel(tr("url_legal_note"))
        legal_lbl.setStyleSheet("color: #9aa0a6; font-size: 11px;")
        src_layout.addWidget(legal_lbl)

        sep_row = QHBoxLayout()
        sep_row.addWidget(QLabel(tr("label_model")))
        self.model_combo = QComboBox()
        for m in MODELS:
            self.model_combo.addItem(tr(f"model_{m}"), m)
        idx = self.model_combo.findData(self.settings.model)
        if idx >= 0:
            self.model_combo.setCurrentIndex(idx)
        sep_row.addWidget(self.model_combo, 1)

        sep_row.addWidget(QLabel(tr("label_quality")))
        self.quality_combo = QComboBox()
        for q in ("fast", "balanced", "best"):
            self.quality_combo.addItem(tr(f"quality_{q}"), q)
        idx = self.quality_combo.findData(self.settings.quality)
        if idx >= 0:
            self.quality_combo.setCurrentIndex(idx)
        sep_row.addWidget(self.quality_combo)

        self.separate_btn = QPushButton(tr("btn_separate"))
        self.separate_btn.setObjectName("primaryBtn")
        self.cancel_btn = QPushButton(tr("btn_cancel"))
        self.cancel_btn.setEnabled(False)
        sep_row.addWidget(self.separate_btn)
        sep_row.addWidget(self.cancel_btn)
        src_layout.addLayout(sep_row)

        self.vram_warn_label = QLabel(tr("vram_warning"))
        self.vram_warn_label.setStyleSheet("color: #f59e0b; font-size: 11px;")
        self.vram_warn_label.setVisible(False)
        src_layout.addWidget(self.vram_warn_label)
        self.model_combo.currentIndexChanged.connect(self._update_vram_warning)
        self._update_vram_warning()

        prog_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.status_label = QLabel(tr("status_ready"))
        prog_row.addWidget(self.progress_bar, 1)
        prog_row.addWidget(self.status_label)
        src_layout.addLayout(prog_row)

        studio_layout.addWidget(src_group)

        # 2) Mixer
        self.mixer_widget = MixerWidget()
        self.mixer_widget.gain_changed.connect(self._on_mixer_gain)
        self.mixer_widget.mute_changed.connect(self._on_mixer_mute)
        self.mixer_widget.solo_changed.connect(self._on_mixer_solo)
        self.mixer_widget.channel_mode_changed.connect(self._on_mixer_channel_mode)
        self.mixer_widget.master_changed.connect(self._on_mixer_master)
        studio_layout.addWidget(self.mixer_widget, 1)

        # 3) Transport + Waveform + Loop + Real-time Effects + Metronome
        trans_group = QGroupBox(tr("transport_group"))
        trans_layout = QVBoxLayout(trans_group)

        self.waveform = WaveformWidget()
        self.waveform.seek_requested.connect(self._on_waveform_seek)
        self.waveform.loop_selected.connect(self._on_waveform_loop)
        trans_layout.addWidget(self.waveform)

        play_row = QHBoxLayout()
        self.play_btn = QPushButton(tr("btn_play"))
        self.stop_btn = QPushButton(tr("btn_stop"))
        self.loop_a_btn = QPushButton(tr("btn_loop_a"))
        self.loop_b_btn = QPushButton(tr("btn_loop_b"))
        self.loop_toggle_btn = QPushButton(tr("btn_loop_toggle"))
        self.loop_toggle_btn.setCheckable(True)
        self.loop_clear_btn = QPushButton(tr("btn_loop_clear"))
        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setMinimumWidth(95)
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        play_row.addWidget(self.play_btn)
        play_row.addWidget(self.stop_btn)
        play_row.addSpacing(8)
        play_row.addWidget(self.loop_a_btn)
        play_row.addWidget(self.loop_b_btn)
        play_row.addWidget(self.loop_toggle_btn)
        play_row.addWidget(self.loop_clear_btn)
        play_row.addStretch(1)
        play_row.addWidget(self.time_label)
        trans_layout.addLayout(play_row)

        fx_row = QHBoxLayout()
        fx_row.addWidget(QLabel(tr("label_pitch")))
        self.pitch_spin = QSpinBox()
        self.pitch_spin.setRange(-12, 12)
        self.pitch_spin.setValue(0)
        fx_row.addWidget(self.pitch_spin)

        fx_row.addWidget(QLabel(tr("label_tempo")))
        self.tempo_spin = QSpinBox()
        self.tempo_spin.setRange(50, 150)
        self.tempo_spin.setValue(100)
        self.tempo_spin.setSuffix("%")
        fx_row.addWidget(self.tempo_spin)

        self.reset_fx_btn = QPushButton(tr("btn_reset_effects"))
        fx_row.addWidget(self.reset_fx_btn)
        fx_row.addSpacing(12)

        self.metronome_cb = QCheckBox(tr("cb_metronome"))
        self.metronome_slider = QSlider(Qt.Orientation.Horizontal)
        self.metronome_slider.setRange(0, 150)
        self.metronome_slider.setValue(70)
        self.metronome_slider.setMaximumWidth(100)
        self.count_in_cb = QCheckBox(tr("cb_count_in"))
        fx_row.addWidget(self.metronome_cb)
        fx_row.addWidget(self.metronome_slider)
        fx_row.addWidget(self.count_in_cb)
        fx_row.addStretch(1)
        trans_layout.addLayout(fx_row)

        info_row = QHBoxLayout()
        self.bpm_label = QLabel(tr("label_bpm_none"))
        self.key_label = QLabel(tr("label_key", key="—"))
        self.chord_label = QLabel(tr("label_chords_none"))
        info_row.addWidget(self.bpm_label)
        info_row.addSpacing(16)
        info_row.addWidget(self.key_label)
        info_row.addSpacing(16)
        info_row.addWidget(self.chord_label, 1)
        trans_layout.addLayout(info_row)

        studio_layout.addWidget(trans_group)

        # 4) Export
        exp_group = QGroupBox(tr("export_group"))
        exp_layout = QHBoxLayout(exp_group)
        exp_layout.addWidget(QLabel(tr("label_format")))
        self.format_combo = QComboBox()
        for f in ("wav", "mp3", "flac"):
            self.format_combo.addItem(f.upper(), f)
        idx = self.format_combo.findData(self.settings.export_format)
        if idx >= 0:
            self.format_combo.setCurrentIndex(idx)
        exp_layout.addWidget(self.format_combo)

        self.export_mix_btn = QPushButton(tr("btn_export_mix"))
        self.export_stems_btn = QPushButton(tr("btn_export_stems"))
        exp_layout.addWidget(self.export_mix_btn)
        exp_layout.addWidget(self.export_stems_btn)
        exp_layout.addStretch(1)
        studio_layout.addWidget(exp_group)

        self.tabs.addTab(studio, tr("tab_studio"))

        # Batch tab
        self.batch_widget = BatchWidget(
            separator=self.separator,
            settings_provider=lambda: self.settings,
        )
        self.tabs.addTab(self.batch_widget, tr("tab_batch"))

        # Wire studio signals
        self.open_file_btn.clicked.connect(self._choose_file)
        self.download_btn.clicked.connect(self._download_url)
        self.separate_btn.clicked.connect(self._start_separate)
        self.cancel_btn.clicked.connect(self._cancel_active)
        self.play_btn.clicked.connect(self._toggle_play)
        self.stop_btn.clicked.connect(self._stop_playback)
        self.loop_a_btn.clicked.connect(self._set_loop_a)
        self.loop_b_btn.clicked.connect(self._set_loop_b)
        self.loop_toggle_btn.toggled.connect(self._on_loop_toggled)
        self.loop_clear_btn.clicked.connect(self._clear_loop)
        self.pitch_spin.valueChanged.connect(self._on_pitch_changed)
        self.tempo_spin.valueChanged.connect(self._on_tempo_changed)
        self.reset_fx_btn.clicked.connect(self._reset_effects)
        self.metronome_cb.toggled.connect(self._on_metronome_changed)
        self.metronome_slider.valueChanged.connect(self._on_metronome_changed)
        self.count_in_cb.toggled.connect(lambda _: self._schedule_mixer_save())
        self.export_mix_btn.clicked.connect(self._export_mix)
        self.export_stems_btn.clicked.connect(self._export_stems)

    # ------------------------------------------------------------------
    # Shortcuts & Drag/Drop
    # ------------------------------------------------------------------
    def _focus_is_text_input(self) -> bool:
        w = QApplication.focusWidget()
        return isinstance(w, (QLineEdit, QAbstractSpinBox, QComboBox))

    def _guard_shortcut(self, fn) -> None:
        if self._focus_is_text_input():
            return
        fn()

    def _setup_shortcuts(self) -> None:
        for sc in self._shortcuts:
            sc.setParent(None)
            sc.deleteLater()
        self._shortcuts.clear()

        def bind(seq: str, fn, guard_input: bool = True) -> None:
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            if guard_input:
                sc.activated.connect(lambda f=fn: self._guard_shortcut(f))
            else:
                sc.activated.connect(fn)
            self._shortcuts.append(sc)

        bind("Space", self._toggle_play)
        bind("Left", lambda: self._seek_relative(-5.0))
        bind("Right", lambda: self._seek_relative(5.0))
        for idx in range(6):
            bind(str(idx + 1), lambda i=idx: self.mixer_widget.toggle_mute_index(i))
        bind("L", lambda: self.loop_toggle_btn.setChecked(not self.loop_toggle_btn.isChecked()))
        bind("A", self._set_loop_a)
        bind("B", self._set_loop_b)
        bind("M", lambda: self.metronome_cb.setChecked(not self.metronome_cb.isChecked()))
        bind("Ctrl+O", self._choose_file, guard_input=False)
        bind("Ctrl+Shift+O", self._open_saved_project, guard_input=False)
        bind("Ctrl+E", self._export_mix, guard_input=False)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        mime = event.mimeData()
        if mime.hasUrls() or mime.hasText():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        mime = event.mimeData()
        if mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile():
                    local = Path(url.toLocalFile())
                    if local.is_dir() and (local / "project.json").is_file():
                        self._load_project_dir(str(local))
                        return
                    if local.is_file() and local.suffix.lower() in AUDIO_EXTENSIONS:
                        self._source_path = str(local)
                        self.file_label.setText(local.name)
                        return
                elif url.scheme() in ("http", "https"):
                    self.url_edit.setText(url.toString())
                    return
        if mime.hasText():
            txt = mime.text().strip()
            if txt.startswith(("http://", "https://")):
                self.url_edit.setText(txt)

    # ------------------------------------------------------------------
    # Live Language Switch
    # ------------------------------------------------------------------
    def _rebuild_ui(self) -> None:
        """Rebuild menus and widgets in-place after a language change."""
        if self._analysis_worker is not None:
            self._analysis_worker.cancel()
        if self._analysis_thread is not None:
            try:
                if self._analysis_thread.isRunning():
                    self._analysis_thread.quit()
                    self._analysis_thread.wait(2000)
            except RuntimeError:
                pass
            self._analysis_thread = None
            self._analysis_worker = None

        saved = {
            "source_path": self._source_path,
            "url_text": self.url_edit.text(),
            "model": self.model_combo.currentData(),
            "quality": self.quality_combo.currentData(),
            "format": self.format_combo.currentData(),
            "pitch": self.pitch_spin.value(),
            "tempo": self.tempo_spin.value(),
            "metronome_on": self.metronome_cb.isChecked(),
            "metronome_gain": self.metronome_slider.value(),
            "count_in": self.count_in_cb.isChecked(),
            "loop_enabled": self.loop_toggle_btn.isChecked(),
            "tab_index": self.tabs.currentIndex(),
            "mixer_states": self.mixer.get_states(),
            "mixer_master": self.mixer.master,
            "batch_state": self.batch_widget.export_state(),
        }

        self.setWindowTitle(tr("app_title"))
        self._build_menu()
        self._build_ui()
        self._setup_shortcuts()

        # Restore UI selections
        self._source_path = saved["source_path"]
        self.file_label.setText(
            Path(self._source_path).name if self._source_path else tr("no_file_selected")
        )
        self.url_edit.setText(saved["url_text"])
        for combo, key in (
            (self.model_combo, "model"),
            (self.quality_combo, "quality"),
            (self.format_combo, "format"),
        ):
            idx = combo.findData(saved[key])
            if idx >= 0:
                combo.setCurrentIndex(idx)

        self.pitch_spin.blockSignals(True)
        self.tempo_spin.blockSignals(True)
        self.pitch_spin.setValue(saved["pitch"])
        self.tempo_spin.setValue(saved["tempo"])
        self.pitch_spin.blockSignals(False)
        self.tempo_spin.blockSignals(False)

        self.metronome_cb.blockSignals(True)
        self.metronome_slider.blockSignals(True)
        self.metronome_cb.setChecked(saved["metronome_on"])
        self.metronome_slider.setValue(saved["metronome_gain"])
        self.metronome_cb.blockSignals(False)
        self.metronome_slider.blockSignals(False)
        self.count_in_cb.setChecked(saved["count_in"])

        self.loop_toggle_btn.blockSignals(True)
        self.loop_toggle_btn.setChecked(saved["loop_enabled"])
        self.loop_toggle_btn.blockSignals(False)

        if self._original_stems:
            self.mixer_widget.set_stems(list(self._original_stems.keys()))
            self.mixer_widget.restore_states(saved["mixer_states"], saved["mixer_master"])
            self.waveform.set_data(self._peaks, self.mixer.duration_sec)
            self.waveform.set_loop(
                self.mixer.loop_start_sec,
                self.mixer.loop_end_sec,
                self.mixer.loop_enabled,
            )
            if self._analysis_data:
                self.waveform.set_chords(self._analysis_data.get("chords") or [])
                self.key_label.setText(
                    tr("label_key", key=format_key_display(self._analysis_data.get("key", "")))
                )
                self._update_analysis_labels(self.mixer.position_sec)

        self.batch_widget.restore_state(saved["batch_state"])
        self.tabs.setCurrentIndex(saved["tab_index"])
        self._update_transport_ui()

    # ------------------------------------------------------------------
    # Mixer / Loop / Effects / Metronome handlers
    # ------------------------------------------------------------------
    def _on_mixer_gain(self, name: str, gain: float) -> None:
        self.mixer.set_gain(name, gain)
        self._schedule_mixer_save()

    def _on_mixer_mute(self, name: str, mute: bool) -> None:
        self.mixer.set_mute(name, mute)
        self._schedule_mixer_save()

    def _on_mixer_solo(self, name: str, solo: bool) -> None:
        self.mixer.set_solo(name, solo)
        self._schedule_mixer_save()

    def _on_mixer_channel_mode(self, name: str, mode: str) -> None:
        self.mixer.set_channel_mode(name, mode)
        self._schedule_mixer_save()

    def _on_mixer_master(self, master: float) -> None:
        self.mixer.set_master(master)
        self._schedule_mixer_save()

    def _on_waveform_seek(self, sec: float) -> None:
        self.mixer.seek(sec)
        self._update_transport_ui()

    def _on_waveform_loop(self, start_sec: float, end_sec: float) -> None:
        self.mixer.set_loop(start_sec, end_sec)
        self.mixer.set_loop_enabled(True)
        self.loop_toggle_btn.blockSignals(True)
        self.loop_toggle_btn.setChecked(True)
        self.loop_toggle_btn.blockSignals(False)
        self.waveform.set_loop(self.mixer.loop_start_sec, self.mixer.loop_end_sec, True)
        self._schedule_mixer_save()

    def _set_loop_a(self) -> None:
        if not self._original_stems:
            return
        a = self.mixer.position_sec
        b = self.mixer.loop_end_sec
        if b is None or b <= a + 0.1:
            b = min(self.mixer.duration_sec, a + 5.0)
        if b > a + 0.1:
            self.mixer.set_loop(a, b)
            self.waveform.set_loop(
                self.mixer.loop_start_sec, self.mixer.loop_end_sec, self.mixer.loop_enabled
            )
            self._schedule_mixer_save()

    def _set_loop_b(self) -> None:
        if not self._original_stems:
            return
        b = self.mixer.position_sec
        a = self.mixer.loop_start_sec
        if a is None or b <= a + 0.1:
            a = max(0.0, b - 5.0)
        if b > a + 0.1:
            self.mixer.set_loop(a, b)
            self.mixer.set_loop_enabled(True)
            self.loop_toggle_btn.blockSignals(True)
            self.loop_toggle_btn.setChecked(True)
            self.loop_toggle_btn.blockSignals(False)
            self.waveform.set_loop(self.mixer.loop_start_sec, self.mixer.loop_end_sec, True)
            self._schedule_mixer_save()

    def _on_loop_toggled(self, checked: bool) -> None:
        self.mixer.set_loop_enabled(checked)
        self.waveform.set_loop(self.mixer.loop_start_sec, self.mixer.loop_end_sec, checked)
        self._schedule_mixer_save()

    def _clear_loop(self) -> None:
        self.mixer.clear_loop()
        self.loop_toggle_btn.blockSignals(True)
        self.loop_toggle_btn.setChecked(False)
        self.loop_toggle_btn.blockSignals(False)
        self.waveform.set_loop(None, None, False)
        self._schedule_mixer_save()

    def _on_pitch_changed(self, value: int) -> None:
        self.mixer.set_pitch(float(value))
        self._schedule_mixer_save()

    def _on_tempo_changed(self, value: int) -> None:
        self.mixer.set_tempo(value / 100.0)
        self._update_analysis_labels(self.mixer.position_sec)
        self._schedule_mixer_save()

    def _reset_effects(self) -> None:
        self.pitch_spin.setValue(0)
        self.tempo_spin.setValue(100)

    def _on_metronome_changed(self, *args) -> None:
        self.mixer.set_metronome(
            self.metronome_cb.isChecked(), self.metronome_slider.value() / 100.0
        )
        self._schedule_mixer_save()

    # ------------------------------------------------------------------
    # Mixer State Persistence (project_dir/mixer.json)
    # ------------------------------------------------------------------
    def _schedule_mixer_save(self) -> None:
        if self._project_dir is not None:
            self._mixer_save_timer.start()

    def _save_mixer_state(self) -> None:
        if self._project_dir is None or not self._original_stems:
            return
        states = self.mixer.get_states()
        payload = {
            "stems": {
                name: {
                    "gain": st.gain,
                    "mute": st.mute,
                    "solo": st.solo,
                    "channel_mode": st.channel_mode,
                }
                for name, st in states.items()
            },
            "master": self.mixer.master,
            "loop_start_sec": self.mixer.loop_start_sec,
            "loop_end_sec": self.mixer.loop_end_sec,
            "loop_enabled": self.mixer.loop_enabled,
            "tempo": self.mixer.tempo,
            "pitch": self.mixer.pitch,
            "metronome_enabled": self.mixer.metronome_enabled,
            "metronome_gain": self.mixer.metronome_gain,
            "count_in": self.count_in_cb.isChecked(),
        }
        try:
            (self._project_dir / "mixer.json").write_text(
                json.dumps(payload, indent=2), encoding="utf-8"
            )
        except OSError:
            pass

    def _load_mixer_state(self, project_dir: Path) -> None:
        p = project_dir / "mixer.json"
        if not p.is_file():
            return
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return
        if not isinstance(data, dict):
            return

        for name, vals in (data.get("stems") or {}).items():
            if isinstance(vals, dict):
                self.mixer.set_gain(name, float(vals.get("gain", 1.0)))
                self.mixer.set_mute(name, bool(vals.get("mute", False)))
                self.mixer.set_solo(name, bool(vals.get("solo", False)))
                self.mixer.set_channel_mode(name, str(vals.get("channel_mode", "stereo")))
        self.mixer.set_master(float(data.get("master", 1.0)))
        self.mixer_widget.restore_states(self.mixer.get_states(), self.mixer.master)

        ls = data.get("loop_start_sec")
        le = data.get("loop_end_sec")
        lenabled = bool(data.get("loop_enabled", False))
        if ls is not None and le is not None:
            self.mixer.set_loop(float(ls), float(le))
        self.mixer.set_loop_enabled(lenabled)
        self.loop_toggle_btn.blockSignals(True)
        self.loop_toggle_btn.setChecked(lenabled)
        self.loop_toggle_btn.blockSignals(False)
        self.waveform.set_loop(self.mixer.loop_start_sec, self.mixer.loop_end_sec, lenabled)

        pitch_val = int(round(float(data.get("pitch", 0.0))))
        tempo_pct = int(round(float(data.get("tempo", 1.0)) * 100))
        self.pitch_spin.setValue(max(-12, min(12, pitch_val)))
        self.tempo_spin.setValue(max(50, min(150, tempo_pct)))

        met_on = bool(data.get("metronome_enabled", False))
        met_gain = int(round(float(data.get("metronome_gain", 0.7)) * 100))
        self.metronome_cb.setChecked(met_on)
        self.metronome_slider.setValue(max(0, min(150, met_gain)))
        self.count_in_cb.setChecked(bool(data.get("count_in", False)))

    # ------------------------------------------------------------------
    # Jobs & Separation / Export
    # ------------------------------------------------------------------
    def _update_vram_warning(self) -> None:
        model_name = self.model_combo.currentData()
        self.vram_warn_label.setVisible(bool(model_name and should_warn_vram(model_name)))

    def _set_busy(self, busy: bool) -> None:
        self.open_file_btn.setEnabled(not busy)
        self.download_btn.setEnabled(not busy)
        self.separate_btn.setEnabled(not busy)
        self.export_mix_btn.setEnabled(not busy)
        self.export_stems_btn.setEnabled(not busy)
        self.cancel_btn.setEnabled(busy)

    def _start_job(self, worker: BaseWorker, on_done) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._set_busy(True)
        worker.progress.connect(self._on_job_progress)
        worker.finished.connect(on_done)
        worker.failed.connect(self._on_job_failed)
        worker.cancelled.connect(self._on_job_cancelled)
        self._active_thread, self._active_worker = start_worker_in_thread(worker, self)

    def _on_job_progress(self, frac: float, msg: str) -> None:
        if frac < 0:
            self.progress_bar.setRange(0, 0)
        else:
            if self.progress_bar.maximum() == 0:
                self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(int(round(frac * 100)))
        self.status_label.setText(msg)

    def _on_job_failed(self, err: str) -> None:
        self._set_busy(False)
        self._active_worker = None
        if self.progress_bar.maximum() == 0:
            self.progress_bar.setRange(0, 100)
        self.status_label.setText(tr("error_title"))
        QMessageBox.critical(self, tr("error_title"), err)

    def _on_job_cancelled(self) -> None:
        self._set_busy(False)
        self._active_worker = None
        if self.progress_bar.maximum() == 0:
            self.progress_bar.setRange(0, 100)
        self.status_label.setText(tr("status_cancelled"))

    def _cancel_active(self) -> None:
        if self._active_worker is not None:
            self._active_worker.cancel()
            self.cancel_btn.setEnabled(False)

    def _choose_file(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(
            self, tr("btn_open_file"), "", tr("file_filter_audio")
        )
        if fp:
            self._source_path = fp
            self.file_label.setText(Path(fp).name)

    def _download_url(self) -> None:
        url = self.url_edit.text().strip()
        if not url:
            QMessageBox.warning(self, tr("warning_title"), tr("err_empty_url"))
            return
        dl_dir = Path(self.settings.output_dir) / "_downloads"
        worker = DownloadWorker(url, dl_dir)
        self._start_job(worker, self._on_download_done)

    def _on_download_done(self, path: Path) -> None:
        self._set_busy(False)
        self._active_worker = None
        self._source_path = str(path)
        self.file_label.setText(path.name)
        self.progress_bar.setValue(100)
        self.status_label.setText(tr("status_done"))

    def _start_separate(self) -> None:
        model_name = self.model_combo.currentData()
        quality = self.quality_combo.currentData()
        skip_cache = False

        if self._source_path:
            source = self._source_path
            is_url = False
            try:
                source_hash = compute_file_hash(source)
                cache = ResultCache(self.settings.output_dir)
                cached_dir = cache.get(make_cache_key(source_hash, model_name, quality))
            except OSError:
                cached_dir = None

            if cached_dir is not None:
                box = QMessageBox(self)
                box.setWindowTitle(tr("cache_hit_title"))
                box.setText(tr("cache_hit_body"))
                open_btn = box.addButton(tr("cache_btn_open"), QMessageBox.ButtonRole.AcceptRole)
                resep_btn = box.addButton(
                    tr("cache_btn_reseparate"), QMessageBox.ButtonRole.DestructiveRole
                )
                cancel_btn = box.addButton(tr("btn_cancel"), QMessageBox.ButtonRole.RejectRole)
                box.exec()
                clicked = box.clickedButton()
                if clicked == open_btn:
                    self._load_project_dir(str(cached_dir))
                    return
                if clicked == cancel_btn or clicked != resep_btn:
                    return
                skip_cache = True
        elif self.url_edit.text().strip():
            source = self.url_edit.text().strip()
            is_url = True
        else:
            QMessageBox.warning(self, tr("warning_title"), tr("err_no_source"))
            return

        self.mixer.stop()
        worker = SeparateWorker(
            separator=self.separator,
            source=source,
            is_url=is_url,
            model_name=model_name,
            device=self.settings.device,
            output_dir=self.settings.output_dir,
            quality=quality,
            skip_cache=skip_cache,
        )
        self._start_job(worker, self._on_separate_done)

    def _on_separate_done(self, result: dict[str, Any]) -> None:
        self._set_busy(False)
        self._active_worker = None
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.status_label.setText(tr("status_done"))
        pdir = Path(result["project_dir"])
        record_recent_project(self.settings, pdir)
        self._rebuild_recent_menu()
        self.load_stems_into_studio(
            stems=result["stems"],
            song_name=result["name"],
            project_dir=pdir,
        )

    def load_stems_into_studio(
        self,
        stems: dict[str, np.ndarray],
        song_name: str,
        project_dir: Path | None = None,
    ) -> None:
        """Load separated stems into the mixer, compute waveform peaks, and start analysis."""
        self._mixer_save_timer.stop()
        if self._project_dir is not None and self._original_stems:
            self._save_mixer_state()

        self.mixer.stop()
        self._song_name = song_name
        self._project_dir = project_dir
        self._original_stems = stems
        self._analysis_data = None
        self.bpm_label.setText(tr("label_bpm_none"))
        self.key_label.setText(tr("label_key", key="—"))
        self.chord_label.setText(tr("label_chords_none"))

        self.pitch_spin.setValue(0)
        self.tempo_spin.setValue(100)
        self.mixer.clear_loop()
        self.loop_toggle_btn.blockSignals(True)
        self.loop_toggle_btn.setChecked(False)
        self.loop_toggle_btn.blockSignals(False)

        self.mixer.set_stems(stems, preserve_relative_pos=False, reset_mixer=True)
        self.mixer_widget.set_stems(list(stems.keys()))
        self._peaks = compute_peaks(stems)
        self.waveform.set_data(self._peaks, self.mixer.duration_sec)
        self.waveform.set_loop(None, None, False)
        self.waveform.set_chords([])

        if project_dir is not None:
            self._load_mixer_state(project_dir)

        self._update_transport_ui()
        self._start_analysis(stems, project_dir)

    def _start_analysis(
        self, stems: dict[str, np.ndarray], project_dir: Path | None
    ) -> None:
        if self._analysis_worker is not None:
            self._analysis_worker.cancel()
        worker = AnalysisWorker(stems=stems, sr=DEFAULT_SR, project_dir=project_dir)
        worker.finished.connect(self._on_analysis_done)
        self._analysis_thread, self._analysis_worker = start_worker_in_thread(worker, self)

    def _on_analysis_done(self, data: dict[str, Any]) -> None:
        self._analysis_worker = None
        self._analysis_data = data
        bpm = float(data.get("bpm") or 0.0)
        beats_sec = data.get("beats_sec") or []
        if beats_sec:
            beat_samples = np.round(np.asarray(beats_sec, dtype=np.float64) * DEFAULT_SR).astype(
                np.int64
            )
            self.mixer.set_beats(beat_samples, downbeat_every=4, bpm=bpm if bpm > 0 else None)
        else:
            self.mixer.set_beats(np.zeros(0, dtype=np.int64), bpm=bpm if bpm > 0 else None)
        self.waveform.set_chords(data.get("chords") or [])
        self.key_label.setText(tr("label_key", key=format_key_display(data.get("key", ""))))
        self._update_analysis_labels(self.mixer.position_sec)

    def _update_analysis_labels(self, pos_sec: float) -> None:
        data = self._analysis_data
        if not data:
            return
        bpm = float(data.get("bpm") or 0.0)
        if bpm > 0:
            eff = bpm * self.mixer.tempo
            self.bpm_label.setText(tr("label_bpm", bpm=bpm, eff=eff))
        else:
            self.bpm_label.setText(tr("label_bpm_none"))

        chords = data.get("chords") or []
        curr_lbl = "—"
        nxt_lbl = "—"
        for i, ch in enumerate(chords):
            if ch["start"] <= pos_sec <= ch["end"]:
                curr_lbl = ch["label"]
                if i + 1 < len(chords):
                    nxt_lbl = chords[i + 1]["label"]
                break
        if curr_lbl == "—":
            self.chord_label.setText(tr("label_chords_none"))
        else:
            self.chord_label.setText(tr("label_chords", curr=curr_lbl, nxt=nxt_lbl))

    def _toggle_play(self) -> None:
        if not self._original_stems:
            return
        if self.mixer.playing:
            self.mixer.pause()
            self.play_btn.setText(tr("btn_play"))
        else:
            try:
                self.mixer.play(count_in=self.count_in_cb.isChecked())
                self.play_btn.setText(tr("btn_pause"))
            except AudioDeviceError as exc:
                QMessageBox.critical(
                    self, tr("error_title"), tr("err_audio_device", err=str(exc))
                )

    def _stop_playback(self) -> None:
        self.mixer.stop()
        self.play_btn.setText(tr("btn_play"))
        self._update_transport_ui()

    def _seek_relative(self, delta_sec: float) -> None:
        if not self._original_stems:
            return
        self.mixer.seek(self.mixer.position_sec + delta_sec)
        self._update_transport_ui()

    def _update_transport_ui(self) -> None:
        dur = self.mixer.duration_sec
        pos = self.mixer.position_sec
        self.time_label.setText(f"{_fmt_time(pos)} / {_fmt_time(dur)}")
        self.waveform.set_position(pos)
        if not self.mixer.playing and self.play_btn.text() != tr("btn_play"):
            self.play_btn.setText(tr("btn_play"))
        self._update_analysis_labels(pos)

    def _effects_suffix(self) -> str:
        parts: list[str] = []
        p = self.pitch_spin.value()
        t = self.tempo_spin.value()
        if p != 0:
            parts.append(f"{p:+d}st")
        if t != 100:
            parts.append(f"{t}%")
        return f" ({', '.join(parts)})" if parts else ""

    def _default_mix_filename(self, fmt: str) -> str:
        base = sanitize_name(self._song_name or "track")
        muted = self.mixer_widget.muted_stems()
        fx = self._effects_suffix()
        if muted:
            return f"{base} - backing (no {', '.join(muted)}){fx}.{fmt}"
        return f"{base} - backing{fx}.{fmt}"

    def _export_mix(self) -> None:
        if not self._original_stems:
            QMessageBox.warning(self, tr("warning_title"), tr("err_no_stems"))
            return
        fmt = self.format_combo.currentData()
        start_dir = str(self._project_dir or self.settings.output_dir)
        os.makedirs(start_dir, exist_ok=True)
        default_path = str(Path(start_dir) / self._default_mix_filename(fmt))
        out_path, _ = QFileDialog.getSaveFileName(
            self, tr("save_mix_title"), default_path, f"*.{fmt}"
        )
        if not out_path:
            return
        mix = self.mixer.mixdown()
        worker = ExportWorker(
            tasks=[(Path(out_path), mix)],
            sr=DEFAULT_SR,
            fmt=fmt,
            bitrate=self.settings.mp3_bitrate,
            tempo=self.tempo_spin.value() / 100.0,
            semitones=float(self.pitch_spin.value()),
        )
        self._start_job(worker, self._on_export_mix_done)

    def _on_export_mix_done(self, paths: list[Path]) -> None:
        self._set_busy(False)
        self._active_worker = None
        self.progress_bar.setValue(100)
        self.status_label.setText(tr("status_done"))
        if paths:
            QMessageBox.information(self, tr("info_title"), tr("export_done", path=str(paths[0])))

    def _export_stems(self) -> None:
        if not self._original_stems:
            QMessageBox.warning(self, tr("warning_title"), tr("err_no_stems"))
            return
        fmt = self.format_combo.currentData()
        start_dir = str(self._project_dir or self.settings.output_dir)
        os.makedirs(start_dir, exist_ok=True)
        folder = QFileDialog.getExistingDirectory(self, tr("select_export_folder"), start_dir)
        if not folder:
            return
        base = sanitize_name(self._song_name or "track")
        fx = self._effects_suffix()
        tasks = [
            (Path(folder) / f"{base} - {sname}{fx}.{fmt}", arr)
            for sname, arr in self._original_stems.items()
        ]
        worker = ExportWorker(
            tasks=tasks,
            sr=DEFAULT_SR,
            fmt=fmt,
            bitrate=self.settings.mp3_bitrate,
            tempo=self.tempo_spin.value() / 100.0,
            semitones=float(self.pitch_spin.value()),
        )
        self._start_job(worker, self._on_export_stems_done)

    def _on_export_stems_done(self, paths: list[Path]) -> None:
        self._set_busy(False)
        self._active_worker = None
        self.progress_bar.setValue(100)
        self.status_label.setText(tr("status_done"))
        if paths:
            QMessageBox.information(
                self, tr("info_title"), tr("export_stems_done", path=str(paths[0].parent))
            )

    def _load_project_dir(self, folder: str) -> None:
        try:
            meta, stems = load_project(folder)
        except Exception:
            QMessageBox.warning(self, tr("warning_title"), tr("err_invalid_project"))
            return
        if not stems:
            QMessageBox.warning(self, tr("warning_title"), tr("err_invalid_project"))
            return
        name = str(meta.get("name") or Path(folder).name)
        record_recent_project(self.settings, folder)
        self._rebuild_recent_menu()
        self.load_stems_into_studio(stems=stems, song_name=name, project_dir=Path(folder))
        self.status_label.setText(tr("open_project_loaded", name=name))

    def _open_saved_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, tr("select_project_folder"), self.settings.output_dir
        )
        if not folder:
            return
        self._load_project_dir(folder)

    def _open_output_folder(self) -> None:
        out_dir = Path(self.settings.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(out_dir)))

    def _open_settings(self) -> None:
        old_lang = self.settings.language
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec():
            self.settings = dlg.result_settings()
            save_settings(self.settings)
            if self.settings.language != old_lang:
                busy = (
                    self._active_worker is not None
                    or self.batch_widget._worker is not None
                )
                if busy:
                    QMessageBox.information(self, tr("info_title"), tr("lang_deferred"))
                else:
                    set_language(self.settings.language)
                    self._rebuild_ui()

    def _check_updates(self, manual: bool = True) -> None:
        repo = self.settings.update_repo.strip()
        if not repo:
            if manual:
                QMessageBox.information(self, tr("info_title"), tr("update_no_repo"))
            return
        if self._update_worker is not None:
            return
        worker = UpdateCheckWorker(repo=repo, current_version=__version__)
        worker.finished.connect(lambda info, m=manual: self._on_update_checked(info, m))
        worker.failed.connect(lambda _err, m=manual: self._on_update_checked(None, m))
        self._update_thread, self._update_worker = start_worker_in_thread(worker, self)

    def _on_update_checked(self, info, manual: bool) -> None:
        self._update_worker = None
        if info is None:
            if manual:
                QMessageBox.information(self, tr("info_title"), tr("update_up_to_date"))
            return
        box = QMessageBox(self)
        box.setWindowTitle(tr("update_available_title"))
        box.setText(tr("update_available_body", version=info.version, body=info.body or ""))
        open_btn = box.addButton(tr("update_btn_open"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("update_btn_close"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() == open_btn:
            QDesktopServices.openUrl(QUrl(info.html_url))

    def closeEvent(self, event) -> None:
        self._timer.stop()
        self._mixer_save_timer.stop()
        self._save_mixer_state()
        self.mixer.close()
        if self._active_worker is not None:
            self._active_worker.cancel()
        if self._active_thread is not None:
            try:
                if self._active_thread.isRunning():
                    self._active_thread.quit()
                    self._active_thread.wait(3000)
            except RuntimeError:
                pass
        if self._analysis_worker is not None:
            self._analysis_worker.cancel()
        if self._analysis_thread is not None:
            try:
                if self._analysis_thread.isRunning():
                    self._analysis_thread.quit()
                    self._analysis_thread.wait(2000)
            except RuntimeError:
                pass
        if self._update_worker is not None:
            self._update_worker.cancel()
        if self._update_thread is not None:
            try:
                if self._update_thread.isRunning():
                    self._update_thread.quit()
                    self._update_thread.wait(2000)
            except RuntimeError:
                pass
        self.batch_widget.shutdown()
        super().closeEvent(event)
