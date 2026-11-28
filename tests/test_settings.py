from bts.settings import Settings, get_settings_path, load_settings, save_settings


def test_settings_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    s = Settings(
        language="en",
        output_dir=str(tmp_path / "out"),
        device="cpu",
        model="htdemucs",
        export_format="mp3",
        mp3_bitrate="192k",
    )
    saved_path = save_settings(s)
    assert saved_path == get_settings_path()
    loaded = load_settings()
    assert loaded == s


def test_corrupt_settings_falls_back_to_defaults(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    path = get_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not valid json!!!", encoding="utf-8")

    loaded = load_settings()
    assert loaded == Settings()
