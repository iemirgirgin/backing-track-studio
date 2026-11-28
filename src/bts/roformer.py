"""RoFormer vocal/instrumental separation via audio-separator."""

from __future__ import annotations

import os
import tempfile
import threading
from pathlib import Path
from typing import Callable

import numpy as np
import soundfile as sf
import torch

from bts.audio_io import DEFAULT_SR, ensure_ffmpeg_on_path, write as write_audio
from bts.downloader import Cancelled

PRIMARY_ROFORMER_MODEL = "model_bs_roformer_ep_317_sdr_12.9755.ckpt"
FALLBACK_ROFORMER_MODEL = "vocals_mel_band_roformer.ckpt"

ROFORMER_OVERLAP = {
    "fast": 2,
    "balanced": 4,
    "best": 8,
}


def get_models_dir() -> Path:
    local_app = os.environ.get("LOCALAPPDATA")
    base = Path(local_app) if local_app else (Path.home() / "AppData" / "Local")
    mdir = base / "BackingTrackStudio" / "models"
    mdir.mkdir(parents=True, exist_ok=True)
    return mdir


def _fit_length(arr: np.ndarray, target_len: int) -> np.ndarray:
    if arr.shape[0] == target_len:
        return arr
    if arr.shape[0] > target_len:
        return np.ascontiguousarray(arr[:target_len], dtype=np.float32)
    pad = np.zeros((target_len - arr.shape[0], arr.shape[1]), dtype=np.float32)
    return np.concatenate([arr, pad], axis=0)


def separate_vocals(
    audio: np.ndarray,
    quality: str = "balanced",
    device: str = "auto",
    progress_cb: Callable[[float, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, np.ndarray]:
    """Separate stereo float32 audio into {'vocals': arr, 'instrumental': arr}."""
    if cancel_event is not None and cancel_event.is_set():
        raise Cancelled("RoFormer separation cancelled")

    ensure_ffmpeg_on_path()
    from audio_separator.separator import Separator as AudioSeparator
    from audio_separator.separator.architectures import mdxc_separator

    arr = np.asarray(audio, dtype=np.float32)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=-1)
    target_len = arr.shape[0]

    overlap_val = ROFORMER_OVERLAP.get(quality, 4)
    if device == "auto":
        dev = "cuda" if torch.cuda.is_available() else "cpu"
    elif device == "cuda" and not torch.cuda.is_available():
        dev = "cpu"
    else:
        dev = device

    models_dir = get_models_dir()

    def _run(target_dev: str) -> dict[str, np.ndarray]:
        if cancel_event is not None and cancel_event.is_set():
            raise Cancelled("RoFormer separation cancelled")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            in_wav = tmp_path / "input.wav"
            write_audio(in_wav, arr, sr=DEFAULT_SR, fmt="wav")

            if progress_cb is not None:
                progress_cb(0.05, "loading_model")

            sep = AudioSeparator(
                output_dir=str(tmp_path),
                model_file_dir=str(models_dir),
                output_format="WAV",
                sample_rate=DEFAULT_SR,
                use_soundfile=True,
                mdxc_params={
                    "segment_size": 256,
                    "override_model_segment_size": False,
                    "batch_size": 1,
                    "overlap": overlap_val,
                    "pitch_shift": 0,
                },
            )
            if target_dev == "cpu":
                sep.torch_device = torch.device("cpu")
                sep.onnx_execution_provider = ["CPUExecutionProvider"]

            try:
                try:
                    sep.load_model(model_filename=PRIMARY_ROFORMER_MODEL)
                except Exception:
                    if cancel_event is not None and cancel_event.is_set():
                        raise Cancelled("RoFormer separation cancelled")
                    sep.load_model(model_filename=FALLBACK_ROFORMER_MODEL)

                orig_tqdm = mdxc_separator.tqdm

                def _tqdm_patch(iterable, *args, **kwargs):
                    if cancel_event is not None and cancel_event.is_set():
                        raise Cancelled("RoFormer separation cancelled")
                    items = list(iterable)
                    total = max(1, len(items))

                    def _gen():
                        for i, item in enumerate(items):
                            if cancel_event is not None and cancel_event.is_set():
                                raise Cancelled("RoFormer separation cancelled")
                            yield item
                            if progress_cb is not None:
                                progress_cb(0.1 + 0.85 * ((i + 1) / total), "separating")

                    return _gen()

                mdxc_separator.tqdm = _tqdm_patch
                try:
                    if progress_cb is not None:
                        progress_cb(0.1, "separating")
                    out_files = sep.separate(str(in_wav))
                finally:
                    mdxc_separator.tqdm = orig_tqdm

                stems: dict[str, np.ndarray] = {}
                for f in out_files:
                    fp = Path(f)
                    if not fp.is_absolute():
                        fp = tmp_path / fp
                    low = fp.name.lower()
                    data, _ = sf.read(str(fp), dtype="float32", always_2d=True)
                    fitted = _fit_length(np.ascontiguousarray(data, dtype=np.float32), target_len)
                    if "(vocals)" in low or "vocals" in low:
                        stems["vocals"] = fitted
                    elif "(instrumental)" in low or "instrumental" in low or "no_vocals" in low:
                        stems["instrumental"] = fitted

                if "vocals" not in stems or "instrumental" not in stems:
                    raise RuntimeError(f"Unexpected RoFormer output files: {out_files}")

                return {
                    "vocals": stems["vocals"],
                    "instrumental": stems["instrumental"],
                }
            finally:
                del sep
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()

    try:
        return _run(dev)
    except torch.cuda.OutOfMemoryError:
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        if dev == "cpu":
            raise
        if progress_cb is not None:
            progress_cb(0.0, "oom_cpu_fallback")
        return _run("cpu")
