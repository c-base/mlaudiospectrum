"""Run one capture source and one display clock."""

import argparse
import logging
import time
from contextlib import ExitStack, closing

from .audio import sounddevice
from .control import Panel
from .display import BLACK, Output
from .relay import PixelFeed
from .session import Session
from .visuals import MODES, PALETTES


def options(default_source, argv):
    parser = argparse.ArgumentParser(description="40x16 Mate-Light audio spectrum")
    parser.add_argument(
        "--source", choices=("demo", "mic", "x32", "pixel"), default=default_source
    )
    parser.add_argument("--host", default="127.0.0.1", help="wall or simulator address")
    parser.add_argument("--port", type=int, default=1337)
    parser.add_argument("--dry-run", action="store_true", help="skip wall output")
    parser.add_argument("--frames", type=int, help="exit after N display ticks")
    parser.add_argument("--fps", type=int, default=20)
    parser.add_argument("--mode", choices=MODES, default="classic")
    parser.add_argument("--palette", choices=PALETTES, default="classic")
    parser.add_argument("--peaks", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument(
        "--auto-gain", action="store_true", help="adapt gain above the noise floor"
    )
    parser.add_argument(
        "--calibrate",
        type=float,
        default=0,
        metavar="SECONDS",
        help="measure quiet input at startup",
    )
    parser.add_argument("--gain", type=float, default=0, help="input trim in dB")
    parser.add_argument("--floor", type=float, default=-60, help="display floor in dB")
    parser.add_argument("--device", help="microphone index or name")
    parser.add_argument("--list-devices", action="store_true")
    parser.add_argument("--rate", type=int, default=48000)
    parser.add_argument(
        "--fft-size", type=int, choices=(2048, 4096, 8192), default=4096
    )
    parser.add_argument("--mixer", help="X32 hostname or IP")
    parser.add_argument("--mixer-port", type=int, default=10023)
    parser.add_argument("--listen-port", type=int, default=10042)
    parser.add_argument(
        "--control", type=int, metavar="PORT", help="start loopback web controls"
    )
    parser.add_argument(
        "--allow-mic",
        action="store_true",
        help="allow switching to the microphone in web controls",
    )
    parser.add_argument(
        "--pixel-port",
        type=int,
        help="listen on loopback for matelight-pixel fallback frames",
    )
    args = parser.parse_args(argv)
    if args.source == "pixel" and not args.pixel_port:
        parser.error("--source pixel requires --pixel-port PORT")
    if args.pixel_port is not None and args.pixel_port in (args.port, args.listen_port):
        parser.error("pixel input must use a separate UDP port")
    for port in (args.control, args.pixel_port):
        if port is not None and not 1 <= port <= 65535:
            parser.error("ports must be 1..65535")
    if not 0 <= args.calibrate <= 60:
        parser.error("calibration duration must be 0..60 seconds")
    if args.source == "x32" and not args.mixer and not args.list_devices:
        parser.error("--source x32 requires --mixer HOST")
    if not 1 <= args.fps <= 60 or (args.frames is not None and args.frames < 1):
        parser.error("fps must be 1..60 and frames must be positive")
    if not -128 <= args.floor <= -1 or not -60 <= args.gain <= 60:
        parser.error("floor must be -128..-1 dB and gain must be -60..60 dB")
    if not all(1 <= p <= 65535 for p in (args.port, args.mixer_port, args.listen_port)):
        parser.error("ports must be 1..65535")
    return args


def run(args):
    with ExitStack() as stack:
        session = stack.enter_context(closing(Session(args)))
        pixels = (
            stack.enter_context(closing(PixelFeed(args.pixel_port)))
            if args.pixel_port
            else None
        )
        output = (
            None
            if args.dry_run
            else stack.enter_context(closing(Output(args.host, args.port)))
        )
        panel = stack.enter_context(closing(Panel(args))) if args.control else None
        tick = time.monotonic()
        count = 0
        try:
            while args.frames is None or count < args.frames:
                if panel:
                    session.apply(panel.take())
                now = time.monotonic()
                frame = session.tick(now, pixels.read(now) if pixels else None)
                if output:
                    output.send(frame)
                if panel:
                    panel.publish(
                        args, frame, session.status, session.error, session.visual.trim
                    )
                count += 1
                tick += 1 / args.fps
                delay = tick - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                else:
                    tick = time.monotonic()
        finally:
            source = session.source
            if output:
                output.send(BLACK)
            print(
                f"{count} frames, {getattr(source, 'invalid', 0)} rejected packets, "
                f"{getattr(source, 'overflows', 0)} input overflows"
            )


def main(argv=None, default_source="demo"):
    args = options(default_source, argv)
    try:
        if args.list_devices:
            print(sounddevice().query_devices())
        else:
            run(args)
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        logging.getLogger(__name__).error("%s", exc)
        return 1
    return 0
