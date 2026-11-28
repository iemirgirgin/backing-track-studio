"""Audio downloader using yt-dlp and bundled ffmpeg."""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Callable

import yt_dlp

from bts.audio_io import get_ffmpeg_exe


class Cancelled(Exception):
    """Raised when an operation is cancelled via cancel_event."""


def sanitize_name(name: str, fallback: str = "track") -> str:
    """Sanitize a song/project title for safe Windows folder and file names."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip(" .")
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        return fallback
    return cleaned[:120].rstrip(" .")


def download_audio(
    url: str,
    dest_dir: str | Path,
    progress_cb: Callable[[float, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> Path:
    """Download best audio from URL as WAV using yt-dlp and bundled ffmpeg."""
    target_dir = Path(dest_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = get_ffmpeg_exe()

    downloaded_files: list[Path] = []

    def _progress_hook(d: dict) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise Cancelled("Download cancelled")
        status = d.get("status")
        if status == "downloading" and progress_cb is not None:
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            frac = float(done / total) if total > 0 else 0.0
            progress_cb(min(0.95, max(0.0, frac)), "downloading")
        elif status == "finished":
            fn = d.get("filename")
            if fn:
                downloaded_files.append(Path(fn))
            if progress_cb is not None:
                progress_cb(0.95, "converting")

    def _pp_hook(d: dict) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise Cancelled("Download cancelled")
        if d.get("status") == "finished":
            info = d.get("info_dict") or {}
            fp = info.get("filepath")
            if fp:
                downloaded_files.append(Path(fp))

    ydl_opts = {
        "format": "bestaudio/best",
        "noplaylist": True,
        "ffmpeg_location": ffmpeg_exe,
        "outtmpl": str(target_dir / "%(title).100s.%(ext)s"),
        "windowsfilenames": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [_progress_hook],
        "postprocessor_hooks": [_pp_hook],
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "wav",
            }
        ],
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        title = sanitize_name(info.get("title") or "downloaded_audio")

    # Prefer the post-processed wav file
    for p in reversed(downloaded_files):
        wav_candidate = p.with_suffix(".wav")
        if wav_candidate.is_file():
            return wav_candidate
        if p.is_file():
            return p

    # Fallback: newest wav in target_dir matching or any wav
    wavs = sorted(target_dir.glob("*.wav"), key=lambda x: x.stat().st_mtime, reverse=True)
    if wavs:
        return wavs[0]

    raise FileNotFoundError(f"Downloaded audio file not found for {title}")
