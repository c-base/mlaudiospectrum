"""Rolling mono FFT for the microphone and the synthetic input."""

import threading

import numpy as np

from .display import WIDTH


class Analyzer:
    def __init__(self, rate=48000, size=4096):
        # Even the narrowest bands must contain at least one FFT bin.
        if not 32000 <= rate <= 96000 or rate / size > 25:
            raise ValueError("use 32–96 kHz and an FFT size with <= 25 Hz bin spacing")
        self.rate = rate
        self.window = np.hanning(size)
        self.scale = 2 / self.window.sum()
        self.samples = np.zeros(size)
        self.edges = np.r_[np.arange(30, 230, 25), np.geomspace(230, 16000, WIDTH - 7)]
        self.indices = np.searchsorted(np.fft.rfftfreq(size, 1 / rate), self.edges)

    def push(self, block):
        """Append normalized mono samples and return peak dBFS per band."""
        n = min(len(block), len(self.samples))
        if n:
            self.samples[:-n] = self.samples[n:]
            self.samples[-n:] = block[-n:]
        amplitude = abs(np.fft.rfft(self.samples * self.window)) * self.scale
        peaks = np.maximum.reduceat(amplitude, self.indices)[:-1]
        return 20 * np.log10(np.maximum(peaks, 1e-8))


def sounddevice():
    try:
        import sounddevice as sd
    except (ImportError, OSError) as exc:
        raise RuntimeError(
            "install mlaudiospectrum[mic] and PortAudio for microphone input"
        ) from exc
    return sd


class Microphone:
    """Collect every hop, retaining short peaks between display frames."""

    def __init__(self, device, rate, size):
        self.analyzer = Analyzer(rate, size)
        self.lock = threading.Lock()
        self.pending = None
        self.overflows = 0
        self.stream = sounddevice().InputStream(
            device=device,
            channels=1,
            samplerate=rate,
            dtype="float32",
            blocksize=round(rate * 0.02),
            callback=self.capture,
        )
        try:
            self.stream.start()
        except Exception:
            self.stream.close()
            raise

    def capture(self, data, frames, timing, status):
        if status.input_overflow:
            self.overflows += 1
        bands = self.analyzer.push(data[:, 0])
        with self.lock:
            self.pending = (
                bands if self.pending is None else np.maximum(self.pending, bands)
            )

    def read(self, now):
        with self.lock:
            result, self.pending = self.pending, None
        return result

    def close(self):
        self.stream.close()


class Demo:
    """Generate silent test input without opening audio devices."""

    def __init__(self):
        self.analyzer = Analyzer()

    def read(self, now):
        t = now + np.arange(-4096, 0) / 48000
        # A kick, a moving lead, and a short high-frequency pulse.
        block = (
            0.55 * np.sin(2 * np.pi * 65 * t) * np.exp(-10 * (t % 0.5))
            + 0.12 * np.sin(2 * np.pi * (440 * t + 170 * np.sin(t)))
            + 0.08 * np.sin(2 * np.pi * 7500 * t) * np.exp(-24 * (t % 0.25))
        )
        return self.analyzer.push(block)

    def close(self):
        pass
