import numpy as np
import pytest

from mlaudiospectrum.audio import Analyzer
from mlaudiospectrum.display import levels


def test_sweep():
    analyzer = Analyzer()
    t = np.arange(4096) / 48000
    positions = []
    for frequency in [55, 195.05, 440, 1000, 3998.48, 15000]:
        bands = analyzer.push(0.5 * np.sin(2 * np.pi * frequency * t))
        positions.append(bands.argmax())
        assert -8 <= bands.max() <= -6 + 0.1
        assert np.count_nonzero(levels(bands, -60, 0)) <= 6
    assert positions == sorted(set(positions))


@pytest.mark.parametrize("rate,size", [(32000, 2048), (44100, 4096), (96000, 4096)])
def test_continuous_capture(rate, size):
    analyzer = Analyzer(rate, size)
    assert np.all(np.diff(analyzer.indices) > 0)
    hop = rate // 50
    block = np.zeros(hop)
    assert np.all(analyzer.push(block) < -100)
    block[20:250] = 0.5
    analyzer.push(block)
    assert analyzer.push(np.zeros(hop)).max() > -60
    assert analyzer.push(np.zeros(size)).max() < -100


def test_reject_empty_bands():
    with pytest.raises(ValueError):
        Analyzer(96000, 2048)
