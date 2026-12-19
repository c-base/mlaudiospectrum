import select
import socket
import struct

import numpy as np
import pytest

from mlaudiospectrum.display import levels
from mlaudiospectrum.mixer import SUBSCRIBE, Mixer, decode


def packet(values):
    return (
        b"meters/15\0\0\0,b\0\0"
        + struct.pack(">I", 204)
        + struct.pack("<I", 50)
        + struct.pack("<100h", *(int(v * 256) for v in values))
    )


def test_all_bands_are_visible():
    for i in range(100):
        db = decode(packet(np.where(np.arange(100) == i, -31.75, -128)))
        assert np.flatnonzero(db > -128).tolist() == [i * 40 // 100]
        assert db.max() == -31.75


def test_clipping_is_bright():
    values = [-128, -64, -31.75, -6, -1, 0]
    heights = [levels(decode(packet([db] * 100)), -60, 0)[0] for db in values]
    assert heights == sorted(heights)
    assert heights[0] == 0 and heights[-1] == 1


def test_reject_invalid_packets():
    good = packet([-30] * 100)
    for i in [0, 12, 16, 20]:
        with pytest.raises(ValueError):
            decode(good[:i] + b"!" + good[i + 1 :])
    for bad in (b"", good[:-1], good + b"x", packet([1] * 100)):
        with pytest.raises(ValueError):
            decode(bad)


def test_renew_after_silence_and_resume():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
        peer.bind(("127.0.0.1", 0))
        peer.settimeout(1)
        mixer = Mixer(*peer.getsockname(), 0)
        try:
            for now in [0, 5, 10, 15]:
                assert mixer.read(now) is None
                data, address = peer.recvfrom(1024)
                assert data == SUBSCRIBE
            peer.sendto(b"bad", address)
            peer.sendto(packet([-30] * 100), address)

            assert select.select([mixer.socket], [], [], 1)[0]
            result = mixer.read(16)
            if result is None:
                assert select.select([mixer.socket], [], [], 1)[0]
                result = mixer.read(16.1)
            assert np.all(result == -30)
            assert mixer.invalid == 1
        finally:
            mixer.close()
