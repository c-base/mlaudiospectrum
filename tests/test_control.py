import http.client
import json
import select
import socket
from contextlib import closing
from unittest.mock import Mock

import numpy as np
import pytest

from mlaudiospectrum import audio
from mlaudiospectrum import session as session_module
from mlaudiospectrum.cli import options
from mlaudiospectrum.control import Panel
from mlaudiospectrum.display import BLACK
from mlaudiospectrum.relay import PixelFeed
from mlaudiospectrum.session import Session


def test_panel():
    args = options("demo", [])
    args.control = 0
    with closing(Panel(args)) as panel:

        def request(path, data=None, origin=None):
            conn = http.client.HTTPConnection(panel.address, timeout=2)
            with closing(conn):
                if data is None:
                    conn.request("GET", path)
                else:
                    conn.request(
                        "POST",
                        path,
                        json.dumps(data),
                        {
                            "Content-Type": "application/json",
                            "Origin": origin or "http://" + panel.address,
                        },
                    )
                response = conn.getresponse()
                return response.status, response.read()

        assert b"<canvas" in request("/")[1]
        assert json.loads(request("/state")[1])["sources"] == ["demo"]
        assert request("/settings", {"mode": "beat"}, "http://example.org")[0] == 403
        for data in [
            {"source": "mic"},
            {"gain": 62},
            {"floor": float("nan")},
            {"mode": "beat", "host": "other"},
            {"auto_gain": 1},
            {"palette": []},
        ]:
            assert request("/settings", data)[0] == 400
        assert panel.take() == {}
        assert request("/settings", {"mode": "beat", "gain": 1})[0] == 204
        assert request("/settings", {"gain": 2})[0] == 204
        assert panel.take() == {"mode": "beat", "gain": 2}
        assert panel.take() == {}


def test_receive_latest_and_expire():
    with (
        closing(PixelFeed(0)) as feed,
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
    ):
        address = feed.socket.getsockname()
        assert feed.read(0) is None
        image = bytes([123]) * 1920 + bytes(4)
        for data in (BLACK, image, image[:-1], image + b"x", image[:-1] + b"x"):
            sender.sendto(data, address)
            assert select.select([feed.socket], [], [], 1)[0]
            current = feed.read(1)
        assert current == image
        assert feed.read(2.1) is None


def test_switch_and_restore():
    args = options("demo", ["--pixel-port", "1444"])
    with closing(Session(args)) as session:
        session.apply({"gain": 7})
        session.apply({"source": "pixel"})
        assert session.tick(0, BLACK) == BLACK
        assert session.status == "Pixel feed"
        assert session.tick(1, None) == BLACK
        assert session.status == "Waiting for pixels"
        session.apply({"source": "demo", "mode": "mirror"})
        assert args.gain == 7
        assert session.tick(2, BLACK) != BLACK


def test_failed_switch_keeps_source(monkeypatch):
    args = options("demo", [])
    with closing(Session(args)) as session:

        def fail(args):
            raise OSError("no device")

        monkeypatch.setattr("mlaudiospectrum.session.open_source", fail)
        session.apply({"source": "mic"})
        assert session.error == "no device"
        assert args.source == "demo"
        assert session.tick(0, None) != BLACK


def test_microphone_switch_captures_between_frames_and_closes(monkeypatch):
    sd = Mock()
    monkeypatch.setattr(audio, "sounddevice", lambda: sd)
    monkeypatch.setattr(session_module, "sounddevice", lambda: sd)
    args = options("demo", ["--allow-mic", "--device", "3"])
    with closing(Session(args)) as session:
        sd.InputStream.assert_not_called()
        session.apply({"source": "mic"})
        stream = sd.InputStream.return_value
        stream.start.assert_called_once()
        config = sd.InputStream.call_args.kwargs
        assert (config["device"], config["blocksize"], config["channels"]) == (
            3,
            960,
            1,
        )
        tone = np.sin(np.arange(960) * (2 * np.pi * 440 / 48000))
        for i in range(8):
            samples = tone if i == 0 else np.zeros(960)
            config["callback"](samples[:, None], 960, None, Mock(input_overflow=False))
        assert session.tick(0, None) != BLACK
        session.apply({"source": "demo"})
        stream.close.assert_called_once()


def test_signal_loss_and_recovery(monkeypatch):
    with closing(Session(options("demo", []))) as session:
        background = bytes([128]) * 1920 + bytes(4)
        read = session.source.read
        assert session.tick(0, background) != background
        monkeypatch.setattr(session.source, "read", lambda now: None)
        assert session.tick(0.1, background) != background
        assert session.tick(0.4, background) == background
        assert session.status == "Pixel fallback"
        monkeypatch.setattr(session.source, "read", read)
        assert session.tick(1, background) != background
        assert session.status == "Live"


@pytest.mark.parametrize(
    "argv", [["--source", "pixel"], ["--pixel-port", "1337"], ["--control", "65536"]]
)
def test_bad_arguments(argv):
    with pytest.raises(SystemExit):
        options("demo", argv)
