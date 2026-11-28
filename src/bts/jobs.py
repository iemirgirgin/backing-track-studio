"""Background QThread worker jobs for separation, download, effects, export, and batch."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PySide6.QtCore import QObject, QThread, Signal, Slot

from bts import analysis, audio_io, effects, updater
from bts.cache import ResultCache, compute_file_hash, make_cache_key
from bts.downloader import Cancelled, download_audio, sanitize_name
from bts.i18n import tr
from bts.separator import Separator, load_project, make_project_dir, save_project


def _status_text(stage: str) -> str:
    mapping = {
        "downloading": "status_downloading",
        "converting": "status_decoding",
        "decoding": "status_decoding",
        "loading_model": "status_loading_model",
        "separating": "status_separating",
        "saving": "status_saving",
        "oom_cpu_fallback": "status_oom_cpu_fallback",
        "applying_effects": "status_applying_effects",
        "exporting": "status_exporting",
    }
    key = mapping.get(stage)
    return tr(key) if key else stage


class BaseWorker(QObject):
    progress = Signal(float, str)
    finished = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    @Slot()
    def run(self) -> None:
        try:
            result = self.execute()
            if self.cancel_event.is_set():
                self.cancelled.emit()
            else:
                self.finished.emit(result)
        except Cancelled:
            self.cancelled.emit()
        except Exception as exc:
            self.failed.emit(str(exc))

    def execute(self) -> Any:
        raise NotImplementedError


def start_worker_in_thread(
    worker: BaseWorker, parent: QObject | None = None
) -> tuple[QThread, BaseWorker]:
    """Move a BaseWorker into a new QThread and start it."""
    thread = QThread(parent)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.finished.connect(thread.quit)
    worker.failed.connect(thread.quit)
    worker.cancelled.connect(thread.quit)
    thread.finished.connect(worker.deleteLater)
    thread.finished.connect(thread.deleteLater)
    thread.start()
    return thread, worker


class DownloadWorker(BaseWorker):
    def __init__(self, url: str, dest_dir: str | Path) -> None:
        super().__init__()
        self.url = url
        self.dest_dir = Path(dest_dir)

    def execute(self) -> Path:
        def cb(frac: float, stage: str) -> None:
            self.progress.emit(frac, _status_text(stage))

        return download_audio(
            self.url,
            self.dest_dir,
            progress_cb=cb,
            cancel_event=self.cancel_event,
        )


class SeparateWorker(BaseWorker):
    def __init__(
        self,
        separator: Separator,
        source: str,
        is_url: bool,
        model_name: str,
        device: str,
        output_dir: str | Path,
        quality: str = "balanced",
        skip_cache: bool = False,
    ) -> None:
        super().__init__()
        self.separator = separator
        self.source = source
        self.is_url = is_url
        self.model_name = model_name
        self.device = device
        self.output_dir = Path(output_dir)
        self.quality = quality
        self.skip_cache = skip_cache

    def execute(self) -> dict[str, Any]:
        src_path: Path
        if self.is_url:
            dl_dir = self.output_dir / "_downloads"

            def dl_cb(frac: float, stage: str) -> None:
                self.progress.emit(frac * 0.2, _status_text(stage))

            src_path = download_audio(
                self.source,
                dl_dir,
                progress_cb=dl_cb,
                cancel_event=self.cancel_event,
            )
            base_progress = 0.2
        else:
            src_path = Path(self.source)
            base_progress = 0.0

        if self.cancel_event.is_set():
            raise Cancelled("Cancelled")

        source_hash = compute_file_hash(src_path)
        cache = ResultCache(self.output_dir)
        cache_key = make_cache_key(source_hash, self.model_name, self.quality)
        if not self.skip_cache:
            cached_dir = cache.get(cache_key)
            if cached_dir is not None:
                meta, mm_stems = load_project(cached_dir)
                if mm_stems:
                    self.progress.emit(1.0, tr("status_done"))
                    return {
                        "name": str(meta.get("name") or cached_dir.name),
                        "project_dir": str(cached_dir),
                        "model": self.model_name,
                        "sr": int(meta.get("sr") or audio_io.DEFAULT_SR),
                        "stems": mm_stems,
                        "source": self.source,
                    }

        self.progress.emit(base_progress + 0.03, _status_text("decoding"))
        audio = audio_io.decode(src_path, sr=audio_io.DEFAULT_SR)

        if self.cancel_event.is_set():
            raise Cancelled("Cancelled")

        sep_start = base_progress + 0.05
        sep_span = 0.90 - base_progress

        def sep_cb(frac: float, stage: str) -> None:
            if frac < 0:
                self.progress.emit(-1.0, _status_text(stage))
            else:
                self.progress.emit(sep_start + frac * sep_span, _status_text(stage))

        stems = self.separator.separate(
            audio,
            model_name=self.model_name,
            device=self.device,
            quality=self.quality,
            progress_cb=sep_cb,
            cancel_event=self.cancel_event,
        )

        if self.cancel_event.is_set():
            raise Cancelled("Cancelled")

        song_name = sanitize_name(src_path.stem, fallback="untitled")
        project_dir = make_project_dir(self.output_dir, song_name)
        self.progress.emit(0.95, _status_text("saving"))
        save_project(
            stems,
            project_dir,
            name=song_name,
            model=self.model_name,
            sr=audio_io.DEFAULT_SR,
            source=self.source,
            quality=self.quality,
            source_hash=source_hash,
        )
        cache.put(cache_key, project_dir)
        del stems
        _, mm_stems = load_project(project_dir)

        self.progress.emit(1.0, tr("status_done"))
        return {
            "name": song_name,
            "project_dir": str(project_dir),
            "model": self.model_name,
            "sr": audio_io.DEFAULT_SR,
            "stems": mm_stems,
            "source": self.source,
        }


class ExportWorker(BaseWorker):
    def __init__(
        self,
        tasks: list[tuple[Path, np.ndarray]],
        sr: int,
        fmt: str,
        bitrate: str,
        tempo: float = 1.0,
        semitones: float = 0.0,
    ) -> None:
        super().__init__()
        self.tasks = tasks
        self.sr = sr
        self.fmt = fmt
        self.bitrate = bitrate
        self.tempo = float(tempo)
        self.semitones = float(semitones)

    def execute(self) -> list[Path]:
        total = max(1, len(self.tasks))
        written: list[Path] = []
        for i, (out_path, audio) in enumerate(self.tasks):
            if self.cancel_event.is_set():
                raise Cancelled("Cancelled")
            self.progress.emit(i / total, _status_text("exporting"))
            processed = effects.process(
                audio, sr=self.sr, tempo=self.tempo, semitones=self.semitones
            )
            written.append(
                audio_io.write(
                    out_path, processed, sr=self.sr, fmt=self.fmt, bitrate=self.bitrate
                )
            )
        self.progress.emit(1.0, tr("status_done"))
        return written


class AnalysisWorker(BaseWorker):
    def __init__(
        self,
        stems: dict[str, np.ndarray],
        sr: int,
        project_dir: str | Path | None = None,
    ) -> None:
        super().__init__()
        self.stems = stems
        self.sr = sr
        self.project_dir = Path(project_dir) if project_dir else None

    def execute(self) -> dict[str, Any]:
        if self.project_dir is not None:
            cached = analysis.load_analysis(self.project_dir)
            if cached is not None:
                return cached
        res = analysis.analyze(self.stems, self.sr)
        if self.project_dir is not None and not self.cancel_event.is_set():
            analysis.save_analysis(self.project_dir, res)
        return res


class UpdateCheckWorker(BaseWorker):
    def __init__(self, repo: str, current_version: str) -> None:
        super().__init__()
        self.repo = repo
        self.current_version = current_version

    def execute(self):
        return updater.check_latest(self.repo, self.current_version)


@dataclass
class BatchItem:
    source: str
    is_url: bool
    label: str


class BatchWorker(BaseWorker):
    item_status = Signal(int, str)

    def __init__(
        self,
        separator: Separator,
        items: list[BatchItem],
        model_name: str,
        device: str,
        output_dir: str | Path,
        muted_stems: set[str],
        export_mix: bool,
        export_stems: bool,
        fmt: str,
        bitrate: str,
        quality: str = "balanced",
        tempo: float = 1.0,
        semitones: float = 0.0,
    ) -> None:
        super().__init__()
        self.separator = separator
        self.items = items
        self.model_name = model_name
        self.device = device
        self.output_dir = Path(output_dir)
        self.muted_stems = muted_stems
        self.export_mix = export_mix
        self.export_stems = export_stems
        self.fmt = fmt
        self.bitrate = bitrate
        self.quality = quality
        self.tempo = float(tempo)
        self.semitones = float(semitones)

    def execute(self) -> dict[str, int]:
        total = len(self.items)
        ok_count = 0
        cache = ResultCache(self.output_dir)

        for idx, item in enumerate(self.items):
            if self.cancel_event.is_set():
                self.item_status.emit(idx, tr("batch_status_cancelled"))
                raise Cancelled("Batch cancelled")

            self.item_status.emit(idx, tr("batch_status_running", pct=0))
            try:
                src_path: Path
                if item.is_url:
                    dl_dir = self.output_dir / "_downloads"

                    def dl_cb(frac: float, stage: str, i=idx) -> None:
                        pct = int(frac * 20)
                        self.item_status.emit(i, tr("batch_status_running", pct=pct))
                        self.progress.emit((i + frac * 0.2) / max(1, total), _status_text(stage))

                    src_path = download_audio(
                        item.source,
                        dl_dir,
                        progress_cb=dl_cb,
                        cancel_event=self.cancel_event,
                    )
                    base = 0.2
                else:
                    src_path = Path(item.source)
                    base = 0.0

                source_hash = compute_file_hash(src_path)
                cache_key = make_cache_key(source_hash, self.model_name, self.quality)
                cached_dir = cache.get(cache_key)
                from_cache = False

                if cached_dir is not None:
                    meta, stems = load_project(cached_dir)
                    if stems:
                        song_name = str(meta.get("name") or cached_dir.name)
                        project_dir = cached_dir
                        from_cache = True

                if not from_cache:
                    audio = audio_io.decode(src_path, sr=audio_io.DEFAULT_SR)

                    def sep_cb(frac: float, stage: str, i=idx, b=base) -> None:
                        if frac < 0:
                            self.item_status.emit(i, _status_text(stage))
                            self.progress.emit(-1.0, _status_text(stage))
                            return
                        overall_item = b + 0.05 + frac * (0.90 - b)
                        pct = int(overall_item * 100)
                        self.item_status.emit(i, tr("batch_status_running", pct=pct))
                        self.progress.emit((i + overall_item) / max(1, total), _status_text(stage))

                    raw_stems = self.separator.separate(
                        audio,
                        model_name=self.model_name,
                        device=self.device,
                        quality=self.quality,
                        progress_cb=sep_cb,
                        cancel_event=self.cancel_event,
                    )

                    song_name = sanitize_name(src_path.stem, fallback=f"track_{idx + 1}")
                    project_dir = make_project_dir(self.output_dir, song_name)
                    save_project(
                        raw_stems,
                        project_dir,
                        name=song_name,
                        model=self.model_name,
                        sr=audio_io.DEFAULT_SR,
                        source=item.source,
                        quality=self.quality,
                        source_hash=source_hash,
                    )
                    cache.put(cache_key, project_dir)
                    del raw_stems
                    _, stems = load_project(project_dir)

                fx_parts: list[str] = []
                if abs(self.semitones) > 1e-6:
                    fx_parts.append(f"{int(round(self.semitones)):+d}st")
                if abs(self.tempo - 1.0) > 1e-6:
                    fx_parts.append(f"{int(round(self.tempo * 100))}%")
                fx_suffix = f" ({', '.join(fx_parts)})" if fx_parts else ""

                if self.export_mix:
                    kept = [
                        arr for sname, arr in stems.items() if sname not in self.muted_stems
                    ]
                    if kept:
                        mix = np.sum(kept, axis=0, dtype=np.float32)
                    else:
                        first = next(iter(stems.values()))
                        mix = np.zeros_like(first, dtype=np.float32)
                    mix = effects.process(
                        mix, sr=audio_io.DEFAULT_SR, tempo=self.tempo, semitones=self.semitones
                    )
                    removed_present = [s for s in stems if s in self.muted_stems]
                    suffix = (
                        f"backing (no {', '.join(removed_present)})"
                        if removed_present
                        else "backing"
                    )
                    mix_path = project_dir / f"{song_name} - {suffix}{fx_suffix}.{self.fmt}"
                    audio_io.write(
                        mix_path, mix, sr=audio_io.DEFAULT_SR, fmt=self.fmt, bitrate=self.bitrate
                    )

                if self.export_stems:
                    for sname, arr in stems.items():
                        proc = effects.process(
                            arr, sr=audio_io.DEFAULT_SR, tempo=self.tempo, semitones=self.semitones
                        )
                        stem_path = project_dir / f"{song_name} - {sname}{fx_suffix}.{self.fmt}"
                        audio_io.write(
                            stem_path,
                            proc,
                            sr=audio_io.DEFAULT_SR,
                            fmt=self.fmt,
                            bitrate=self.bitrate,
                        )

                ok_count += 1
                self.item_status.emit(
                    idx, tr("batch_status_cached") if from_cache else tr("batch_status_done")
                )
                self.progress.emit((idx + 1) / max(1, total), tr("status_done"))
            except Cancelled:
                self.item_status.emit(idx, tr("batch_status_cancelled"))
                raise
            except Exception as exc:
                self.item_status.emit(idx, tr("batch_status_error", err=str(exc)))
                self.progress.emit((idx + 1) / max(1, total), str(exc))

        return {"ok": ok_count, "total": total}
