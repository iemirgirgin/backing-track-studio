import numpy as np
import pytest
import torch

from bts.separator import Separator


@pytest.mark.slow
@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA required for RoFormer test")
def test_roformer_2stem_cuda():
    sr = 44100
    n = sr * 6
    t = np.linspace(0, 6.0, n, endpoint=False, dtype=np.float32)
    sig = 0.25 * np.sin(2.0 * np.pi * 220.0 * t) + 0.15 * np.sin(2.0 * np.pi * 440.0 * t)
    audio = np.stack([sig, sig * 0.9], axis=-1).astype(np.float32)

    sep = Separator()
    stems = sep.separate(
        audio,
        model_name="roformer_2stem",
        device="cuda",
        quality="fast",
    )

    assert set(stems.keys()) == {"vocals", "instrumental"}
    for arr in stems.values():
        assert arr.shape == (n, 2)
        assert arr.dtype == np.float32
