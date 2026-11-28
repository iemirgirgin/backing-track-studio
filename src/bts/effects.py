"""Pitch shifting and time-stretching using pedalboard."""

from __future__ import annotations

import numpy as np
import pedalboard


def process(
    audio: np.ndarray,
    sr: int,
    tempo: float = 1.0,
    semitones: float = 0.0,
) -> np.ndarray:
    """Apply tempo scaling and pitch shifting to stereo (samples, 2) float32 audio.

    A tempo factor > 1.0 makes playback faster (shorter output).
    Returns the input array unchanged when tempo == 1.0 and semitones == 0.0.
    """
    if abs(tempo - 1.0) < 1e-6 and abs(semitones) < 1e-6:
        return audio

    if tempo <= 0.0:
        raise ValueError("tempo must be positive")

    arr = np.asarray(audio, dtype=np.float32)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=-1)

    if arr.shape[0] == 0:
        return arr

    # pedalboard.time_stretch expects (channels, samples)
    transposed = np.ascontiguousarray(arr.T, dtype=np.float32)
    out = pedalboard.time_stretch(
        transposed,
        float(sr),
        stretch_factor=float(tempo),
        pitch_shift_in_semitones=float(semitones),
    )
    return np.ascontiguousarray(out.T, dtype=np.float32)
