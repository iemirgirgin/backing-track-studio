import numpy as np

from bts.analysis import analyze


def test_analyze_120_bpm_click_track():
    sr = 22050
    dur = 10.0
    n = int(sr * dur)
    drums = np.zeros(n, dtype=np.float32)
    click_len = int(0.02 * sr)
    t_click = np.arange(click_len, dtype=np.float32) / sr
    click = (0.8 * np.exp(-t_click / 0.005) * np.sin(2.0 * np.pi * 1000.0 * t_click)).astype(
        np.float32
    )
    # 120 BPM = 0.5 s interval
    for beat_t in np.arange(0.0, dur - 0.1, 0.5):
        idx = int(round(beat_t * sr))
        drums[idx : idx + click_len] += click

    stems = {"drums": np.stack([drums, drums], axis=-1)}
    res = analyze(stems, sr=sr)
    bpm = res["bpm"]
    # Accept 120 (±3), or octave equivalents 60 / 240 (±3)
    assert any(abs(bpm - target) <= 3.0 for target in (120.0, 60.0, 240.0)), f"Unexpected BPM: {bpm}"
    assert len(res["beats_sec"]) >= 4


def test_analyze_c_major_triad_key_and_chord():
    sr = 22050
    dur = 4.0
    n = int(sr * dur)
    t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float32)
    # C4 (261.63 Hz), E4 (329.63 Hz), G4 (392.00 Hz)
    triad = (
        0.3 * np.sin(2.0 * np.pi * 261.63 * t)
        + 0.3 * np.sin(2.0 * np.pi * 329.63 * t)
        + 0.3 * np.sin(2.0 * np.pi * 392.00 * t)
    ).astype(np.float32)
    stems = {"other": np.stack([triad, triad], axis=-1)}
    res = analyze(stems, sr=sr)
    assert res["key"] == "C major"
    assert any(c["label"] == "C" for c in res["chords"])
