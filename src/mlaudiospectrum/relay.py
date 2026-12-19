"""Accept local matelight-pixel frames without starting a second wall sender."""

import math
import socket

from .display import BLACK


class PixelFeed:
    def __init__(self, port):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.socket.bind(("127.0.0.1", port))
            self.socket.setblocking(False)
        except Exception:
            self.socket.close()
            raise
        self.frame = BLACK
        self.last = -math.inf

    def read(self, now):
        for _ in range(64):
            try:
                frame, _ = self.socket.recvfrom(65535)
            except BlockingIOError:
                break
            if len(frame) == len(BLACK) and frame[-4:] == bytes(4):
                self.frame = frame
                self.last = now
        return self.frame if now - self.last <= 1 else None

    def close(self):
        self.socket.close()
