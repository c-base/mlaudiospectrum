#!/usr/bin/env python3
"""Run the microphone analyzer from a source checkout."""

from pathlib import Path

if __name__ == "__main__":
    from src.mlaudiospectrum.cli import main

    raise SystemExit(main(default_source="mic" if __spec__ is None else "demo"))
else:
    # Keep submodules importable when this checkout precedes site-packages.
    __path__ = [str(Path(__file__).parent / "src" / "mlaudiospectrum")]
