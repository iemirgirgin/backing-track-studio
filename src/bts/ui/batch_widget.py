"""Batch processing tab widget."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from bts.i18n import stem_display_name, tr
from bts.jobs import BatchItem, BatchWorker, start_worker_in_thread
from bts.separator import MODELS, Separator, should_warn_vram
from bts.settings import Settings


class BatchWidget(QWidget):
    def __init__(
        self,
        separator: Separator,
        settings_provider,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.separator = separator
        self._get_settings = settings_provider
        self._items: list[BatchItem] = []
        self._thread = None
        self._worker: BatchWorker | None = None

        root = QVBoxLayout(self)

        # Queue group
        q_group = QGroupBox(tr("batch_files_group"))
        q_layout = QVBoxLayout(q_group)

        btn_row = QHBoxLayout()
        self.add_files_btn = QPushButton(tr("btn_batch_add_files"))
        self.add_url_btn = QPushButton(tr("btn_batch_add_url"))
        self.remove_btn = QPushButton(tr("btn_batch_remove"))
        self.clear_btn = QPushButton(tr("btn_batch_clear"))
        btn_row.addWidget(self.add_files_btn)
        btn_row.addWidget(self.add_url_btn)
        btn_row.addWidget(self.remove_btn)
        btn_row.addWidget(self.clear_btn)
        btn_row.addStretch(1)
        q_layout.addLayout(btn_row)

        self.list_widget = QListWidget()
        q_layout.addWidget(self.list_widget, 1)
        root.addWidget(q_group, 1)

        # Options group
        opt_group = QGroupBox(tr("batch_options_group"))
        opt_layout = QVBoxLayout(opt_group)

        top_opts = QHBoxLayout()
        top_opts.addWidget(QLabel(tr("label_model")))
        self.model_combo = QComboBox()
        for m in MODELS:
            self.model_combo.addItem(tr(f"model_{m}"), m)
        s = self._get_settings()
        idx = self.model_combo.findData(s.model)
        if idx >= 0:
            self.model_combo.setCurrentIndex(idx)
        top_opts.addWidget(self.model_combo, 1)

        top_opts.addWidget(QLabel(tr("label_quality")))
        self.quality_combo = QComboBox()
        for q in ("fast", "balanced", "best"):
            self.quality_combo.addItem(tr(f"quality_{q}"), q)
        idx = self.quality_combo.findData(s.quality)
        if idx >= 0:
            self.quality_combo.setCurrentIndex(idx)
        top_opts.addWidget(self.quality_combo)

        top_opts.addWidget(QLabel(tr("label_format")))
        self.format_combo = QComboBox()
        for f in ("wav", "mp3", "flac"):
            self.format_combo.addItem(f.upper(), f)
        idx = self.format_combo.findData(s.export_format)
        if idx >= 0:
            self.format_combo.setCurrentIndex(idx)
        top_opts.addWidget(self.format_combo)
        opt_layout.addLayout(top_opts)

        self.vram_warn_label = QLabel(tr("vram_warning"))
        self.vram_warn_label.setStyleSheet("color: #f59e0b; font-size: 11px;")
        self.vram_warn_label.setVisible(False)
        opt_layout.addWidget(self.vram_warn_label)
        self.model_combo.currentIndexChanged.connect(self._update_vram_warning)
        self._update_vram_warning()

        opt_layout.addWidget(QLabel(tr("batch_remove_stems")))
        stems_row = QHBoxLayout()
        self.stem_checks: dict[str, QCheckBox] = {}
        for sname in ("vocals", "drums", "bass", "guitar", "piano", "other"):
            cb = QCheckBox(stem_display_name(sname))
            cb.setChecked(sname == "vocals")
            self.stem_checks[sname] = cb
            stems_row.addWidget(cb)
        stems_row.addStretch(1)
        opt_layout.addLayout(stems_row)

        export_row = QHBoxLayout()
        self.export_mix_cb = QCheckBox(tr("batch_export_mix"))
        self.export_mix_cb.setChecked(True)
        self.export_stems_cb = QCheckBox(tr("batch_export_stems"))
        self.export_stems_cb.setChecked(False)
        export_row.addWidget(self.export_mix_cb)
        export_row.addWidget(self.export_stems_cb)
        export_row.addSpacing(12)
        export_row.addWidget(QLabel(tr("label_pitch")))
        self.pitch_spin = QSpinBox()
        self.pitch_spin.setRange(-12, 12)
        self.pitch_spin.setValue(0)
        export_row.addWidget(self.pitch_spin)
        export_row.addWidget(QLabel(tr("label_tempo")))
        self.tempo_spin = QSpinBox()
        self.tempo_spin.setRange(50, 150)
        self.tempo_spin.setValue(100)
        self.tempo_spin.setSuffix("%")
        export_row.addWidget(self.tempo_spin)
        export_row.addStretch(1)
        opt_layout.addLayout(export_row)

        root.addWidget(opt_group)

        # Progress + actions
        action_row = QHBoxLayout()
        self.start_btn = QPushButton(tr("btn_batch_start"))
        self.cancel_btn = QPushButton(tr("btn_cancel"))
        self.cancel_btn.setEnabled(False)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.status_label = QLabel(tr("status_ready"))
        action_row.addWidget(self.start_btn)
        action_row.addWidget(self.cancel_btn)
        action_row.addWidget(self.progress_bar, 1)
        action_row.addWidget(self.status_label)
        root.addLayout(action_row)

        # Signals
        self.add_files_btn.clicked.connect(self._add_files)
        self.add_url_btn.clicked.connect(self._add_url)
        self.remove_btn.clicked.connect(self._remove_selected)
        self.clear_btn.clicked.connect(self._clear_all)
        self.start_btn.clicked.connect(self._start_batch)
        self.cancel_btn.clicked.connect(self._cancel_batch)

    def _add_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, tr("btn_batch_add_files"), "", tr("file_filter_audio")
        )
        for fp in files:
            item = BatchItem(source=fp, is_url=False, label=Path(fp).name)
            self._items.append(item)
            self.list_widget.addItem(
                QListWidgetItem(f"{item.label} — {tr('batch_status_waiting')}")
            )

    def _add_url(self) -> None:
        url, ok = QInputDialog.getText(
            self, tr("batch_url_prompt_title"), tr("batch_url_prompt_label")
        )
        if ok and url.strip():
            clean = url.strip()
            item = BatchItem(source=clean, is_url=True, label=clean)
            self._items.append(item)
            self.list_widget.addItem(
                QListWidgetItem(f"{item.label} — {tr('batch_status_waiting')}")
            )

    def _remove_selected(self) -> None:
        rows = sorted({idx.row() for idx in self.list_widget.selectedIndexes()}, reverse=True)
        for r in rows:
            self.list_widget.takeItem(r)
            del self._items[r]

    def _clear_all(self) -> None:
        self.list_widget.clear()
        self._items.clear()

    def _set_running(self, running: bool) -> None:
        self.start_btn.setEnabled(not running)
        self.add_files_btn.setEnabled(not running)
        self.add_url_btn.setEnabled(not running)
        self.remove_btn.setEnabled(not running)
        self.clear_btn.setEnabled(not running)
        self.cancel_btn.setEnabled(running)

    def _start_batch(self) -> None:
        if not self._items:
            QMessageBox.warning(self, tr("warning_title"), tr("err_batch_empty"))
            return
        if not self.export_mix_cb.isChecked() and not self.export_stems_cb.isChecked():
            QMessageBox.warning(self, tr("warning_title"), tr("err_batch_no_output"))
            return

        settings: Settings = self._get_settings()
        muted = {k for k, cb in self.stem_checks.items() if cb.isChecked()}

        for i, item in enumerate(self._items):
            self.list_widget.item(i).setText(f"{item.label} — {tr('batch_status_waiting')}")

        self.progress_bar.setValue(0)
        self._set_running(True)

        worker = BatchWorker(
            separator=self.separator,
            items=list(self._items),
            model_name=self.model_combo.currentData(),
            device=settings.device,
            output_dir=settings.output_dir,
            muted_stems=muted,
            export_mix=self.export_mix_cb.isChecked(),
            export_stems=self.export_stems_cb.isChecked(),
            fmt=self.format_combo.currentData(),
            bitrate=settings.mp3_bitrate,
            quality=self.quality_combo.currentData(),
            tempo=self.tempo_spin.value() / 100.0,
            semitones=float(self.pitch_spin.value()),
        )
        worker.progress.connect(self._on_progress)
        worker.item_status.connect(self._on_item_status)
        worker.finished.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        worker.cancelled.connect(self._on_cancelled)
        self._thread, self._worker = start_worker_in_thread(worker, self)

    def _cancel_batch(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self.cancel_btn.setEnabled(False)

    def _update_vram_warning(self) -> None:
        model_name = self.model_combo.currentData()
        self.vram_warn_label.setVisible(bool(model_name and should_warn_vram(model_name)))

    def _on_progress(self, frac: float, msg: str) -> None:
        if frac < 0:
            self.progress_bar.setRange(0, 0)
        else:
            if self.progress_bar.maximum() == 0:
                self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(int(round(frac * 100)))
        self.status_label.setText(msg)

    def _on_item_status(self, idx: int, status: str) -> None:
        if 0 <= idx < self.list_widget.count():
            self.list_widget.item(idx).setText(f"{self._items[idx].label} — {status}")

    def _on_finished(self, result: dict) -> None:
        self._set_running(False)
        self._worker = None
        self.progress_bar.setValue(100)
        msg = tr("batch_finished", ok=result["ok"], total=result["total"])
        self.status_label.setText(msg)
        QMessageBox.information(self, tr("info_title"), msg)

    def _on_failed(self, err: str) -> None:
        self._set_running(False)
        self._worker = None
        self.status_label.setText(tr("error_title"))
        QMessageBox.critical(self, tr("error_title"), err)

    def _on_cancelled(self) -> None:
        self._set_running(False)
        self._worker = None
        self.status_label.setText(tr("status_cancelled"))

    def export_state(self) -> dict:
        return {
            "items": list(self._items),
            "model": self.model_combo.currentData(),
            "quality": self.quality_combo.currentData(),
            "format": self.format_combo.currentData(),
            "muted": [k for k, cb in self.stem_checks.items() if cb.isChecked()],
            "export_mix": self.export_mix_cb.isChecked(),
            "export_stems": self.export_stems_cb.isChecked(),
            "pitch": self.pitch_spin.value(),
            "tempo": self.tempo_spin.value(),
        }

    def restore_state(self, state: dict) -> None:
        self._clear_all()
        for item in state.get("items", []):
            self._items.append(item)
            self.list_widget.addItem(
                QListWidgetItem(f"{item.label} — {tr('batch_status_waiting')}")
            )
        for combo, key in (
            (self.model_combo, "model"),
            (self.quality_combo, "quality"),
            (self.format_combo, "format"),
        ):
            idx = combo.findData(state.get(key))
            if idx >= 0:
                combo.setCurrentIndex(idx)
        muted = set(state.get("muted", ["vocals"]))
        for k, cb in self.stem_checks.items():
            cb.setChecked(k in muted)
        self.export_mix_cb.setChecked(bool(state.get("export_mix", True)))
        self.export_stems_cb.setChecked(bool(state.get("export_stems", False)))
        self.pitch_spin.setValue(int(state.get("pitch", 0)))
        self.tempo_spin.setValue(int(state.get("tempo", 100)))

    def shutdown(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
        if self._thread is not None:
            try:
                if self._thread.isRunning():
                    self._thread.quit()
                    self._thread.wait(3000)
            except RuntimeError:
                pass
