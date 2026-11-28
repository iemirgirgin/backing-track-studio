import os

import numpy as np
from PySide6.QtWidgets import QApplication

from bts.settings import Settings
from bts.ui.main_window import MainWindow


def test_ui_smoke_load_6stem_and_preset(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])

    settings = Settings(output_dir=str(tmp_path))
    win = MainWindow(settings=settings)

    stems = {
        name: np.full((4410, 2), 0.1, dtype=np.float32)
        for name in ("vocals", "drums", "bass", "guitar", "piano", "other")
    }
    win.load_stems_into_studio(stems=stems, song_name="demo_song", project_dir=tmp_path)

    for key, btn in win.mixer_widget.preset_buttons.items():
        assert btn.isEnabled(), f"Preset button {key} should be enabled for 6-stem project"

    # Toggle karaoke preset -> vocals muted
    win.mixer_widget.apply_preset("karaoke")
    states = win.mixer.get_states()
    assert states["vocals"].mute is True
    assert states["guitar"].mute is False

    # Switch to 'all' -> nothing muted
    win.mixer_widget.apply_preset("all")
    states = win.mixer.get_states()
    assert all(not st.mute for st in states.values())

    win.close()
    app.processEvents()
