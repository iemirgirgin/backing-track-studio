"""SHA-1 source hashing and separation result cache index."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

CHUNK_SIZE = 1024 * 1024  # 1 MB


def compute_file_hash(path: str | Path) -> str:
    """Compute SHA-1 hex digest of a file streamed in 1 MB chunks."""
    h = hashlib.sha1()
    with Path(path).open("rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def make_cache_key(source_hash: str, model: str, quality: str) -> str:
    return f"{source_hash}:{model}:{quality}"


class ResultCache:
    """Maps `<sha1>:<model>:<quality>` to a saved project directory in `_index.json`."""

    def __init__(self, output_dir: str | Path) -> None:
        self.output_dir = Path(output_dir)
        self.index_path = self.output_dir / "_index.json"

    def _load(self) -> dict[str, str]:
        if not self.index_path.is_file():
            return {}
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()}
        except Exception:
            pass
        return {}

    def _save(self, data: dict[str, str]) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.index_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def get(self, key: str) -> Path | None:
        data = self._load()
        raw_dir = data.get(key)
        if not raw_dir:
            return None
        pdir = Path(raw_dir)
        if not (pdir / "project.json").is_file():
            del data[key]
            self._save(data)
            return None
        return pdir

    def put(self, key: str, project_dir: str | Path) -> None:
        data = self._load()
        data[key] = str(Path(project_dir))
        self._save(data)
