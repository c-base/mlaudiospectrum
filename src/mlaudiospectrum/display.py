"""40 by 16 RGB frames. Original palette by coon and uk, c-base e.V. (2014, 2019)."""

import socket

import numpy as np

WIDTH, HEIGHT = 40, 16
BLACK = bytes(WIDTH * HEIGHT * 3 + 4)
CLASSIC = np.array(
    [(255, 0, 0)] * 4
    + [(255, 64, 15)]
    + [(255, 127, 36)] * 3
    + [(255, 200, 0)]
    + [(255, 255, 0)] * 3
    + [(192, 255, 0)]
    + [(0, 255, 0)] * 3,
    dtype=np.uint8,
)


def levels(db, floor, gain):
    """Map calibrated dB to 40 normalized heights."""
    db = np.asarray(db, dtype=float)
    if db.shape != (WIDTH,):
        raise ValueError("expected 40 bands")
    return np.clip((np.nan_to_num(db, nan=-np.inf) + gain - floor) / -floor, 0, 1)


def render(values, palette=CLASSIC, peaks=None):
    heights = np.rint(np.clip(values, 0, 1) * HEIGHT)
    lit = np.arange(HEIGHT, 0, -1)[:, None] <= heights
    rgb = lit[:, :, None] * palette[:, None, :]
    if peaks is not None:
        dots = np.rint(np.clip(peaks, 0, 1) * HEIGHT).astype(int)
        columns = np.flatnonzero(dots > heights)
        rgb[HEIGHT - dots[columns], columns] = 255
    return rgb.tobytes() + bytes(4)


class Output:
    """Resolve the destination once and reuse the UDP socket."""

    def __init__(self, host, port):
        self.address = (socket.gethostbyname(host), port)
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, frame):
        if len(frame) != len(BLACK):
            raise ValueError("invalid Mate-Light frame size")
        self.socket.sendto(frame, self.address)

    def close(self):
        self.socket.close()
