import socket

import numpy as np
import pytest

from mlaudiospectrum.cli import main
from mlaudiospectrum.display import BLACK, CLASSIC, levels, render


def test_frame():
    assert render(np.zeros(40)) == BLACK == bytes(1924)
    heights = np.array([16, 15, 1, 0, -1] + [0] * 34 + [17])
    frame = render(heights / 16)
    assert frame[-4:] == bytes(4)
    rgb = np.frombuffer(frame[:-4], np.uint8).reshape((16, 40, 3))
    assert np.array_equal(rgb[:, 0], CLASSIC)
    assert np.array_equal(rgb[:, -1], CLASSIC)
    assert np.array_equal(rgb.any(axis=2).sum(axis=0), np.clip(heights, 0, 16))


def test_gain_and_floor():
    assert levels([-40] * 40, -60, 10)[0] == 0.5
    assert not levels([np.nan] * 40, -60, 0).any()
    with pytest.raises(ValueError):
        levels([0] * 41, -60, 0)


def test_loopback_demo_and_shutdown():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(1)
        assert main(["--frames", "2", "--port", str(receiver.getsockname()[1])]) == 0
        data = [receiver.recvfrom(4096) for _ in range(3)]
        assert len({addr for _, addr in data}) == 1
        assert all(len(frame) == 1924 and frame != BLACK for frame, _ in data[:2])
        assert data[-1][0] == BLACK


def test_dry_run(monkeypatch):
    monkeypatch.setattr(
        socket, "socket", lambda *args: pytest.fail("unexpected socket")
    )
    assert main(["--dry-run", "--frames", "1"]) == 0
