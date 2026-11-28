import numpy as np

from bts.effects import process


def test_neutral_parameters_return_identity():
    rng = np.random.default_rng(0)
    audio = rng.uniform(-0.5, 0.5, size=(4410, 2)).astype(np.float32)
    out = process(audio, sr=44100, tempo=1.0, semitones=0.0)
    assert out is audio


def test_tempo_double_halves_length():
    sr = 44100
    t = np.linspace(0, 1.0, sr, endpoint=False, dtype=np.float32)
    tone = 0.4 * np.sin(2.0 * np.pi * 440.0 * t).astype(np.float32)
    stereo = np.stack([tone, tone], axis=-1)

    out = process(stereo, sr=sr, tempo=2.0, semitones=0.0)
    assert out.dtype == np.float32
    assert out.ndim == 2
    assert out.shape[1] == 2
    expected = sr / 2.0
    assert abs(out.shape[0] - expected) <= expected * 0.05


def test_pitch_shift_preserves_shape():
    sr = 44100
    t = np.linspace(0, 0.5, sr // 2, endpoint=False, dtype=np.float32)
    tone = 0.4 * np.sin(2.0 * np.pi * 440.0 * t).astype(np.float32)
    stereo = np.stack([tone, tone], axis=-1)

    out = process(stereo, sr=sr, tempo=1.0, semitones=3.0)
    assert out.dtype == np.float32
    assert out.shape[1] == 2
    assert abs(out.shape[0] - stereo.shape[0]) <= stereo.shape[0] * 0.05
