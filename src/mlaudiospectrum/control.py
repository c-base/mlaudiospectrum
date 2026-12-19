"""Opt-in loopback control panel. Only the display thread touches the hardware."""

import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .display import BLACK
from .visuals import MODES, PALETTES

FIELDS = ("source", "mode", "palette", "floor", "gain", "peaks", "auto_gain")


class Panel:
    def __init__(self, args):
        self.sources = ["demo"]
        if args.allow_mic or args.source == "mic":
            self.sources.append("mic")
        if args.mixer:
            self.sources.append("x32")
        if args.pixel_port:
            self.sources.append("pixel")
        self.lock = threading.Lock()
        self.pending = {}
        self.publish(args, BLACK, "Starting", "", 0)
        self.html = Path(__file__).with_name("control.html").read_bytes()
        self.server = ThreadingHTTPServer(("127.0.0.1", args.control), Handler)
        self.server.panel = self
        self.address = "127.0.0.1:" + str(self.server.server_port)
        self.thread = threading.Thread(
            target=self.server.serve_forever, args=(0.1,), daemon=True
        )
        self.thread.start()
        print(f"Live controls: http://{self.address}/", flush=True)

    def publish(self, args, frame, status, error, trim):
        self.snapshot = json.dumps(
            {
                **{name: getattr(args, name) for name in FIELDS},
                "sources": self.sources,
                "status": status,
                "error": error,
                "trim": round(float(trim), 1),
                "fps": args.fps,
                "dry": args.dry_run,
                "rgb": base64.b64encode(frame[:1920]).decode("ascii"),
            }
        ).encode()

    def submit(self, edits):
        # Coalesce slider changes. Reject the entire request if any field is invalid.
        if not isinstance(edits, dict) or not edits or edits.keys() - set(FIELDS):
            raise ValueError
        for key, value in edits.items():
            if key in ("auto_gain", "peaks"):
                if not isinstance(value, bool):
                    raise ValueError
            elif key in ("gain", "floor"):
                lo, hi = (-60, 60) if key == "gain" else (-128, -1)
                if type(value) not in (int, float) or not lo <= value <= hi:
                    raise ValueError
            else:
                choices = {"source": self.sources, "mode": MODES, "palette": PALETTES}
                if not isinstance(value, str) or value not in choices[key]:
                    raise ValueError
        with self.lock:
            self.pending.update(edits)

    def take(self):
        with self.lock:
            edits, self.pending = self.pending, {}
        return edits

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(3)

    def log_message(self, fmt, *args):
        pass

    def send_data(self, code, data=b"", mime="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'",
        )
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        panel = self.server.panel
        if self.headers.get("Host") != panel.address:
            self.send_data(403)
        elif self.path == "/":
            self.send_data(200, panel.html, "text/html; charset=utf-8")
        elif self.path == "/state":
            self.send_data(200, panel.snapshot)
        else:
            self.send_data(404)

    def do_POST(self):
        panel = self.server.panel
        if (
            self.path != "/settings"
            or self.headers.get("Host") != panel.address
            or self.headers.get("Origin") != "http://" + panel.address
            or self.headers.get_content_type() != "application/json"
        ):
            self.send_data(403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024:
                raise ValueError
            panel.submit(json.loads(self.rfile.read(size)))
        except (ValueError, RecursionError):
            self.send_data(400)
            return
        self.send_data(204)
