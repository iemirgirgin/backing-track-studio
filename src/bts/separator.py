"""Demucs stem separation and project save/load."""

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
}


class Separator:
    """Separates stereo audio into stems using cached Demucs models."""

    def __init__(self) -> None:
        self._models: dict[str, object] = {}
        self._lock = threading.Lock()

    def get_model(self, name: str):
        if name not in MODELS:
            raise ValueError(f"Unknown model: {name}")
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

    def separate(
        self,
        audio: np.ndarray,
        model_name: str = "htdemucs_6s",
        device: str = "auto",
        progress_cb: Callable[[float, str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, np.ndarray]:
        """Separate (samples, 2) float32 audio into {stem_name: (samples, 2)}."""
        if cancel_event is not None and cancel_event.is_set():
            raise Cancelled("Separation cancelled")

        if progress_cb is not None:
            progress_cb(0.0, "loading_model")

        model = self.get_model(model_name)
        dev = self.resolve_device(device)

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

        shifts = 1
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
                        overlap=0.25,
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
) -> Path:
    """Write <stem>.wav files and project.json into project_dir."""
    pdir = Path(project_dir)
    pdir.mkdir(parents=True, exist_ok=True)
    stem_names: list[str] = []
    for stem_name, audio in stems.items():
        write_audio(pdir / f"{stem_name}.wav", audio, sr=sr, fmt="wav")
        stem_names.append(stem_name)

    meta = {
        "name": name,
        "model": model,
        "sr": sr,
        "stems": stem_names,
        "source": source,
    }
    meta_path = pdir / "project.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta_path


def load_project(project_dir: str | Path) -> tuple[dict, dict[str, np.ndarray]]:
    """Load project.json and stem WAVs back into memory."""
    pdir = Path(project_dir)
    meta_path = pdir / "project.json"
    if not meta_path.is_file():
        raise FileNotFoundError(f"project.json not found in {pdir}")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    stems: dict[str, np.ndarray] = {}
    for stem_name in meta.get("stems", []):
        wav_path = pdir / f"{stem_name}.wav"
        if wav_path.is_file():
            data, _ = sf.read(str(wav_path), dtype="float32", always_2d=True)
            stems[stem_name] = np.ascontiguousarray(data, dtype=np.float32)
    return meta, stems
