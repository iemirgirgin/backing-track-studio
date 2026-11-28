"""Demucs / RoFormer stem separation and project save/load."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

import demucs.apply
import demucs.pretrained
import numpy as np
import soundfile as sf
import torch
from demucs.apply import BagOfModels

from bts.audio_io import DEFAULT_SR, write as write_audio
from bts.downloader import Cancelled, sanitize_name
from bts.roformer import separate_vocals

MODELS: dict[str, dict[str, object]] = {
    "htdemucs_6s": {
        "stems": ["vocals", "drums", "bass", "guitar", "piano", "other"],
        "description": "6 stems (vocals, drums, bass, guitar, piano, other)",
    },
    "htdemucs": {
        "stems": ["vocals", "drums", "bass", "other"],
        "description": "4 stems (faster)",
    },
    "htdemucs_ft": {
        "stems": ["vocals", "drums", "bass", "other"],
        "description": "4 stems (best quality, ~4x slower)",
    },
    "roformer_2stem": {
        "stems": ["vocals", "instrumental"],
        "description": "2 stems via BS-RoFormer (cleanest vocals / karaoke)",
    },
    "hybrid_6s": {
        "stems": ["vocals", "drums", "bass", "guitar", "piano", "other"],
        "description": "RoFormer vocals + htdemucs_6s instruments (best overall)",
    },
}

QUALITY_DEMUCS_PARAMS: dict[str, tuple[int, float]] = {
    "fast": (0, 0.1),
    "balanced": (1, 0.25),
    "best": (2, 0.5),
}

MODEL_VRAM_GB: dict[str, float] = {
    "htdemucs": 1.5,
    "htdemucs_6s": 1.5,
    "htdemucs_ft": 1.5,
    "roformer_2stem": 3.0,
    "hybrid_6s": 3.0,
}


def estimate_vram_gb(model_name: str) -> float:
    return MODEL_VRAM_GB.get(model_name, 1.5)


def should_warn_vram(model_name: str) -> bool:
    if not torch.cuda.is_available():
        return False
    try:
        total_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    except Exception:
        return False
    return estimate_vram_gb(model_name) > total_gb * 0.85


class Separator:
    """Separates stereo audio into stems using Demucs and/or RoFormer."""

    def __init__(self) -> None:
        self._models: dict[str, object] = {}
        self._lock = threading.Lock()

    def get_model(self, name: str):
        if name not in ("htdemucs_6s", "htdemucs", "htdemucs_ft"):
            raise ValueError(f"Unknown Demucs model: {name}")
        with self._lock:
            if name not in self._models:
                self._models[name] = demucs.pretrained.get_model(name)
            return self._models[name]

    @staticmethod
    def resolve_device(device: str = "auto") -> str:
        if device == "auto":
            return "cuda" if torch.cuda.is_available() else "cpu"
        if device == "cuda" and not torch.cuda.is_available():
            return "cpu"
        return device

    def _separate_demucs(
        self,
        audio: np.ndarray,
        model_name: str,
        device: str,
        quality: str,
        progress_cb: Callable[[float, str], None] | None,
        cancel_event: threading.Event | None,
    ) -> dict[str, np.ndarray]:
        if cancel_event is not None and cancel_event.is_set():
            raise Cancelled("Separation cancelled")

        if progress_cb is not None:
            progress_cb(0.0, "loading_model")

        model = self.get_model(model_name)
        dev = self.resolve_device(device)
        shifts, overlap = QUALITY_DEMUCS_PARAMS.get(quality, (1, 0.25))

        arr = np.asarray(audio, dtype=np.float32)
        if arr.ndim == 1:
            arr = np.stack([arr, arr], axis=-1)

        wav = torch.from_numpy(np.ascontiguousarray(arr.T, dtype=np.float32))
        ref = wav.mean(0)
        ref_mean = ref.mean()
        ref_std = ref.std()
        if float(ref_std) > 1e-8:
            wav_norm = (wav - ref_mean) / ref_std
        else:
            wav_norm = wav - ref_mean

        n_submodels = len(model.models) if isinstance(model, BagOfModels) else 1
        n_runs = max(1, n_submodels * max(1, shifts))

        def _run_on_device(target_dev: str) -> torch.Tensor:
            run_counter = {"idx": 0}
            orig_tqdm = demucs.apply.tqdm

            def _tqdm_factory(iterable, *args, **kwargs):
                if cancel_event is not None and cancel_event.is_set():
                    raise Cancelled("Separation cancelled")
                items = list(iterable)
                total = max(1, len(items))
                my_run = run_counter["idx"]
                run_counter["idx"] += 1

                def _gen():
                    for i, item in enumerate(items):
                        if cancel_event is not None and cancel_event.is_set():
                            raise Cancelled("Separation cancelled")
                        yield item
                        if progress_cb is not None:
                            frac = min(1.0, (my_run + (i + 1) / total) / n_runs)
                            progress_cb(frac, "separating")

                return _gen()

            demucs.apply.tqdm = SimpleNamespace(tqdm=_tqdm_factory)
            try:
                if progress_cb is not None:
                    progress_cb(0.0, "separating")
                with torch.no_grad():
                    estimates = demucs.apply.apply_model(
                        model,
                        wav_norm[None],
                        device=target_dev,
                        shifts=shifts,
                        split=True,
                        overlap=overlap,
                        progress=True,
                    )[0]
                return estimates.cpu()
            finally:
                demucs.apply.tqdm = orig_tqdm

        try:
            try:
                sources = _run_on_device(dev)
            except torch.cuda.OutOfMemoryError:
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                if dev == "cpu":
                    raise
                if progress_cb is not None:
                    progress_cb(0.0, "oom_cpu_fallback")
                sources = _run_on_device("cpu")
        finally:
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

        if float(ref_std) > 1e-8:
            sources = sources * ref_std + ref_mean
        else:
            sources = sources + ref_mean

        sources_np = sources.numpy()
        result: dict[str, np.ndarray] = {}
        for idx, stem_name in enumerate(model.sources):
            stem_audio = np.ascontiguousarray(sources_np[idx].T, dtype=np.float32)
            result[stem_name] = stem_audio
        return result

    def separate(
        self,
        audio: np.ndarray,
        model_name: str = "htdemucs_6s",
        device: str = "auto",
        quality: str = "balanced",
        progress_cb: Callable[[float, str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, np.ndarray]:
        """Separate (samples, 2) float32 audio into {stem_name: (samples, 2)}."""
        if model_name not in MODELS:
            raise ValueError(f"Unknown model: {model_name}")

        if model_name == "roformer_2stem":
            return separate_vocals(
                audio,
                quality=quality,
                device=device,
                progress_cb=progress_cb,
                cancel_event=cancel_event,
            )

        if model_name == "hybrid_6s":
            def _roformer_cb(frac: float, stage: str) -> None:
                if progress_cb is not None:
                    scaled = frac * 0.5 if frac >= 0 else frac
                    progress_cb(scaled, stage)

            ro_stems = separate_vocals(
                audio,
                quality=quality,
                device=device,
                progress_cb=_roformer_cb,
                cancel_event=cancel_event,
            )

            def _demucs_cb(frac: float, stage: str) -> None:
                if progress_cb is not None:
                    scaled = 0.5 + frac * 0.5 if frac >= 0 else frac
                    progress_cb(scaled, stage)

            demucs_stems = self._separate_demucs(
                ro_stems["instrumental"],
                model_name="htdemucs_6s",
                device=device,
                quality=quality,
                progress_cb=_demucs_cb,
                cancel_event=cancel_event,
            )
            return {
                "vocals": ro_stems["vocals"],
                "drums": demucs_stems["drums"],
                "bass": demucs_stems["bass"],
                "guitar": demucs_stems["guitar"],
                "piano": demucs_stems["piano"],
                "other": demucs_stems["other"],
            }

        return self._separate_demucs(
            audio,
            model_name=model_name,
            device=device,
            quality=quality,
            progress_cb=progress_cb,
            cancel_event=cancel_event,
        )


def make_project_dir(output_dir: str | Path, song_name: str) -> Path:
    """Create and return output_dir/<safe song name>/."""
    safe = sanitize_name(song_name, fallback="untitled")
    project_dir = Path(output_dir) / safe
    project_dir.mkdir(parents=True, exist_ok=True)
    return project_dir


def save_project(
    stems: dict[str, np.ndarray],
    project_dir: str | Path,
    name: str,
    model: str,
    sr: int = DEFAULT_SR,
    source: str = "",
    quality: str = "balanced",
    source_hash: str = "",
) -> Path:
    """Write v2 project (`stems/<name>.npy` + `project.json` with format=2)."""
    pdir = Path(project_dir)
    stems_dir = pdir / "stems"
    stems_dir.mkdir(parents=True, exist_ok=True)
    stem_names: list[str] = []
    for stem_name, audio in stems.items():
        arr = np.ascontiguousarray(audio, dtype=np.float32)
        np.save(str(stems_dir / f"{stem_name}.npy"), arr)
        stem_names.append(stem_name)

    meta = {
        "format": 2,
        "name": name,
        "model": model,
        "quality": quality,
        "sr": sr,
        "stems": stem_names,
        "source": source,
        "source_hash": source_hash,
    }
    meta_path = pdir / "project.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta_path


def load_project(project_dir: str | Path) -> tuple[dict, dict[str, np.ndarray]]:
    """Load v2 memmap stems (or migrate v1 WAV stems to v2 npy memmaps)."""
    pdir = Path(project_dir)
    meta_path = pdir / "project.json"
    if not meta_path.is_file():
        raise FileNotFoundError(f"project.json not found in {pdir}")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    fmt = meta.get("format")
    stems: dict[str, np.ndarray] = {}
    stems_dir = pdir / "stems"

    if fmt == 2:
        for stem_name in meta.get("stems", []):
            npy_path = stems_dir / f"{stem_name}.npy"
            if npy_path.is_file():
                stems[stem_name] = np.load(str(npy_path), mmap_mode="r")
        return meta, stems

    # Migrate v1 (<stem>.wav) -> v2 (stems/<stem>.npy), keeping original WAVs
    stems_dir.mkdir(parents=True, exist_ok=True)
    for stem_name in meta.get("stems", []):
        wav_path = pdir / f"{stem_name}.wav"
        if wav_path.is_file():
            data, _ = sf.read(str(wav_path), dtype="float32", always_2d=True)
            npy_path = stems_dir / f"{stem_name}.npy"
            np.save(str(npy_path), np.ascontiguousarray(data, dtype=np.float32))
            stems[stem_name] = np.load(str(npy_path), mmap_mode="r")

    meta["format"] = 2
    meta.setdefault("quality", "balanced")
    meta.setdefault("source_hash", "")
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta, stems
