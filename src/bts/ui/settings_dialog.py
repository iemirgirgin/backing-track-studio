"""Settings dialog for Backing Track Studio."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from bts.i18n import tr
from bts.settings import Settings


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("settings_title"))
        self.setMinimumWidth(460)
        self._settings = settings

        layout = QVBoxLayout(self)
        form = QFormLayout()

        # Language
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("Türkçe (TR)", "tr")
        self.lang_combo.addItem("English (EN)", "en")
        idx = self.lang_combo.findData(settings.language)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        form.addRow(tr("settings_language"), self.lang_combo)

        # Output folder
        out_row = QHBoxLayout()
        self.output_edit = QLineEdit(settings.output_dir)
        browse_btn = QPushButton(tr("btn_browse"))
        browse_btn.clicked.connect(self._browse_output)
        out_row.addWidget(self.output_edit, 1)
        out_row.addWidget(browse_btn)
        form.addRow(tr("settings_output_dir"), out_row)

        # Device
        self.device_combo = QComboBox()
        self.device_combo.addItem(tr("device_auto"), "auto")
        self.device_combo.addItem(tr("device_cuda"), "cuda")
        self.device_combo.addItem(tr("device_cpu"), "cpu")
        idx = self.device_combo.findData(settings.device)
        if idx >= 0:
            self.device_combo.setCurrentIndex(idx)
        form.addRow(tr("settings_device"), self.device_combo)

        # Default model
        self.model_combo = QComboBox()
        for m in ("htdemucs_6s", "htdemucs", "htdemucs_ft", "roformer_2stem", "hybrid_6s"):
            self.model_combo.addItem(tr(f"model_{m}"), m)
        idx = self.model_combo.findData(settings.model)
        if idx >= 0:
            self.model_combo.setCurrentIndex(idx)
        form.addRow(tr("settings_default_model"), self.model_combo)

        # Default quality
        self.quality_combo = QComboBox()
        for q in ("fast", "balanced", "best"):
            self.quality_combo.addItem(tr(f"quality_{q}"), q)
        idx = self.quality_combo.findData(settings.quality)
        if idx >= 0:
            self.quality_combo.setCurrentIndex(idx)
        form.addRow(tr("label_quality"), self.quality_combo)

        # Default format
        self.format_combo = QComboBox()
        for f in ("wav", "mp3", "flac"):
            self.format_combo.addItem(f.upper(), f)
        idx = self.format_combo.findData(settings.export_format)
        if idx >= 0:
            self.format_combo.setCurrentIndex(idx)
        form.addRow(tr("settings_default_format"), self.format_combo)

        # MP3 Bitrate
        self.bitrate_combo = QComboBox()
        for br in ("192k", "256k", "320k"):
            self.bitrate_combo.addItem(br, br)
        idx = self.bitrate_combo.findData(settings.mp3_bitrate)
        if idx >= 0:
            self.bitrate_combo.setCurrentIndex(idx)
        form.addRow(tr("settings_mp3_bitrate"), self.bitrate_combo)

        # Update check (check-only)
        self.update_repo_edit = QLineEdit(settings.update_repo)
        self.update_repo_edit.setPlaceholderText(tr("settings_update_repo_placeholder"))
        form.addRow(tr("settings_update_repo"), self.update_repo_edit)

        self.check_updates_cb = QCheckBox(tr("settings_check_updates_start"))
        self.check_updates_cb.setChecked(settings.check_updates_on_start)
        form.addRow("", self.check_updates_cb)

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(tr("btn_save"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("btn_cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse_output(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, tr("select_output_folder"), self.output_edit.text()
        )
        if folder:
            self.output_edit.setText(folder)

    def result_settings(self) -> Settings:
        return Settings(
            language=self.lang_combo.currentData(),
            output_dir=self.output_edit.text().strip() or self._settings.output_dir,
            device=self.device_combo.currentData(),
            model=self.model_combo.currentData(),
            quality=self.quality_combo.currentData(),
            export_format=self.format_combo.currentData(),
            mp3_bitrate=self.bitrate_combo.currentData(),
            recent_projects=list(self._settings.recent_projects),
            update_repo=self.update_repo_edit.text().strip(),
            check_updates_on_start=self.check_updates_cb.isChecked(),
        )
