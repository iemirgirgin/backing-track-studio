"""Thread-safe real-time stem mixer and sounddevice playback engine."""

from __future__ import annotations

import threading
from dataclasses import dataclass

import numpy as np
import sounddevice as sd


class AudioDeviceError(RuntimeError):
    """Raised when no audio output device is available or stream opening fails."""


@dataclass
class StemState:
    gain: float = 1.0
    mute: bool = False
    solo: bool = False


class MixerEngine:
    """Mixes multiple stereo stems with gain, mute, solo, and master volume."""

    def __init__(self, sr: int = 44100, blocksize: int = 1024) -> None:
        self.sr = sr
        self.blocksize = blocksize
        self._lock = threading.Lock()
        self._stems: dict[str, np.ndarray] = {}
        self._states: dict[str, StemState] = {}
        self._master: float = 1.0
        self._pos: int = 0
        self._playing: bool = False
        self._duration_samples: int = 0
        self._stream: sd.OutputStream | None = None

    @property
    def playing(self) -> bool:
        with self._lock:
            return self._playing

    @property
    def duration_samples(self) -> int:
        with self._lock:
            return self._duration_samples

    @property
    def duration_sec(self) -> float:
        with self._lock:
            return self._duration_samples / self.sr if self.sr > 0 else 0.0

    @property
    def position_sec(self) -> float:
        with self._lock:
            return self._pos / self.sr if self.sr > 0 else 0.0

    @property
    def stem_names(self) -> list[str]:
        with self._lock:
            return list(self._stems.keys())

    def get_states(self) -> dict[str, StemState]:
        with self._lock:
            return {
                k: StemState(v.gain, v.mute, v.solo) for k, v in self._states.items()
            }

    def set_stems(
        self,
        stems: dict[str, np.ndarray],
        preserve_relative_pos: bool = False,
        reset_mixer: bool = True,
    ) -> None:
        """Load or swap stems. Optionally preserves relative playback position."""
        with self._lock:
            rel = 0.0
            if preserve_relative_pos and self._duration_samples > 0:
                rel = min(1.0, max(0.0, self._pos / self._duration_samples))

            clean: dict[str, np.ndarray] = {}
            max_len = 0
            for name, arr in stems.items():
                f32 = np.asarray(arr, dtype=np.float32)
                if f32.ndim == 1:
                    f32 = np.stack([f32, f32], axis=-1)
                clean[name] = f32
                if f32.shape[0] > max_len:
                    max_len = f32.shape[0]

            self._stems = clean
            self._duration_samples = max_len
            if reset_mixer or not self._states:
                self._states = {name: StemState() for name in clean}
            else:
                self._states = {
                    name: self._states.get(name, StemState()) for name in clean
                }
            self._pos = int(round(rel * max_len)) if preserve_relative_pos else 0
            if self._pos >= max_len:
                self._pos = 0

    def set_gain(self, name: str, gain: float) -> None:
        with self._lock:
            if name in self._states:
                self._states[name].gain = float(max(0.0, min(1.5, gain)))

    def set_mute(self, name: str, mute: bool) -> None:
        with self._lock:
            if name in self._states:
                self._states[name].mute = bool(mute)

    def set_solo(self, name: str, solo: bool) -> None:
        with self._lock:
            if name in self._states:
                self._states[name].solo = bool(solo)

    def set_master(self, master: float) -> None:
        with self._lock:
            self._master = float(max(0.0, min(1.5, master)))

    def _active_stems_locked(self) -> list[tuple[np.ndarray, float]]:
        any_solo = any(st.solo for st in self._states.values())
        active: list[tuple[np.ndarray, float]] = []
        for name, arr in self._stems.items():
            st = self._states[name]
            if st.mute:
                continue
            if any_solo and not st.solo:
                continue
            gain = st.gain * self._master
            if gain > 0.0:
                active.append((arr, gain))
        return active

    def render_block(self, n: int) -> np.ndarray:
        """Render the next `n` stereo frames using current gain/mute/solo/master."""
        out = np.zeros((n, 2), dtype=np.float32)
        with self._lock:
            if self._duration_samples == 0 or self._pos >= self._duration_samples:
                self._playing = False
                return out

            start = self._pos
            end = min(start + n, self._duration_samples)
            count = end - start
            active = self._active_stems_locked()

            for arr, gain in active:
                if start < arr.shape[0]:
                    avail_end = min(end, arr.shape[0])
                    avail_count = avail_end - start
                    if avail_count > 0:
                        out[:avail_count] += arr[start:avail_end] * gain

            self._pos = end
            if self._pos >= self._duration_samples:
                self._playing = False

        np.clip(out, -1.0, 1.0, out=out)
        return out

    def mixdown(self) -> np.ndarray:
        """Render the entire mixdown from start to end without moving playhead."""
        with self._lock:
            total = self._duration_samples
            if total == 0:
                return np.zeros((0, 2), dtype=np.float32)
            out = np.zeros((total, 2), dtype=np.float32)
            for arr, gain in self._active_stems_locked():
                length = min(total, arr.shape[0])
                out[:length] += arr[:length] * gain
        np.clip(out, -1.0, 1.0, out=out)
        return out

    def _audio_callback(self, outdata: np.ndarray, frames: int, time_info, status) -> None:
        with self._lock:
            is_playing = self._playing
        if not is_playing:
            outdata.fill(0.0)
            return
        block = self.render_block(frames)
        outdata[:] = block

    def _ensure_stream(self) -> None:
        if self._stream is not None:
            return
        try:
            self._stream = sd.OutputStream(
                samplerate=self.sr,
                channels=2,
                dtype="float32",
                blocksize=self.blocksize,
                callback=self._audio_callback,
            )
            self._stream.start()
        except Exception as exc:
            self._stream = None
            raise AudioDeviceError(str(exc)) from exc

    def play(self) -> None:
        with self._lock:
            if self._duration_samples == 0:
                return
            if self._pos >= self._duration_samples:
                self._pos = 0
        self._ensure_stream()
        with self._lock:
            self._playing = True

    def pause(self) -> None:
        with self._lock:
            self._playing = False

    def stop(self) -> None:
        with self._lock:
            self._playing = False
            self._pos = 0

    def seek(self, sec: float) -> None:
        with self._lock:
            if self._duration_samples == 0:
                self._pos = 0
                return
            sample = int(round(sec * self.sr))
            self._pos = max(0, min(self._duration_samples, sample))

    def close(self) -> None:
        with self._lock:
            self._playing = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
