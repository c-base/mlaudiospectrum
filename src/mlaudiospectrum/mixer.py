"""Behringer X32 RTA. Original subscription by coon and uk, c-base e.V. (2019)."""

import logging
import socket
import struct

import numpy as np

from .display import WIDTH

SUBSCRIBE = b"/batchsubscribe\0,ssiii\0\0meters/15\0\0\0/meters/15\0\0" + struct.pack(
    ">iii", 16, 16, 1
)
ADDRESSES = (b"meters/15\0\0\0", b"/meters/15\0\0")
# Zero-based bin i goes to floor(i * 40 / 100). Keep every peak.
STARTS = (np.arange(WIDTH) * 100 + WIDTH - 1) // WIDTH


def decode(packet):
    """Validate the OSC blob and unpack 50 words containing 100 little-endian shorts."""
    if (
        len(packet) != 224
        or packet[:12] not in ADDRESSES
        or packet[12:16] != b",b\0\0"
        or struct.unpack_from(">I", packet, 16)[0] != 204
        or struct.unpack_from("<I", packet, 20)[0] != 50
    ):
        raise ValueError("unexpected /meters/15 reply")
    db = np.frombuffer(packet, dtype="<i2", offset=24) / 256.0
    if np.any(db > 0):
        raise ValueError("RTA level outside -128..0 dB")
    return np.maximum.reduceat(db, STARTS)


class Mixer:
    def __init__(self, host, port, listen_port):
        self.address = (socket.gethostbyname(host), port)
        self.renew_at = 0
        self.invalid = 0
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.socket.bind(("", listen_port))
            self.socket.setblocking(False)
        except Exception:
            self.socket.close()
            raise

    def read(self, now):
        # The display clock keeps renewing even when the mixer falls silent.
        if now >= self.renew_at:
            self.renew_at = now + 5
            try:
                self.socket.sendto(SUBSCRIBE, self.address)
            except OSError as exc:
                logging.getLogger(__name__).warning(
                    "X32 subscription failed, retrying in 5 s: %s", exc
                )
        latest = None
        for _ in range(64):
            try:
                data, peer = self.socket.recvfrom(4096)
            except (BlockingIOError, ConnectionResetError, ConnectionRefusedError):
                break
            if peer != self.address:
                self.invalid += 1
                continue
            try:
                latest = decode(data)
            except ValueError:
                self.invalid += 1
        return latest

    def close(self):
        self.socket.close()
