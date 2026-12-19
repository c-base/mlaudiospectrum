#!/usr/bin/env python3
"""Run the X32 analyzer from a source checkout."""

if __name__ == "__main__":
    from src.mlaudiospectrum.cli import main

    raise SystemExit(main(default_source="x32"))
