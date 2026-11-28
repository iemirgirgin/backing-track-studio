import numpy as np

from bts import audio_io
from bts.cache import ResultCache, compute_file_hash, make_cache_key
from bts.separator import load_project, save_project


def test_v2_save_load_returns_memmaps(tmp_path):
    pdir = tmp_path / "proj_v2"
    stems = {
        "vocals": np.full((1000, 2), 0.25, dtype=np.float32),
        "drums": np.full((1000, 2), -0.1, dtype=np.float32),
    }
    meta_path = save_project(
        stems,
        pdir,
        name="song",
        model="htdemucs",
        sr=44100,
        source="song.wav",
        quality="best",
        source_hash="abc123",
    )
    assert meta_path.is_file()
    assert (pdir / "stems" / "vocals.npy").is_file()
    assert not (pdir / "vocals.wav").exists()

    meta, loaded = load_project(pdir)
    assert meta["format"] == 2
    assert meta["quality"] == "best"
    assert meta["source_hash"] == "abc123"
    assert set(loaded.keys()) == {"vocals", "drums"}
    for arr in loaded.values():
        assert isinstance(arr, np.memmap)
        assert arr.dtype == np.float32
        assert arr.shape == (1000, 2)


def test_v1_migrates_to_v2_and_keeps_wavs(tmp_path):
    import json

    pdir = tmp_path / "proj_v1"
    pdir.mkdir()
    audio = np.full((500, 2), 0.2, dtype=np.float32)
    audio_io.write(pdir / "vocals.wav", audio, sr=44100, fmt="wav")
    (pdir / "project.json").write_text(
        json.dumps({"name": "old", "model": "htdemucs", "sr": 44100, "stems": ["vocals"]}),
        encoding="utf-8",
    )

    meta, loaded = load_project(pdir)
    assert meta["format"] == 2
    assert (pdir / "stems" / "vocals.npy").is_file()
    assert (pdir / "vocals.wav").is_file()
    assert isinstance(loaded["vocals"], np.memmap)


def test_result_cache_put_get_and_stale_removal(tmp_path):
    sample = tmp_path / "song.bin"
    sample.write_bytes(b"hello-audio-bytes")
    h = compute_file_hash(sample)
    key = make_cache_key(h, "htdemucs_6s", "balanced")

    cache = ResultCache(tmp_path / "out")
    assert cache.get(key) is None

    proj = tmp_path / "out" / "song"
    proj.mkdir(parents=True)
    (proj / "project.json").write_text("{}", encoding="utf-8")

    cache.put(key, proj)
    assert cache.get(key) == proj

    # Remove project.json -> stale entry cleaned up
    (proj / "project.json").unlink()
    assert cache.get(key) is None
    assert key not in cache._load()
