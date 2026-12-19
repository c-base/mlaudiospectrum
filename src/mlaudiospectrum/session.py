"""Keep visual state and switch inputs on the display thread."""

from argparse import Namespace

from .audio import Demo, Microphone, sounddevice
from .display import BLACK
from .mixer import Mixer
from .visuals import Visualizer


def open_source(args):
    if args.source == "pixel":
        return None
    if args.source == "x32":
        return Mixer(args.mixer, args.mixer_port, args.listen_port)
    if args.source == "mic":
        device = args.device
        if device and device.isdecimal():
            device = int(device)
        sd = sounddevice()
        try:
            return Microphone(device, args.rate, args.fft_size)
        except sd.PortAudioError as exc:
            raise RuntimeError(f"Cannot open microphone: {exc}") from exc
    return Demo()


class Session:
    def __init__(self, args):
        self.args = args
        self.source = open_source(args)
        self.visual = Visualizer(args)
        self.error = ""
        self.status = "Starting"
        self.defaults = (args.gain, args.floor, args.auto_gain)
        self.trims = {}

    def apply(self, edits):
        if not edits:
            return
        args = self.args
        new = edits.get("source", args.source)
        if new != args.source:
            try:
                replacement = open_source(Namespace(**{**vars(args), "source": new}))
            except (OSError, ValueError, RuntimeError) as exc:
                self.error = str(exc)
                return
            self.close()
            self.trims[args.source] = (args.gain, args.floor, args.auto_gain)
            args.gain, args.floor, args.auto_gain = self.trims.get(new, self.defaults)
            args.calibrate = 0
            self.source = replacement
            self.error = ""
        reset = new != args.source or edits.get("mode", args.mode) != args.mode
        vars(args).update(edits)
        if reset:
            self.visual = Visualizer(args)

    def tick(self, now, background):
        if self.source is None:
            self.status = (
                "Pixel feed" if background is not None else "Waiting for pixels"
            )
            return background if background is not None else BLACK
        frame = self.visual.frame(self.source.read(now), now)
        if now - self.visual.received > 0.3:
            if background is not None:
                self.status = "Pixel fallback"
                return background
            self.status = "Waiting for input"
        elif self.args.calibrate:
            self.status = "Calibrating"
        else:
            self.status = "Live"
        return frame

    def close(self):
        if self.source is not None:
            self.source.close()
