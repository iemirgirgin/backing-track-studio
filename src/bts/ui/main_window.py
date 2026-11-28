"""Main application window for Backing Track Studio."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from bts.analysis import format_key_display
from bts.audio_io import DEFAULT_SR
from bts.downloader import sanitize_name
from bts.i18n import tr
from bts.jobs import (
    AnalysisWorker,
    BaseWorker,
    DownloadWorker,
    EffectsWorker,
    ExportWorker,
    SeparateWorker,
    start_worker_in_thread,
)
from bts.player import AudioDeviceError, MixerEngine
from bts.separator import MODELS, Separator, load_project, should_warn_vram
from bts.settings import Settings, save_settings
from bts.ui.batch_widget import BatchWidget
from bts.ui.mixer_widget import MixerWidget
from bts.ui.settings_dialog import SettingsDialog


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
        self._current_stems: dict[str, np.ndarray] = {}
        self._analysis_data: dict[str, Any] | None = None
        self._seeking = False

        self._active_thread = None
        self._active_worker: BaseWorker | None = None
        self._analysis_thread = None
        self._analysis_worker: AnalysisWorker | None = None

        self.setWindowTitle(tr("app_title"))
        self.resize(900, 680)

        self._build_menu()
        self._build_ui()

        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._update_transport_ui)
        self._timer.start()

    def _build_menu(self) -> None:
        menubar = self.menuBar()
        file_menu = menubar.addMenu(tr("menu_file"))

        open_proj_act = QAction(tr("menu_open_project"), self)
        open_proj_act.triggered.connect(self._open_saved_project)
        file_menu.addAction(open_proj_act)

        open_out_act = QAction(tr("menu_open_output"), self)
        open_out_act.triggered.connect(self._open_output_folder)
        file_menu.addAction(open_out_act)

        file_menu.addSeparator()

        settings_act = QAction(tr("menu_settings"), self)
        settings_act.triggered.connect(self._open_settings)
        file_menu.addAction(settings_act)

        help_menu = menubar.addMenu(tr("menu_help"))
        about_act = QAction(tr("menu_about"), self)
        about_act.triggered.connect(
            lambda: QMessageBox.information(self, tr("about_title"), tr("about_body"))
        )
        help_menu.addAction(about_act)

    def _build_ui(self) -> None:
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)

        # Studio tab
        studio = QWidget()
        studio_layout = QVBoxLayout(studio)

        # 1) Source group
        src_group = QGroupBox(tr("source_group"))
        src_layout = QVBoxLayout(src_group)

        file_row = QHBoxLayout()
        self.open_file_btn = QPushButton(tr("btn_open_file"))
        self.file_label = QLabel(tr("no_file_selected"))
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
        self.mixer_widget.gain_changed.connect(self.mixer.set_gain)
        self.mixer_widget.mute_changed.connect(self.mixer.set_mute)
        self.mixer_widget.solo_changed.connect(self.mixer.set_solo)
        self.mixer_widget.master_changed.connect(self.mixer.set_master)
        studio_layout.addWidget(self.mixer_widget, 1)

        # 3) Transport + Pitch/Tempo
        trans_group = QGroupBox(tr("transport_group"))
        trans_layout = QVBoxLayout(trans_group)

        play_row = QHBoxLayout()
        self.play_btn = QPushButton(tr("btn_play"))
        self.stop_btn = QPushButton(tr("btn_stop"))
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setMinimumWidth(95)
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        play_row.addWidget(self.play_btn)
        play_row.addWidget(self.stop_btn)
        play_row.addWidget(self.seek_slider, 1)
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

        self.apply_fx_btn = QPushButton(tr("btn_apply_effects"))
        self.reset_fx_btn = QPushButton(tr("btn_reset_effects"))
        fx_row.addWidget(self.apply_fx_btn)
        fx_row.addWidget(self.reset_fx_btn)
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
        self.seek_slider.sliderPressed.connect(self._on_seek_start)
        self.seek_slider.sliderReleased.connect(self._on_seek_end)
        self.apply_fx_btn.clicked.connect(self._apply_effects)
        self.reset_fx_btn.clicked.connect(self._reset_effects)
        self.export_mix_btn.clicked.connect(self._export_mix)
        self.export_stems_btn.clicked.connect(self._export_stems)

    def _set_busy(self, busy: bool) -> None:
        self.open_file_btn.setEnabled(not busy)
        self.download_btn.setEnabled(not busy)
        self.separate_btn.setEnabled(not busy)
        self.apply_fx_btn.setEnabled(not busy)
        self.reset_fx_btn.setEnabled(not busy)
        self.export_mix_btn.setEnabled(not busy)
        self.export_stems_btn.setEnabled(not busy)
        self.cancel_btn.setEnabled(busy)

    def _start_job(self, worker: BaseWorker, on_done) -> None:
        self.progress_bar.setValue(0)
        self._set_busy(True)
        worker.progress.connect(self._on_job_progress)
        worker.finished.connect(on_done)
        worker.failed.connect(self._on_job_failed)
        worker.cancelled.connect(self._on_job_cancelled)
        self._active_thread, self._active_worker = start_worker_in_thread(worker, self)

    def _update_vram_warning(self) -> None:
        model_name = self.model_combo.currentData()
        self.vram_warn_label.setVisible(bool(model_name and should_warn_vram(model_name)))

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
        self.status_label.setText(tr("error_title"))
        QMessageBox.critical(self, tr("error_title"), err)

    def _on_job_cancelled(self) -> None:
        self._set_busy(False)
        self._active_worker = None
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
        if self._source_path:
            source = self._source_path
            is_url = False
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
            model_name=self.model_combo.currentData(),
            device=self.settings.device,
            output_dir=self.settings.output_dir,
            quality=self.quality_combo.currentData(),
        )
        self._start_job(worker, self._on_separate_done)

    def _on_separate_done(self, result: dict[str, Any]) -> None:
        self._set_busy(False)
        self._active_worker = None
        self.progress_bar.setValue(100)
        self.status_label.setText(tr("status_done"))
        self.load_stems_into_studio(
            stems=result["stems"],
            song_name=result["name"],
            project_dir=Path(result["project_dir"]),
        )

    def load_stems_into_studio(
        self,
        stems: dict[str, np.ndarray],
        song_name: str,
        project_dir: Path | None = None,
    ) -> None:
        """Load separated stems into the mixer and reset transport/effects."""
        self.mixer.stop()
        self._song_name = song_name
        self._project_dir = project_dir
        self._original_stems = stems
        self._current_stems = stems
        self._analysis_data = None
        self.bpm_label.setText(tr("label_bpm_none"))
        self.key_label.setText(tr("label_key", key="—"))
        self.chord_label.setText(tr("label_chords_none"))
        self.pitch_spin.setValue(0)
        self.tempo_spin.setValue(100)
        self.mixer.set_stems(stems, preserve_relative_pos=False, reset_mixer=True)
        self.mixer_widget.set_stems(list(stems.keys()))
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
        if not self._current_stems:
            return
        if self.mixer.playing:
            self.mixer.pause()
            self.play_btn.setText(tr("btn_play"))
        else:
            try:
                self.mixer.play()
                self.play_btn.setText(tr("btn_pause"))
            except AudioDeviceError as exc:
                QMessageBox.critical(
                    self, tr("error_title"), tr("err_audio_device", err=str(exc))
                )

    def _stop_playback(self) -> None:
        self.mixer.stop()
        self.play_btn.setText(tr("btn_play"))
        self._update_transport_ui()

    def _on_seek_start(self) -> None:
        self._seeking = True

    def _on_seek_end(self) -> None:
        self._seeking = False
        dur = self.mixer.duration_sec
        if dur > 0:
            frac = self.seek_slider.value() / 1000.0
            self.mixer.seek(frac * dur)
        self._update_transport_ui()

    def _update_transport_ui(self) -> None:
        dur = self.mixer.duration_sec
        pos = self.mixer.position_sec
        self.time_label.setText(f"{_fmt_time(pos)} / {_fmt_time(dur)}")
        if not self._seeking:
            val = int(round((pos / dur) * 1000)) if dur > 0 else 0
            self.seek_slider.blockSignals(True)
            self.seek_slider.setValue(val)
            self.seek_slider.blockSignals(False)
        if not self.mixer.playing and self.play_btn.text() != tr("btn_play"):
            self.play_btn.setText(tr("btn_play"))
        self._update_analysis_labels(pos)

    def _apply_effects(self) -> None:
        if not self._original_stems:
            QMessageBox.warning(self, tr("warning_title"), tr("err_no_stems"))
            return
        tempo = self.tempo_spin.value() / 100.0
        semitones = float(self.pitch_spin.value())
        if abs(tempo - 1.0) < 1e-6 and abs(semitones) < 1e-6:
            self._current_stems = self._original_stems
            self.mixer.set_stems(
                self._current_stems, preserve_relative_pos=True, reset_mixer=False
            )
            self._update_transport_ui()
            return

        worker = EffectsWorker(
            stems=self._original_stems,
            sr=DEFAULT_SR,
            tempo=tempo,
            semitones=semitones,
        )
        self._start_job(worker, self._on_effects_done)

    def _on_effects_done(self, processed: dict[str, np.ndarray]) -> None:
        self._set_busy(False)
        self._active_worker = None
        self._current_stems = processed
        self.mixer.set_stems(processed, preserve_relative_pos=True, reset_mixer=False)
        self.progress_bar.setValue(100)
        self.status_label.setText(tr("status_done"))
        self._update_transport_ui()

    def _reset_effects(self) -> None:
        self.pitch_spin.setValue(0)
        self.tempo_spin.setValue(100)
        if self._original_stems:
            self._current_stems = self._original_stems
            self.mixer.set_stems(
                self._current_stems, preserve_relative_pos=True, reset_mixer=False
            )
            self._update_transport_ui()

    def _default_mix_filename(self, fmt: str) -> str:
        base = sanitize_name(self._song_name or "track")
        muted = self.mixer_widget.muted_stems()
        if muted:
            return f"{base} - backing (no {', '.join(muted)}).{fmt}"
        return f"{base} - backing.{fmt}"

    def _export_mix(self) -> None:
        if not self._current_stems:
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
        if not self._current_stems:
            QMessageBox.warning(self, tr("warning_title"), tr("err_no_stems"))
            return
        fmt = self.format_combo.currentData()
        start_dir = str(self._project_dir or self.settings.output_dir)
        os.makedirs(start_dir, exist_ok=True)
        folder = QFileDialog.getExistingDirectory(self, tr("select_export_folder"), start_dir)
        if not folder:
            return
        base = sanitize_name(self._song_name or "track")
        tasks = [
            (Path(folder) / f"{base} - {sname}.{fmt}", arr)
            for sname, arr in self._current_stems.items()
        ]
        worker = ExportWorker(
            tasks=tasks,
            sr=DEFAULT_SR,
            fmt=fmt,
            bitrate=self.settings.mp3_bitrate,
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

    def _open_saved_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, tr("select_project_folder"), self.settings.output_dir
        )
        if not folder:
            return
        try:
            meta, stems = load_project(folder)
        except Exception:
            QMessageBox.warning(self, tr("warning_title"), tr("err_invalid_project"))
            return
        if not stems:
            QMessageBox.warning(self, tr("warning_title"), tr("err_invalid_project"))
            return
        name = str(meta.get("name") or Path(folder).name)
        self.load_stems_into_studio(stems=stems, song_name=name, project_dir=Path(folder))
        self.status_label.setText(tr("open_project_loaded", name=name))

    def _open_output_folder(self) -> None:
        out_dir = Path(self.settings.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(out_dir)))

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec():
            self.settings = dlg.result_settings()
            save_settings(self.settings)

    def closeEvent(self, event) -> None:
        self._timer.stop()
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
        self.batch_widget.shutdown()
        super().closeEvent(event)
