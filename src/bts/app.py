"""Application entry point with Fusion dark palette and QSS styling."""

from __future__ import annotations

import multiprocessing
import os
import sys
from pathlib import Path

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from bts.audio_io import ensure_ffmpeg_on_path
from bts.i18n import set_language
from bts.roformer import get_models_dir
from bts.settings import load_settings
from bts.ui.main_window import MainWindow

DARK_QSS = """
QMainWindow, QDialog {
    background-color: #1e1f22;
    color: #e8eaed;
}
QGroupBox {
    border: 1px solid #35373c;
    border-radius: 6px;
    margin-top: 10px;
    padding-top: 10px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: #cbd5e1;
}
QPushButton {
    background-color: #2b2d31;
    border: 1px solid #3f4248;
    border-radius: 4px;
    padding: 5px 12px;
    color: #e8eaed;
}
QPushButton:hover {
    background-color: #36393f;
}
QPushButton:disabled {
    color: #6b7280;
    background-color: #232528;
}
QPushButton#primaryBtn {
    background-color: #2563eb;
    border-color: #1d4ed8;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background-color: #3b82f6;
}
QPushButton#muteBtn:checked {
    background-color: #dc2626;
    border-color: #b91c1c;
    color: #ffffff;
    font-weight: 700;
}
QPushButton#soloBtn:checked {
    background-color: #d97706;
    border-color: #b45309;
    color: #ffffff;
    font-weight: 700;
}
QLineEdit, QComboBox, QSpinBox, QListWidget {
    background-color: #16171a;
    border: 1px solid #35373c;
    border-radius: 4px;
    padding: 4px 8px;
    color: #e8eaed;
}
QProgressBar {
    border: 1px solid #35373c;
    border-radius: 4px;
    background-color: #16171a;
    text-align: center;
    height: 18px;
}
QProgressBar::chunk {
    background-color: #2563eb;
    border-radius: 3px;
}
"""


def _apply_dark_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#1e1f22"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#e8eaed"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#16171a"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#25272b"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#e8eaed"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#2b2d31"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#e8eaed"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#2563eb"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    app.setPalette(palette)
    app.setStyleSheet(DARK_QSS)


def _setup_frozen_logging() -> None:
    if sys.stdout is not None and sys.stderr is not None:
        return
    local_app = os.environ.get("LOCALAPPDATA")
    base = Path(local_app) if local_app else (Path.home() / "AppData" / "Local")
    log_dir = base / "BackingTrackStudio" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = (log_dir / "app.log").open("a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = log_file
    if sys.stderr is None:
        sys.stderr = log_file


def main() -> int:
    multiprocessing.freeze_support()
    _setup_frozen_logging()
    ensure_ffmpeg_on_path()
    get_models_dir()

    settings = load_settings()
    set_language(settings.language)

    app = QApplication(sys.argv)
    _apply_dark_theme(app)

    window = MainWindow(settings=settings)
    window.show()
    return app.exec()
