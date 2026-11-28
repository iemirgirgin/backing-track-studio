"""Application settings persistence."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path


def default_output_dir() -> str:
    return str(Path.home() / "Music" / "BackingTrackStudio")


@dataclass
class Settings:
    language: str = "tr"
    output_dir: str = field(default_factory=default_output_dir)
    device: str = "auto"  # "auto" | "cuda" | "cpu"
    model: str = "htdemucs_6s"
    export_format: str = "wav"  # "wav" | "mp3" | "flac"
    mp3_bitrate: str = "320k"


def get_settings_path() -> Path:
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else (Path.home() / "AppData" / "Roaming")
    return base / "BackingTrackStudio" / "settings.json"


def load_settings() -> Settings:
    """Load settings from JSON, falling back to defaults if missing or corrupt."""
    path = get_settings_path()
    defaults = Settings()
    if not path.is_file():
        return defaults
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return defaults
    except (OSError, json.JSONDecodeError, ValueError):
        return defaults

    lang = raw.get("language", defaults.language)
    if lang not in ("tr", "en"):
        lang = defaults.language
    device = raw.get("device", defaults.device)
    if device not in ("auto", "cuda", "cpu"):
        device = defaults.device
    model = raw.get("model", defaults.model)
    if model not in ("htdemucs_6s", "htdemucs", "htdemucs_ft"):
        model = defaults.model
    fmt = raw.get("export_format", defaults.export_format)
    if fmt not in ("wav", "mp3", "flac"):
        fmt = defaults.export_format
    bitrate = str(raw.get("mp3_bitrate", defaults.mp3_bitrate) or defaults.mp3_bitrate)
    output_dir = str(raw.get("output_dir", defaults.output_dir) or defaults.output_dir)

    return Settings(
        language=lang,
        output_dir=output_dir,
        device=device,
        model=model,
        export_format=fmt,
        mp3_bitrate=bitrate,
    )


def save_settings(settings: Settings) -> Path:
    """Persist settings as JSON."""
    path = get_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(settings), indent=2, ensure_ascii=False), encoding="utf-8")
    return path
