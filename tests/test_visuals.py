import numpy as np
import pytest

from mlaudiospectrum.cli import options
from mlaudiospectrum.display import BLACK
from mlaudiospectrum.visuals import MODES, PALETTES, Visualizer


def visual(*argv):
    return Visualizer(options("demo", argv))


def rgb(frame):
    return np.frombuffer(frame[:-4], np.uint8).reshape((16, 40, 3))


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("palette", PALETTES)
def test_presets_and_signal_loss(mode, palette):
    v = visual("--mode", mode, "--palette", palette)
    assert v.frame(None, 0) == BLACK
    frame = v.frame(np.full(40, -12), 0.1)
    assert len(frame) == len(BLACK) and frame != BLACK
    assert frame[-4:] == bytes(4)
    for i in range(1, 81):
        frame = v.frame(None, 0.1 + i / 20)
    assert frame == BLACK


def test_mirror():
    v = visual("--mode", "mirror")
    image = rgb(v.frame(np.linspace(-4, -80, 40), 0))
    assert np.array_equal(image, image[:, ::-1])
    assert image[:, 19].any() and not image[:, 0].any()


def test_hold_and_release():
    v = visual()
    v.frame(np.full(40, -6), 0)
    high = v.peaks.copy()
    frame = v.frame(np.full(40, -100), 0.25)
    assert np.array_equal(v.peaks, high)
    assert (rgb(frame) == 255).all(axis=2).any()
    v.frame(None, 0.6)
    assert np.all(v.peaks < high)


def test_same_release_at_two_frame_rates():
    def after(rate):
        v = visual("--fps", str(rate))
        for i in range(1, rate + 1):
            v.frame(np.full(40, -6 if i <= rate / 2 else -100), i / rate)
        return v.values

    np.testing.assert_allclose(after(20), after(60))


def test_waterfall_speed():
    v = visual("--mode", "waterfall")
    v.frame(np.full(40, -6), 0)
    frame = v.frame(None, 0.25)
    assert rgb(frame).any(axis=(1, 2)).sum() == 3


def test_calibration_and_gain():
    v = visual("--calibrate", "1", "--auto-gain")
    assert v.frame(None, 0) == BLACK
    assert v.frame(np.full(40, -55), 2) == BLACK
    assert v.frame(np.full(40, -55), 3) == BLACK
    assert v.args.floor == -51
    for i in range(100):
        v.frame(np.full(40, -35), 4 + i / 20)
    assert 0 < v.trim <= 18
    assert v.frame(np.full(40, -55), 12) == BLACK


def test_transient_tint_decays():
    v = visual("--mode", "beat")
    loud = np.full(40, -3)
    start = rgb(v.frame(loud, 0))
    for i in range(1, 21):
        steady = rgb(v.frame(loud, i / 20))
    assert start[-1, 0, 2] > steady[-1, 0, 2]
