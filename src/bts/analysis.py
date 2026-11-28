"""Musical analysis: BPM, beats, key, and chord progression."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import librosa
import numpy as np

from bts.i18n import tr

ANALYSIS_SR = 22050
ANALYSIS_VERSION = 1

NOTE_NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]

# Krumhansl-Schmuckler key profiles
_MAJOR_PROFILE = np.array(
    [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88],
    dtype=np.float64,
)
_MINOR_PROFILE = np.array(
    [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17],
    dtype=np.float64,
)

# 24 triad templates (12 major + 12 minor)
def _build_chord_templates() -> tuple[list[str], np.ndarray]:
    labels: list[str] = []
    rows: list[np.ndarray] = []
    maj_base = np.array([1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0], dtype=np.float64)
    min_base = np.array([1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0], dtype=np.float64)
    for root in range(12):
        v_maj = np.roll(maj_base, root)
        v_maj /= np.linalg.norm(v_maj)
        labels.append(NOTE_NAMES[root])
        rows.append(v_maj)

        v_min = np.roll(min_base, root)
        v_min /= np.linalg.norm(v_min)
        labels.append(f"{NOTE_NAMES[root]}m")
        rows.append(v_min)
    return labels, np.stack(rows, axis=0)


_CHORD_LABELS, _CHORD_MATRIX = _build_chord_templates()


def _to_mono_22k(audio: np.ndarray, sr: int) -> np.ndarray:
    arr = np.asarray(audio, dtype=np.float32)
    if arr.ndim == 2:
        mono = np.mean(arr, axis=1, dtype=np.float32)
    else:
        mono = arr.astype(np.float32, copy=False)
    if sr != ANALYSIS_SR and mono.size > 0:
        mono = librosa.resample(mono, orig_sr=sr, target_sr=ANALYSIS_SR)
    return np.ascontiguousarray(mono, dtype=np.float32)


def _sum_stems_mono(stems: dict[str, np.ndarray], keys: list[str]) -> np.ndarray:
    acc: np.ndarray | None = None
    for k in keys:
        arr = stems.get(k)
        if arr is None or arr.size == 0:
            continue
        mono = np.mean(arr, axis=1, dtype=np.float32) if arr.ndim == 2 else arr.astype(np.float32)
        if acc is None:
            acc = mono.copy()
        else:
            n = min(acc.shape[0], mono.shape[0])
            acc[:n] += mono[:n]
    return acc if acc is not None else np.zeros(0, dtype=np.float32)


def _detect_key(chroma: np.ndarray) -> str:
    mean_c = np.mean(chroma, axis=1)
    if float(np.std(mean_c)) < 1e-8:
        return ""
    best_corr = -2.0
    best_name = ""
    for root in range(12):
        maj = np.roll(_MAJOR_PROFILE, root)
        corr_maj = float(np.corrcoef(mean_c, maj)[0, 1])
        if corr_maj > best_corr:
            best_corr = corr_maj
            best_name = f"{NOTE_NAMES[root]} major"

        mnr = np.roll(_MINOR_PROFILE, root)
        corr_min = float(np.corrcoef(mean_c, mnr)[0, 1])
        if corr_min > best_corr:
            best_corr = corr_min
            best_name = f"{NOTE_NAMES[root]} minor"
    return best_name


def format_key_display(key: str) -> str:
    """Format 'A minor' / 'C major' using localized major/minor word."""
    if not key:
        return "—"
    parts = key.split()
    if len(parts) != 2:
        return key
    root, mode = parts
    if mode == "major":
        return f"{root} {tr('mode_major')}"
    if mode == "minor":
        return f"{root} {tr('mode_minor')}"
    return key


def analyze(stems: dict[str, np.ndarray], sr: int) -> dict[str, Any]:
    """Analyze BPM, beats, key, and beat-synchronous chords from separated stems."""
    if not stems:
        return {
            "bpm": 0.0,
            "beats_sec": [],
            "key": "",
            "chords": [],
            "version": ANALYSIS_VERSION,
        }

    all_keys = list(stems.keys())
    if "drums" in stems and float(np.max(np.abs(stems["drums"]))) > 1e-5:
        rhythm_mono = _to_mono_22k(stems["drums"], sr)
    else:
        rhythm_mono = _to_mono_22k(_sum_stems_mono(stems, all_keys), sr)

    duration_sec = rhythm_mono.shape[0] / float(ANALYSIS_SR) if rhythm_mono.size > 0 else 0.0

    # BPM & beats
    if rhythm_mono.size > 0 and float(np.max(np.abs(rhythm_mono))) > 1e-6:
        tempo_val, beat_frames = librosa.beat.beat_track(y=rhythm_mono, sr=ANALYSIS_SR)
        bpm = round(float(np.asarray(tempo_val).reshape(-1)[0]), 1)
        beat_frames = np.asarray(beat_frames, dtype=np.int64)
        beats_sec = [
            round(float(t), 4)
            for t in librosa.frames_to_time(beat_frames, sr=ANALYSIS_SR)
        ]
    else:
        bpm = 0.0
        beat_frames = np.zeros(0, dtype=np.int64)
        beats_sec = []

    # Harmonic signal: exclude drums (and vocals if > 2 stems)
    harm_keys = [k for k in all_keys if k != "drums"]
    if len(all_keys) > 2:
        harm_keys_no_vox = [k for k in harm_keys if k != "vocals"]
        if harm_keys_no_vox:
            harm_keys = harm_keys_no_vox
    harm_raw = _sum_stems_mono(stems, harm_keys)
    if harm_raw.size == 0 or float(np.max(np.abs(harm_raw))) <= 1e-6:
        harm_raw = _sum_stems_mono(stems, all_keys)
    harm_mono = _to_mono_22k(harm_raw, sr)

    key = ""
    chords: list[dict[str, Any]] = []
    if harm_mono.size >= 512 and float(np.max(np.abs(harm_mono))) > 1e-6:
        chroma = librosa.feature.chroma_cqt(y=harm_mono, sr=ANALYSIS_SR)
        key = _detect_key(chroma)

        n_frames = chroma.shape[1]
        if beat_frames.size >= 2:
            sync_frames = np.unique(np.clip(beat_frames, 0, max(0, n_frames - 1)))
        else:
            step = max(1, int(round(0.5 * ANALYSIS_SR / 512)))
            sync_frames = np.arange(0, n_frames, step, dtype=np.int64)

        if sync_frames.size > 0 and n_frames > 0:
            synced = librosa.util.sync(chroma, sync_frames, aggregate=np.median)
            # librosa.util.sync returns len(sync_frames)+1 segments (boundary frames 0..N)
            bounds = librosa.frames_to_time(
                np.unique(np.concatenate([[0], sync_frames, [n_frames]])),
                sr=ANALYSIS_SR,
            )
            norms = np.linalg.norm(synced, axis=0)
            max_norm = float(np.max(norms)) if norms.size else 0.0
            n_seg = min(synced.shape[1], max(0, len(bounds) - 1))

            raw_chords: list[tuple[float, float, str]] = []
            for idx in range(n_seg):
                start_t = float(bounds[idx])
                end_t = float(min(duration_sec, bounds[idx + 1])) if duration_sec > 0 else float(bounds[idx + 1])
                if end_t <= start_t:
                    continue
                vec = synced[:, idx]
                norm = float(norms[idx])
                if max_norm <= 1e-6 or norm < max_norm * 0.1 or norm < 1e-4:
                    label = "N"
                else:
                    unit = vec / norm
                    scores = _CHORD_MATRIX @ unit
                    label = _CHORD_LABELS[int(np.argmax(scores))]
                if raw_chords and raw_chords[-1][2] == label:
                    prev_s, _, _ = raw_chords[-1]
                    raw_chords[-1] = (prev_s, end_t, label)
                else:
                    raw_chords.append((start_t, end_t, label))

            chords = [
                {"start": round(s, 3), "end": round(e, 3), "label": lbl}
                for s, e, lbl in raw_chords
            ]

    return {
        "bpm": bpm,
        "beats_sec": beats_sec,
        "key": key,
        "chords": chords,
        "version": ANALYSIS_VERSION,
    }


def save_analysis(project_dir: str | Path, data: dict[str, Any]) -> Path:
    pdir = Path(project_dir)
    pdir.mkdir(parents=True, exist_ok=True)
    out = pdir / "analysis.json"
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def load_analysis(project_dir: str | Path) -> dict[str, Any] | None:
    p = Path(project_dir) / "analysis.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("version") == ANALYSIS_VERSION:
            return data
    except Exception:
        pass
    return None
