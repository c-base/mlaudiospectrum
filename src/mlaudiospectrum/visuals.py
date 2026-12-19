"""Time-based spectrum rendering for the 40 by 16 wall."""

import math

import numpy as np

from .display import CLASSIC, HEIGHT, WIDTH, levels, render

MODES = ("classic", "mirror", "waterfall", "beat")


def gradient(*colors):
    anchors = np.linspace(0, 1, len(colors))
    y = np.linspace(1, 0, HEIGHT)
    return np.column_stack(
        [np.interp(y, anchors, channel) for channel in zip(*colors)]
    ).astype(np.uint8)


PALETTES = {
    "classic": CLASSIC,
    "ocean": gradient((8, 32, 132), (0, 220, 230), (205, 255, 215)),
    "ember": gradient((122, 8, 65), (255, 55, 10), (255, 235, 115)),
    "violet": gradient((47, 30, 190), (206, 44, 224), (255, 195, 220)),
}


class Visualizer:
    def __init__(self, args):
        self.args = args
        self.last = None
        self.received = -math.inf
        self.db = np.full(WIDTH, -160.0)
        self.values = np.zeros(WIDTH)
        self.peaks = np.zeros(WIDTH)
        self.hold_until = np.zeros(WIDTH)
        self.history = np.zeros((HEIGHT, WIDTH))
        self.row_at = None
        self.bass = 0.0
        self.pulse = 0.0
        self.trim = 0.0
        self.noise = []
        self.calibration_start = None

    def calibrating(self, now):
        """Collect quiet-room peaks only when a source is delivering samples."""
        if not self.args.calibrate:
            return False
        if self.calibration_start is None:
            self.calibration_start = now
        self.noise.append(float(self.db.max()))
        if now - self.calibration_start < self.args.calibrate:
            return True
        self.args.floor = float(
            np.clip(np.percentile(self.noise, 95) + self.args.gain + 4, -90, -12)
        )
        print(f"Calibrated floor: {self.args.floor:.1f} dB")
        self.args.calibrate = 0
        self.noise.clear()
        return False

    def update(self, bands, now):
        dt = 1 / self.args.fps if self.last is None else max(0, now - self.last)
        self.last = now
        if bands is not None:
            self.received = now
            self.db = bands
        stale = now - self.received > 0.3
        target = np.zeros(WIDTH)
        if not stale and not (
            self.args.calibrate and (bands is None or self.calibrating(now))
        ):
            db = self.db + self.args.gain
            if self.args.auto_gain:
                peak = float(db.max())
                if peak > self.args.floor + 6:
                    wanted = np.clip(-6 - peak, -18, 18)
                    tau = 0.12 if wanted < self.trim else 3.0
                    self.trim += (wanted - self.trim) * (1 - math.exp(-dt / tau))
                # Do not raise the calibrated noise floor during quiet passages.
                db = np.where(db > self.args.floor, db + self.trim, self.args.floor)
            else:
                self.trim = 0.0
            target = levels(db, self.args.floor, 0)
        if self.args.mode == "mirror":
            half = target.reshape(-1, 2).max(axis=1)
            target = np.r_[half[::-1], half]
        bass = target[:8].max()
        self.pulse = max(
            self.pulse * math.exp(-dt / 0.17),
            min(1.0, max(0.0, (bass - self.bass) * 2)),
        )
        self.bass += (bass - self.bass) * (1 - math.exp(-dt / 0.08))
        tau = np.where(target > self.values, 0.020, 0.220)
        self.values += (target - self.values) * (1 - np.exp(-dt / tau))

        rising = self.values >= self.peaks
        self.hold_until[rising] = now + 0.35
        falling_time = np.clip(now - self.hold_until, 0, dt)
        self.peaks = np.maximum(self.values, self.peaks - falling_time * 0.8)

    def waterfall(self, now, palette):
        # Keep a 1.6 second trail at 10 rows/s, independent of output rate.
        if self.row_at is None:
            self.row_at = now
        steps = int((now - self.row_at) * 10 + 1e-8)
        if steps:
            self.row_at += steps / 10
            count = min(HEIGHT, steps)
            self.history = np.roll(self.history, -count, axis=0)
            self.history[-count:] = self.values
        self.history[-1] = np.maximum(self.history[-1], self.values)
        intensity = self.history[..., None]
        rgb = palette[np.rint((1 - self.history) * (HEIGHT - 1)).astype(int)]
        return np.rint(rgb * intensity).astype(np.uint8).tobytes() + bytes(4)

    def frame(self, bands, now):
        self.update(bands, now)
        palette = PALETTES[self.args.palette]
        if self.args.mode == "waterfall":
            return self.waterfall(now, palette)
        if self.args.mode == "beat":
            # Flash the existing bars toward white on rising bass transients.
            palette = np.rint(palette + (255 - palette) * self.pulse * 0.8).astype(
                np.uint8
            )
        return render(self.values, palette, self.peaks if self.args.peaks else None)
