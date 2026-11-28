import numpy as np
import pytest

from bts.audio_io import DEFAULT_SR, decode, write


@pytest.mark.parametrize("fmt", ["wav", "flac", "mp3"])
def test_write_and_decode_roundtrip(tmp_path, fmt):
    sr = DEFAULT_SR
    duration_sec = 1.0
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False, dtype=np.float32)
    sine = 0.5 * np.sin(2.0 * np.pi * 440.0 * t).astype(np.float32)
    stereo = np.stack([sine, -sine], axis=-1)

    out_path = tmp_path / f"test.{fmt}"
    write(out_path, stereo, sr=sr, fmt=fmt, bitrate="192k")
    assert out_path.is_file()

    decoded = decode(out_path, sr=sr)
    assert decoded.dtype == np.float32
    assert decoded.ndim == 2
    assert decoded.shape[1] == 2
    expected_len = stereo.shape[0]
    assert abs(decoded.shape[0] - expected_len) <= int(expected_len * 0.05)
