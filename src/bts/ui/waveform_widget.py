"""Waveform + A-B loop + chord lane interactive widget."""

from __future__ import annotations

from typing import Any

import numpy as np
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QWidget


def compute_peaks(stems: dict[str, np.ndarray], buckets: int = 3000) -> np.ndarray:
    """Compute max-abs mono waveform peaks over ~`buckets` bins without mutating stems."""
    if not stems:
        return np.zeros(0, dtype=np.float32)

    max_len = max((arr.shape[0] for arr in stems.values()), default=0)
    if max_len == 0:
        return np.zeros(0, dtype=np.float32)

    n_bins = min(buckets, max_len)
    if n_bins <= 0:
        return np.zeros(0, dtype=np.float32)

    edges = np.linspace(0, max_len, n_bins + 1, dtype=np.int64)
    peaks = np.zeros(n_bins, dtype=np.float32)

    # Process in chunks to stay memory-safe on read-only memmaps for long songs
    chunk_bins = 200
    for b0 in range(0, n_bins, chunk_bins):
        b1 = min(n_bins, b0 + chunk_bins)
        s0 = int(edges[b0])
        s1 = int(edges[b1])
        mix_chunk = np.zeros(s1 - s0, dtype=np.float32)
        for arr in stems.values():
            if s0 >= arr.shape[0]:
                continue
            end_i = min(s1, arr.shape[0])
            sl = arr[s0:end_i]
            if sl.ndim == 2:
                mix_chunk[: end_i - s0] += np.mean(sl, axis=1, dtype=np.float32)
            else:
                mix_chunk[: end_i - s0] += sl.astype(np.float32, copy=False)
        for bi in range(b0, b1):
            a = int(edges[bi]) - s0
            b = int(edges[bi + 1]) - s0
            if b > a:
                peaks[bi] = float(np.max(np.abs(mix_chunk[a:b])))

    max_val = float(np.max(peaks)) if peaks.size else 0.0
    if max_val > 1.0:
        peaks /= max_val
    return peaks


class WaveformWidget(QWidget):
    seek_requested = Signal(float)
    loop_selected = Signal(float, float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(86)
        self.setMaximumHeight(110)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._peaks = np.zeros(0, dtype=np.float32)
        self._duration_sec: float = 0.0
        self._position_sec: float = 0.0
        self._loop_start_sec: float | None = None
        self._loop_end_sec: float | None = None
        self._loop_enabled: bool = False
        self._chords: list[dict[str, Any]] = []

        self._dragging = False
        self._drag_start_x = 0.0
        self._drag_curr_x = 0.0

    @property
    def peaks(self) -> np.ndarray:
        return self._peaks

    def set_data(self, peaks: np.ndarray, duration_sec: float) -> None:
        self._peaks = np.asarray(peaks, dtype=np.float32)
        self._duration_sec = max(0.0, float(duration_sec))
        self.update()

    def set_position(self, pos_sec: float) -> None:
        self._position_sec = max(0.0, float(pos_sec))
        self.update()

    def set_loop(
        self, start_sec: float | None, end_sec: float | None, enabled: bool
    ) -> None:
        self._loop_start_sec = start_sec
        self._loop_end_sec = end_sec
        self._loop_enabled = bool(enabled)
        self.update()

    def set_chords(self, chords: list[dict[str, Any]]) -> None:
        self._chords = list(chords)
        self.update()

    def clear(self) -> None:
        self._peaks = np.zeros(0, dtype=np.float32)
        self._duration_sec = 0.0
        self._position_sec = 0.0
        self._loop_start_sec = None
        self._loop_end_sec = None
        self._loop_enabled = False
        self._chords = []
        self.update()

    def _x_to_sec(self, x: float) -> float:
        w = max(1, self.width())
        frac = max(0.0, min(1.0, x / w))
        return frac * self._duration_sec

    def _sec_to_x(self, sec: float) -> float:
        if self._duration_sec <= 0.0:
            return 0.0
        frac = max(0.0, min(1.0, sec / self._duration_sec))
        return frac * self.width()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._duration_sec > 0:
            self._dragging = True
            self._drag_start_x = float(event.position().x())
            self._drag_curr_x = self._drag_start_x
            self.update()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._drag_curr_x = float(event.position().x())
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            end_x = float(event.position().x())
            if abs(end_x - self._drag_start_x) >= 4.0 and self._duration_sec > 0:
                s0 = self._x_to_sec(min(self._drag_start_x, end_x))
                s1 = self._x_to_sec(max(self._drag_start_x, end_x))
                if s1 - s0 >= 0.1:
                    self.loop_selected.emit(s0, s1)
                else:
                    self.seek_requested.emit(self._x_to_sec(end_x))
            elif self._duration_sec > 0:
                self.seek_requested.emit(self._x_to_sec(end_x))
            self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        w = self.width()
        h = self.height()
        chord_h = 20
        wave_h = max(20, h - chord_h)

        # Background
        painter.fillRect(0, 0, w, h, QColor("#16171a"))
        painter.fillRect(0, wave_h, w, chord_h, QColor("#111215"))
        painter.setPen(QColor("#35373c"))
        painter.drawRect(0, 0, w - 1, h - 1)
        painter.drawLine(0, wave_h, w - 1, wave_h)

        # Waveform bars
        if self._peaks.size > 0 and w > 2:
            mid_y = wave_h / 2.0
            max_amp = (wave_h / 2.0) - 4.0
            n_peaks = self._peaks.size
            painter.setPen(QColor("#3b82f6"))
            for x in range(w):
                i0 = int(x * n_peaks / w)
                i1 = max(i0 + 1, int((x + 1) * n_peaks / w))
                amp = float(np.max(self._peaks[i0:min(n_peaks, i1)]))
                bar = max(1.0, amp * max_amp)
                painter.drawLine(x, int(mid_y - bar), x, int(mid_y + bar))

        # Chord lane
        if self._chords and self._duration_sec > 0:
            font = QFont()
            font.setPointSize(8)
            painter.setFont(font)
            for idx, ch in enumerate(self._chords):
                x0 = self._sec_to_x(float(ch["start"]))
                x1 = self._sec_to_x(float(ch["end"]))
                cw = x1 - x0
                if cw < 2:
                    continue
                bg = QColor("#1c1f24") if idx % 2 == 0 else QColor("#22262c")
                painter.fillRect(QRectF(x0, wave_h + 1, cw, chord_h - 2), bg)
                painter.setPen(QColor("#9aa0a6"))
                painter.drawLine(int(x0), wave_h + 1, int(x0), h - 2)
                if cw >= 18:
                    painter.setPen(QColor("#e8eaed"))
                    painter.drawText(
                        QRectF(x0 + 3, wave_h + 1, cw - 4, chord_h - 2),
                        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                        str(ch.get("label", "")),
                    )

        # Loop region
        if (
            self._loop_start_sec is not None
            and self._loop_end_sec is not None
            and self._loop_end_sec > self._loop_start_sec
            and self._duration_sec > 0
        ):
            lx0 = self._sec_to_x(self._loop_start_sec)
            lx1 = self._sec_to_x(self._loop_end_sec)
            fill = (
                QColor(245, 158, 11, 55)
                if self._loop_enabled
                else QColor(245, 158, 11, 25)
            )
            painter.fillRect(QRectF(lx0, 1, max(1.0, lx1 - lx0), wave_h - 1), fill)
            pen = QPen(QColor("#f59e0b"), 2)
            painter.setPen(pen)
            painter.drawLine(int(lx0), 1, int(lx0), wave_h - 1)
            painter.drawLine(int(lx1), 1, int(lx1), wave_h - 1)

        # Live drag preview
        if self._dragging and abs(self._drag_curr_x - self._drag_start_x) >= 4.0:
            dx0 = min(self._drag_start_x, self._drag_curr_x)
            dx1 = max(self._drag_start_x, self._drag_curr_x)
            painter.fillRect(
                QRectF(dx0, 1, dx1 - dx0, wave_h - 1), QColor(96, 165, 250, 55)
            )

        # Playhead
        if self._duration_sec > 0:
            px = int(round(self._sec_to_x(self._position_sec)))
            painter.setPen(QPen(QColor("#ef4444"), 2))
            painter.drawLine(px, 1, px, h - 2)
