import numpy as np
from PySide6.QtWidgets import QApplication

from bts.i18n import set_language
from bts.settings import Settings
from bts.ui.main_window import MainWindow


def test_ui_smoke_load_6stem_and_preset(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    set_language("tr")

    try:
        settings = Settings(output_dir=str(tmp_path))
        win = MainWindow(settings=settings)

        # 2s fake 6-stem project
        n = 44100 * 2
        stems = {
            name: np.full((n, 2), 0.1, dtype=np.float32)
            for name in ("vocals", "drums", "bass", "guitar", "piano", "other")
        }
        win.load_stems_into_studio(stems=stems, song_name="demo_song", project_dir=tmp_path)

        # Waveform received peaks
        assert win.waveform.peaks.size > 0

        for key, btn in win.mixer_widget.preset_buttons.items():
            assert btn.isEnabled(), f"Preset button {key} should be enabled for 6-stem project"

        # Toggle karaoke preset -> vocals muted
        win.mixer_widget.apply_preset("karaoke")
        win.mixer.set_gain("drums", 0.75)
        win.mixer_widget.restore_states(win.mixer.get_states(), win.mixer.master)
        states = win.mixer.get_states()
        assert states["vocals"].mute is True
        assert abs(states["drums"].gain - 0.75) < 1e-6

        # Loop toggle
        win.mixer.set_loop(0.2, 1.0)
        win.loop_toggle_btn.setChecked(True)
        assert win.mixer.loop_enabled is True

        # Live language switch via _rebuild_ui()
        set_language("en")
        win.settings.language = "en"
        win._rebuild_ui()
        menu_titles = [a.text() for a in win.menuBar().actions()]
        assert "File" in menu_titles

        # Mixer gains & mute survive rebuild
        rebuilt_states = win.mixer.get_states()
        assert rebuilt_states["vocals"].mute is True
        assert abs(rebuilt_states["drums"].gain - 0.75) < 1e-6

        # Mixer state saved on close
        win.close()
        app.processEvents()
        assert (tmp_path / "mixer.json").is_file()
    finally:
        set_language("tr")
