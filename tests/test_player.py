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

    # Normal sum: 0.4 + 0.3 + 0.5 = 1.2 -> clipped to 1.0
    b1 = engine.render_block(10)
    assert b1.shape == (10, 2)
    assert np.allclose(b1, 1.0)

    # Zero-padded tail (5 remaining + 5 zeros)
    b2 = engine.render_block(10)
    assert b2.shape == (10, 2)
    assert np.allclose(b2[:5], 1.0)
    assert np.allclose(b2[5:], 0.0)

    # Seek back to start, test mute
    engine.seek(0.0)
    assert engine.position_sec == 0.0
    engine.set_mute("vocals", True)
    engine.set_gain("bass", 0.5)
    # Expected: drums(0.3) + bass(0.5*0.5=0.25) = 0.55
    b3 = engine.render_block(5)
    assert np.allclose(b3, 0.55, atol=1e-6)

    # Test solo: solo vocals (which is muted -> muted wins!), and solo drums
    engine.set_solo("vocals", True)
    engine.set_solo("drums", True)
    b4 = engine.render_block(5)
    assert np.allclose(b4, 0.3, atol=1e-6)

    # Mixdown respects same rules and doesn't depend on playhead
    full = engine.mixdown()
    assert full.shape == (15, 2)
    assert np.allclose(full, 0.3, atol=1e-6)


def test_seek_and_relative_position_on_swap():
    engine = MixerEngine(sr=100, blocksize=10)
    engine.set_stems(_make_stems(200))  # 2.0 sec
    engine.seek(1.0)
    assert abs(engine.position_sec - 1.0) < 1e-6

    # Swap to half-length stems preserving relative position (50%)
    engine.set_stems(_make_stems(100), preserve_relative_pos=True, reset_mixer=False)
    assert abs(engine.position_sec - 0.5) < 1e-6
