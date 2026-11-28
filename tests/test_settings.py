from bts.settings import (
    Settings,
    get_settings_path,
    load_settings,
    record_recent_project,
    save_settings,
)


def test_settings_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    proj = tmp_path / "proj1"
    proj.mkdir()
    (proj / "project.json").write_text("{}", encoding="utf-8")

    s = Settings(
        language="en",
        output_dir=str(tmp_path / "out"),
        device="cpu",
        model="htdemucs",
        quality="best",
        export_format="mp3",
        mp3_bitrate="192k",
        recent_projects=[str(proj)],
    )
    saved_path = save_settings(s)
    assert saved_path == get_settings_path()
    loaded = load_settings()
    assert loaded == s


def test_recent_projects_drops_missing_and_caps_at_10(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    s = Settings()
    for i in range(12):
        p = tmp_path / f"p{i}"
        p.mkdir()
        (p / "project.json").write_text("{}", encoding="utf-8")
        record_recent_project(s, p)
    assert len(s.recent_projects) == 10
    assert s.recent_projects[0].endswith("p11")

    # Remove p11 on disk -> dropped on load
    (tmp_path / "p11" / "project.json").unlink()
    loaded = load_settings()
    assert len(loaded.recent_projects) == 9
    assert all("p11" not in p for p in loaded.recent_projects)


def test_corrupt_settings_falls_back_to_defaults(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    path = get_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not valid json!!!", encoding="utf-8")

    loaded = load_settings()
    assert loaded == Settings()
