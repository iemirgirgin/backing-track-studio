"""Thread-safe real-time stem mixer, loop, metronome, count-in, and Rubber Band engine."""

from __future__ import annotations

import threading
from dataclasses import dataclass

import numpy as np
import pylibrb as rb
import sounddevice as sd


class AudioDeviceError(RuntimeError):
    """Raised when no audio output device is available or stream opening fails."""


VALID_CHANNEL_MODES = ("stereo", "left", "right", "mid", "side")


@dataclass
class StemState:
    gain: float = 1.0
    mute: bool = False
    solo: bool = False
    channel_mode: str = "stereo"


def _apply_channel_mode(chunk: np.ndarray, mode: str) -> np.ndarray:
    """Return stereo (n, 2) float32 view/copy for channel isolation mode without mutating chunk."""
    if mode == "stereo" or chunk.shape[1] < 2:
        return chunk
    if mode == "left":
        left = chunk[:, 0]
        return np.stack([left, left], axis=-1)
    if mode == "right":
        right = chunk[:, 1]
        return np.stack([right, right], axis=-1)
    if mode == "mid":
        mid = 0.5 * (chunk[:, 0] + chunk[:, 1])
        return np.stack([mid, mid], axis=-1)
    if mode == "side":
        side = 0.5 * (chunk[:, 0] - chunk[:, 1])
        return np.stack([side, -side], axis=-1)
    return chunk


def _make_click(sr: int, freq_hz: float, duration_sec: float = 0.035, peak: float = 0.6) -> np.ndarray:
    n = max(1, int(round(sr * duration_sec)))
    t = np.arange(n, dtype=np.float32) / float(sr)
    tau = max(1e-4, duration_sec / 4.5)
    env = np.exp(-t / tau).astype(np.float32)
    mono = (peak * env * np.sin(2.0 * np.pi * freq_hz * t)).astype(np.float32)
    return np.stack([mono, mono], axis=-1)


class MixerEngine:
    """Mixes multiple stereo stems with gain, mute, solo, A-B loop, metronome, and real-time pitch/tempo."""

    def __init__(self, sr: int = 44100, blocksize: int = 2048) -> None:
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

        # A-B loop (source samples)
        self._loop_start: int | None = None
        self._loop_end: int | None = None
        self._loop_enabled: bool = False

        # Metronome
        self._beat_samples: np.ndarray = np.zeros(0, dtype=np.int64)
        self._downbeat_every: int = 4
        self._bpm: float | None = None
        self._metronome_enabled: bool = False
        self._metronome_gain: float = 0.7
        self._click_downbeat = _make_click(sr, 1500.0)
        self._click_normal = _make_click(sr, 1000.0)
        self._active_clicks: list[tuple[np.ndarray, int]] = []

        # Count-in (output domain)
        self._count_in_active: bool = False
        self._count_in_pos: int = 0
        self._count_in_total: int = 0
        self._count_in_interval: int = 0

        # Real-time tempo & pitch (pylibrb)
        self._tempo: float = 1.0
        self._pitch: float = 0.0
        self._stretcher: rb.RubberBandStretcher | None = None
        self._stretcher_used: bool = False
        self._needs_stretcher_reset: bool = False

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
    def position_samples(self) -> int:
        with self._lock:
            return self._pos

    @property
    def stem_names(self) -> list[str]:
        with self._lock:
            return list(self._stems.keys())

    @property
    def loop_enabled(self) -> bool:
        with self._lock:
            return self._loop_enabled

    @property
    def loop_start_sec(self) -> float | None:
        with self._lock:
            return None if self._loop_start is None else self._loop_start / self.sr

    @property
    def loop_end_sec(self) -> float | None:
        with self._lock:
            return None if self._loop_end is None else self._loop_end / self.sr

    @property
    def tempo(self) -> float:
        with self._lock:
            return self._tempo

    @property
    def pitch(self) -> float:
        with self._lock:
            return self._pitch

    @property
    def metronome_enabled(self) -> bool:
        with self._lock:
            return self._metronome_enabled

    @property
    def metronome_gain(self) -> float:
        with self._lock:
            return self._metronome_gain

    @property
    def master(self) -> float:
        with self._lock:
            return self._master

    def get_states(self) -> dict[str, StemState]:
        with self._lock:
            return {
                k: StemState(v.gain, v.mute, v.solo, v.channel_mode)
                for k, v in self._states.items()
            }

    def set_stems(
        self,
        stems: dict[str, np.ndarray],
        preserve_relative_pos: bool = False,
        reset_mixer: bool = True,
    ) -> None:
        """Load or swap stems without copying already-float32 2D arrays (e.g. memmaps)."""
        with self._lock:
            rel = 0.0
            if preserve_relative_pos and self._duration_samples > 0:
                rel = min(1.0, max(0.0, self._pos / self._duration_samples))

            clean: dict[str, np.ndarray] = {}
            max_len = 0
            for name, arr in stems.items():
                if isinstance(arr, np.ndarray) and arr.ndim == 2 and arr.dtype == np.float32:
                    f32 = arr
                else:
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
            self._active_clicks.clear()
            self._needs_stretcher_reset = True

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

    def set_channel_mode(self, name: str, mode: str) -> None:
        with self._lock:
            if name in self._states:
                self._states[name].channel_mode = (
                    mode if mode in VALID_CHANNEL_MODES else "stereo"
                )

    def set_master(self, master: float) -> None:
        with self._lock:
            self._master = float(max(0.0, min(1.5, master)))

    def set_loop(self, start_sec: float, end_sec: float) -> None:
        with self._lock:
            s = max(0, min(self._duration_samples, int(round(start_sec * self.sr))))
            e = max(0, min(self._duration_samples, int(round(end_sec * self.sr))))
            if e > s:
                self._loop_start = s
                self._loop_end = e
            else:
                self._loop_start = None
                self._loop_end = None

    def set_loop_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._loop_enabled = bool(enabled)

    def clear_loop(self) -> None:
        with self._lock:
            self._loop_start = None
            self._loop_end = None
            self._loop_enabled = False

    def set_beats(
        self,
        beat_samples: np.ndarray,
        downbeat_every: int = 4,
        bpm: float | None = None,
    ) -> None:
        with self._lock:
            arr = np.asarray(beat_samples, dtype=np.int64).ravel()
            arr.sort()
            self._beat_samples = arr
            self._downbeat_every = max(1, int(downbeat_every))
            self._bpm = float(bpm) if bpm is not None and bpm > 0 else None
            self._active_clicks.clear()

    def set_metronome(self, enabled: bool, gain: float = 0.7) -> None:
        with self._lock:
            self._metronome_enabled = bool(enabled)
            self._metronome_gain = float(max(0.0, min(1.5, gain)))

    def set_tempo(self, factor: float) -> None:
        with self._lock:
            self._tempo = float(max(0.5, min(2.0, factor)))

    def set_pitch(self, semitones: float) -> None:
        with self._lock:
            self._pitch = float(max(-12.0, min(12.0, semitones)))

    def _active_stems_locked(self) -> list[tuple[np.ndarray, float, str]]:
        any_solo = any(st.solo for st in self._states.values())
        active: list[tuple[np.ndarray, float, str]] = []
        for name, arr in self._stems.items():
            st = self._states[name]
            if st.mute:
                continue
            if any_solo and not st.solo:
                continue
            gain = st.gain * self._master
            if gain > 0.0:
                active.append((arr, gain, st.channel_mode))
        return active

    def _has_valid_loop_locked(self) -> bool:
        return (
            self._loop_enabled
            and self._loop_start is not None
            and self._loop_end is not None
            and self._loop_end > self._loop_start
        )

    def _mix_metronome_segment_locked(
        self, out: np.ndarray, dst_offset: int, seg_start: int, seg_end: int
    ) -> None:
        count = seg_end - seg_start
        if count <= 0:
            return
        gain = self._metronome_gain
        # Carry-over tails from previous blocks/segments
        next_clicks: list[tuple[np.ndarray, int]] = []
        for click_arr, offset in self._active_clicks:
            rem = click_arr.shape[0] - offset
            take = min(count, rem)
            if take > 0:
                out[dst_offset : dst_offset + take] += click_arr[offset : offset + take] * gain
            if rem > take:
                next_clicks.append((click_arr, offset + take))
        self._active_clicks = next_clicks

        if not self._metronome_enabled or self._beat_samples.size == 0 or gain <= 0.0:
            return

        lo = int(np.searchsorted(self._beat_samples, seg_start, side="left"))
        hi = int(np.searchsorted(self._beat_samples, seg_end, side="left"))
        for idx in range(lo, hi):
            beat_pos = int(self._beat_samples[idx])
            rel = beat_pos - seg_start
            click = (
                self._click_downbeat
                if (idx % self._downbeat_every == 0)
                else self._click_normal
            )
            take = min(click.shape[0], count - rel)
            if take > 0:
                out[dst_offset + rel : dst_offset + rel + take] += click[:take] * gain
            if click.shape[0] > take:
                self._active_clicks.append((click, take))

    def render_block(self, n: int) -> np.ndarray:
        """Render `n` stereo frames in the source sample domain (with A-B loop & metronome)."""
        out = np.zeros((n, 2), dtype=np.float32)
        with self._lock:
            if self._duration_samples == 0:
                self._playing = False
                return out

            filled = 0
            active = self._active_stems_locked()
            loop_valid = self._has_valid_loop_locked()

            while filled < n:
                if loop_valid and self._pos < self._loop_end:
                    limit = self._loop_end
                    wrapping = True
                else:
                    limit = self._duration_samples
                    wrapping = False

                if self._pos >= limit:
                    if wrapping:
                        self._pos = self._loop_start  # type: ignore[assignment]
                        self._needs_stretcher_reset = True
                        continue
                    self._playing = False
                    break

                take = min(n - filled, limit - self._pos)
                seg_start = self._pos
                seg_end = seg_start + take

                for arr, gain, ch_mode in active:
                    if seg_start < arr.shape[0]:
                        avail_end = min(seg_end, arr.shape[0])
                        avail_count = avail_end - seg_start
                        if avail_count > 0:
                            chunk = _apply_channel_mode(arr[seg_start:avail_end], ch_mode)
                            out[filled : filled + avail_count] += chunk * gain

                self._mix_metronome_segment_locked(out, filled, seg_start, seg_end)

                self._pos = seg_end
                filled += take

                if wrapping and self._pos >= self._loop_end:
                    self._pos = self._loop_start  # type: ignore[assignment]
                    self._needs_stretcher_reset = True
                elif self._pos >= self._duration_samples and not (
                    loop_valid and self._pos < self._loop_end
                ):
                    self._playing = False
                    break

        np.clip(out, -1.0, 1.0, out=out)
        return out

    def _ensure_stretcher(self, tempo: float, pitch: float) -> rb.RubberBandStretcher:
        if self._stretcher is None:
            pitch_opt = getattr(
                rb.Option, "PITCH_HIGH_CONSISTENCY", rb.Option.PitchHighConsistency
            )
            opts = (
                rb.Option.PROCESS_REALTIME
                | rb.Option.ENGINE_FASTER
                | pitch_opt
                | rb.Option.CHANNELS_TOGETHER
            )
            self._stretcher = rb.RubberBandStretcher(
                self.sr,
                2,
                opts,
                1.0 / tempo,
                2.0 ** (pitch / 12.0),
            )
            self._stretcher.set_max_process_size(4096)
        return self._stretcher

    def _render_count_in(self, out: np.ndarray, frames: int) -> int:
        with self._lock:
            if not self._count_in_active:
                return 0
            start = self._count_in_pos
            end = min(start + frames, self._count_in_total)
            filled = end - start
            gain = max(0.5, self._metronome_gain) if self._metronome_enabled else 0.8
            interval = max(1, self._count_in_interval)

            for beat_idx in range(4):
                beat_pos = beat_idx * interval
                click = self._click_downbeat if beat_idx == 0 else self._click_normal
                c_end = beat_pos + click.shape[0]
                ov_start = max(start, beat_pos)
                ov_end = min(end, c_end)
                if ov_end > ov_start:
                    out[ov_start - start : ov_end - start] += (
                        click[ov_start - beat_pos : ov_end - beat_pos] * gain
                    )

            self._count_in_pos = end
            if self._count_in_pos >= self._count_in_total:
                self._count_in_active = False
            return filled

    def render_output(self, frames: int) -> np.ndarray:
        """Render `frames` stereo output samples, applying count-in and real-time pitch/tempo."""
        out = np.zeros((frames, 2), dtype=np.float32)
        filled = self._render_count_in(out, frames)
        if filled >= frames:
            np.clip(out, -1.0, 1.0, out=out)
            return out

        rem = frames - filled
        with self._lock:
            tempo = self._tempo
            pitch = self._pitch
            need_reset = self._needs_stretcher_reset
            self._needs_stretcher_reset = False

        if abs(tempo - 1.0) < 1e-6 and abs(pitch) < 1e-6:
            if self._stretcher is not None and self._stretcher_used:
                self._stretcher.reset()
                self._stretcher_used = False
            out[filled:] = self.render_block(rem)
            np.clip(out, -1.0, 1.0, out=out)
            return out

        stretcher = self._ensure_stretcher(tempo, pitch)
        if need_reset:
            stretcher.reset()
        stretcher.time_ratio = 1.0 / tempo
        stretcher.pitch_scale = 2.0 ** (pitch / 12.0)
        self._stretcher_used = True

        while stretcher.available() < rem:
            with self._lock:
                has_more = (
                    self._duration_samples > 0
                    and (
                        self._has_valid_loop_locked()
                        and self._pos < self._loop_end  # type: ignore[operator]
                        or self._pos < self._duration_samples
                    )
                )
            if not has_more:
                break
            req = stretcher.get_samples_required()
            need = max(512, min(4096, req if req > 0 else 1024))
            src_block = self.render_block(need)
            rb_in = np.ascontiguousarray(rb.reorder_to_rb(src_block, 0), dtype=rb.DType)
            stretcher.process(rb_in, final=False)

        avail = stretcher.available()
        take = min(rem, avail)
        if take > 0:
            rb_out = stretcher.retrieve(take)
            part = np.ascontiguousarray(rb.reorder_from_rb(rb_out, [None, -1]), dtype=np.float32)
            out[filled : filled + take] = part

        np.clip(out, -1.0, 1.0, out=out)
        return out

    def mixdown(self) -> np.ndarray:
        """Render the entire source mixdown (without metronome or count-in)."""
        with self._lock:
            total = self._duration_samples
            if total == 0:
                return np.zeros((0, 2), dtype=np.float32)
            out = np.zeros((total, 2), dtype=np.float32)
            for arr, gain, ch_mode in self._active_stems_locked():
                length = min(total, arr.shape[0])
                chunk = _apply_channel_mode(arr[:length], ch_mode)
                out[:length] += chunk * gain
        np.clip(out, -1.0, 1.0, out=out)
        return out

    def _audio_callback(self, outdata: np.ndarray, frames: int, time_info, status) -> None:
        with self._lock:
            is_playing = self._playing
        if not is_playing:
            outdata.fill(0.0)
            return
        outdata[:] = self.render_output(frames)

    def _ensure_stream(self) -> None:
        if self._stream is not None:
            return
        try:
            self._stream = sd.OutputStream(
                samplerate=self.sr,
                channels=2,
                dtype="float32",
                blocksize=self.blocksize,
                latency="high",
                callback=self._audio_callback,
            )
            self._stream.start()
        except Exception as exc:
            self._stream = None
            raise AudioDeviceError(str(exc)) from exc

    def play(self, count_in: bool = False) -> None:
        with self._lock:
            if self._duration_samples == 0:
                return
            if self._pos >= self._duration_samples:
                self._pos = 0
            if count_in:
                interval_sec = (
                    60.0 / (self._bpm * self._tempo)
                    if (self._bpm is not None and self._bpm > 0)
                    else 0.5
                )
                interval = max(1, int(round(interval_sec * self.sr)))
                self._count_in_interval = interval
                self._count_in_total = 4 * interval
                self._count_in_pos = 0
                self._count_in_active = True
            else:
                self._count_in_active = False
        self._ensure_stream()
        with self._lock:
            self._playing = True

    def pause(self) -> None:
        with self._lock:
            self._playing = False
            self._count_in_active = False

    def stop(self) -> None:
        with self._lock:
            self._playing = False
            self._count_in_active = False
            self._pos = 0
            self._active_clicks.clear()
            self._needs_stretcher_reset = True

    def seek(self, sec: float) -> None:
        with self._lock:
            if self._duration_samples == 0:
                self._pos = 0
                return
            sample = int(round(sec * self.sr))
            self._pos = max(0, min(self._duration_samples, sample))
            self._active_clicks.clear()
            self._needs_stretcher_reset = True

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
