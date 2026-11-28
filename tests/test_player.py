import numpy as np

from bts.player import MixerEngine


def _make_stems(n: int = 100):
    return {
        "vocals": np.full((n, 2), 0.4, dtype=np.float32),
        "drums": np.full((n, 2), 0.3, dtype=np.float32),
        "bass": np.full((n, 2), 0.5, dtype=np.float32),
    }


def test_render_block_gain_mute_solo_clip_and_padding():
    engine = MixerEngine(sr=100, blocksize=10)
    engine.set_stems(_make_stems(15))

    b1 = engine.render_block(10)
    assert b1.shape == (10, 2)
    assert np.allclose(b1, 1.0)

    b2 = engine.render_block(10)
    assert b2.shape == (10, 2)
    assert np.allclose(b2[:5], 1.0)
    assert np.allclose(b2[5:], 0.0)

    engine.seek(0.0)
    assert engine.position_sec == 0.0
    engine.set_mute("vocals", True)
    engine.set_gain("bass", 0.5)
    b3 = engine.render_block(5)
    assert np.allclose(b3, 0.55, atol=1e-6)

    engine.set_solo("vocals", True)
    engine.set_solo("drums", True)
    b4 = engine.render_block(5)
    assert np.allclose(b4, 0.3, atol=1e-6)

    full = engine.mixdown()
    assert full.shape == (15, 2)
    assert np.allclose(full, 0.3, atol=1e-6)


def test_seek_and_relative_position_on_swap():
    engine = MixerEngine(sr=100, blocksize=10)
    engine.set_stems(_make_stems(200))
    engine.seek(1.0)
    assert abs(engine.position_sec - 1.0) < 1e-6

    engine.set_stems(_make_stems(100), preserve_relative_pos=True, reset_mixer=False)
    assert abs(engine.position_sec - 0.5) < 1e-6


def test_ab_loop_wraps_within_block():
    sr = 100
    ramp = np.arange(40, dtype=np.float32) / 100.0
    stems = {"vocals": np.stack([ramp, ramp], axis=-1)}
    engine = MixerEngine(sr=sr, blocksize=10)
    engine.set_stems(stems)

    # Loop from sample 10 to sample 20 (0.10s to 0.20s)
    engine.set_loop(10 / sr, 20 / sr)
    engine.set_loop_enabled(True)
    engine.seek(10 / sr)

    block = engine.render_block(25)
    expected = np.concatenate([ramp[10:20], ramp[10:20], ramp[10:15]])
    assert np.allclose(block[:, 0], expected, atol=1e-6)


def test_metronome_clicks_at_beats_and_absent_from_mixdown():
    sr = 44100
    n = sr * 2
    engine = MixerEngine(sr=sr, blocksize=2048)
    engine.set_stems({"vocals": np.zeros((n, 2), dtype=np.float32)})
    beats = np.array([1000, 23050], dtype=np.int64)
    engine.set_beats(beats, downbeat_every=4, bpm=120.0)
    engine.set_metronome(True, gain=1.0)

    block = engine.render_block(sr)
    # Peak near beat 0 and beat 1
    assert np.max(np.abs(block[1000:1200])) > 0.3
    assert np.max(np.abs(block[23050:23250])) > 0.3
    # Silence before beat 0
    assert np.max(np.abs(block[:990])) == 0.0

    # Mixdown must NOT include metronome
    mix = engine.mixdown()
    assert np.max(np.abs(mix)) == 0.0


def test_realtime_tempo_and_pitch_render_output():
    sr = 44100
    n = sr * 6
    t = np.linspace(0, 6.0, n, endpoint=False, dtype=np.float32)
    tone = 0.3 * np.sin(2.0 * np.pi * 440.0 * t).astype(np.float32)
    stems = {"vocals": np.stack([tone, tone], axis=-1)}

    engine = MixerEngine(sr=sr, blocksize=2048)
    engine.set_stems(stems)
    engine.set_tempo(2.0)

    # Warm-up
    _ = engine.render_output(2048)
    pos_after_warmup = engine.position_samples

    # Render 2 seconds of output at tempo 2.0 -> source should advance ~4 seconds
    rendered = 0
    while rendered < sr * 2:
        out = engine.render_output(2048)
        assert out.shape == (2048, 2)
        rendered += 2048
    advanced = engine.position_samples - pos_after_warmup
    expected = rendered * 2.0
    assert abs(advanced - expected) <= expected * 0.15

    # Pitch +3 semitones at tempo 1.0 -> source advances ~output frames
    engine2 = MixerEngine(sr=sr, blocksize=2048)
    engine2.set_stems(stems)
    engine2.set_tempo(1.0)
    engine2.set_pitch(3.0)
    _ = engine2.render_output(2048)
    pos2 = engine2.position_samples
    rendered2 = 0
    while rendered2 < sr:
        out = engine2.render_output(2048)
        assert out.shape == (2048, 2)
        rendered2 += 2048
    adv2 = engine2.position_samples - pos2
    assert abs(adv2 - rendered2) <= rendered2 * 0.15


def test_count_in_emits_4_clicks_before_source_advances():
    sr = 44100
    n = sr * 3
    stems = {"vocals": np.full((n, 2), 0.25, dtype=np.float32)}
    engine = MixerEngine(sr=sr, blocksize=2048)
    engine.set_stems(stems)
    # Unknown BPM -> 0.5s per beat = 22050 samples per beat
    beat_len = sr // 2
    with engine._lock:
        engine._count_in_interval = beat_len
        engine._count_in_total = 4 * beat_len
        engine._count_in_pos = 0
        engine._count_in_active = True

    # First 4 beats should NOT advance source position
    blocks = [engine.render_output(beat_len) for _ in range(4)]
    assert engine.position_samples == 0
    for b in blocks:
        assert np.max(np.abs(b[:200])) > 0.2

    # Next block starts source audio (0.25)
    after = engine.render_output(1024)
    assert engine.position_samples == 1024
    assert np.allclose(after, 0.25, atol=1e-6)


def test_channel_modes_left_right_mid_side():
    sr = 100
    n = 8
    stereo = np.tile(np.array([[0.8, 0.2]], dtype=np.float32), (n, 1))
    engine = MixerEngine(sr=sr, blocksize=4)
    engine.set_stems({"guitar": stereo})

    # stereo
    assert np.allclose(engine.mixdown(), [[0.8, 0.2]] * n, atol=1e-6)

    # left -> [0.8, 0.8]
    engine.set_channel_mode("guitar", "left")
    assert np.allclose(engine.mixdown(), [[0.8, 0.8]] * n, atol=1e-6)
    engine.seek(0.0)
    assert np.allclose(engine.render_block(4), [[0.8, 0.8]] * 4, atol=1e-6)

    # right -> [0.2, 0.2]
    engine.set_channel_mode("guitar", "right")
    assert np.allclose(engine.mixdown(), [[0.2, 0.2]] * n, atol=1e-6)

    # mid -> 0.5*(0.8+0.2) = 0.5 -> [0.5, 0.5]
    engine.set_channel_mode("guitar", "mid")
    assert np.allclose(engine.mixdown(), [[0.5, 0.5]] * n, atol=1e-6)

    # side -> 0.5*(0.8-0.2) = 0.3 -> [0.3, -0.3]
    engine.set_channel_mode("guitar", "side")
    assert np.allclose(engine.mixdown(), [[0.3, -0.3]] * n, atol=1e-6)
