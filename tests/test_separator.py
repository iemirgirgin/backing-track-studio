import threading

import numpy as np
import pytest

from bts.downloader import Cancelled
from bts.separator import Separator


@pytest.mark.slow
def test_separator_htdemucs_cpu_and_cancel():
    sr = 44100
    n = sr * 4
    t = np.linspace(0, 4.0, n, endpoint=False, dtype=np.float32)
    sig = 0.3 * np.sin(2.0 * np.pi * 220.0 * t).astype(np.float32)
    audio = np.stack([sig, sig * 0.8], axis=-1)

    sep = Separator()
    progress_vals: list[float] = []

    stems = sep.separate(
        audio,
        model_name="htdemucs",
        device="cpu",
        quality="fast",
        progress_cb=lambda frac, _msg: progress_vals.append(frac),
    )

    assert set(stems.keys()) == {"vocals", "drums", "bass", "other"}
    for stem_arr in stems.values():
        assert stem_arr.shape == (n, 2)
        assert stem_arr.dtype == np.float32

    assert progress_vals
    assert progress_vals[-1] >= 0.99

    # Test cancellation
    ev = threading.Event()
    ev.set()
    with pytest.raises(Cancelled):
        sep.separate(audio, model_name="htdemucs", device="cpu", cancel_event=ev)
