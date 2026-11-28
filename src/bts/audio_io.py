"""Audio decoding and encoding via imageio-ffmpeg and soundfile."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import soundfile as sf

DEFAULT_SR = 44100


def _subprocess_flags() -> int:
    if sys.platform == "win32":
        return subprocess.CREATE_NO_WINDOW
    return 0


def get_ffmpeg_exe() -> str:
    """Return path to bundled ffmpeg executable from imageio-ffmpeg."""
    return imageio_ffmpeg.get_ffmpeg_exe()


def decode(path: str | Path, sr: int = DEFAULT_SR) -> np.ndarray:
    """Decode any ffmpeg-supported audio/video file to float32 stereo (samples, 2)."""
    src = Path(path)
    if not src.is_file():
        raise FileNotFoundError(f"Audio file not found: {src}")

    ffmpeg = get_ffmpeg_exe()
    cmd = [
        ffmpeg,
        "-nostdin",
        "-v",
        "error",
        "-i",
        str(src),
        "-f",
        "f32le",
        "-ac",
        "2",
        "-ar",
        str(sr),
        "-",
    ]
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=_subprocess_flags(),
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"ffmpeg decode failed ({proc.returncode}): {err}")

    if not proc.stdout:
        raise RuntimeError(f"Decoded audio is empty for: {src}")

    audio = np.frombuffer(proc.stdout, dtype=np.float32)
    usable = (audio.size // 2) * 2
    audio = audio[:usable].reshape(-1, 2).copy()
    return audio


def _ensure_stereo_f32(audio: np.ndarray) -> np.ndarray:
    arr = np.asarray(audio, dtype=np.float32)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=-1)
    elif arr.ndim == 2 and arr.shape[1] == 1:
        arr = np.repeat(arr, 2, axis=1)
    elif arr.ndim == 2 and arr.shape[1] > 2:
        arr = arr[:, :2]
    return np.clip(arr, -1.0, 1.0)


def write(
    path: str | Path,
    audio: np.ndarray,
    sr: int = DEFAULT_SR,
    fmt: str = "wav",
    bitrate: str = "320k",
) -> Path:
    """Write stereo float32 audio to wav, flac, or mp3."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fmt_norm = fmt.lower().lstrip(".")
    clipped = _ensure_stereo_f32(audio)

    if fmt_norm == "wav":
        sf.write(str(out), clipped, sr, subtype="PCM_24", format="WAV")
        return out
    if fmt_norm == "flac":
        sf.write(str(out), clipped, sr, format="FLAC")
        return out
    if fmt_norm == "mp3":
        ffmpeg = get_ffmpeg_exe()
        tmp_fd, tmp_name = tempfile.mkstemp(suffix=".wav", dir=str(out.parent))
        os.close(tmp_fd)
        tmp_path = Path(tmp_name)
        try:
            sf.write(str(tmp_path), clipped, sr, subtype="PCM_24", format="WAV")
            cmd = [
                ffmpeg,
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                str(tmp_path),
                "-codec:a",
                "libmp3lame",
                "-b:a",
                bitrate,
                str(out),
            ]
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=_subprocess_flags(),
                check=False,
            )
            if proc.returncode != 0:
                err = proc.stderr.decode("utf-8", errors="replace").strip()
                raise RuntimeError(f"ffmpeg mp3 encode failed ({proc.returncode}): {err}")
        finally:
            if tmp_path.exists():
                tmp_path.unlink()
        return out

    raise ValueError(f"Unsupported export format: {fmt}")
