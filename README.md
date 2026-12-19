# mlaudiospectrum

Display live audio on a 40 × 16 Mate-Light from a microphone or Behringer X32 Rack. The default demo synthesizes input without playing sound. Output goes to **127.0.0.1 UDP 1337** until you select a wall.

## Quick start

Use Python 3.10+ in a virtual environment. From this checkout run

```sh
python -m pip install -e ".[mic,test]"
mlaudiospectrum --dry-run --frames 40
mlaudiospectrum --source demo
```

For demo and mixer use alone, install with `python -m pip install .`. Microphone capture uses sounddevice and PortAudio. On Linux you may need your distribution's PortAudio runtime. For a local preview, start `python tools/simulator.py --port 1337` from a matelight-pixel checkout with the simulator. Ctrl+C sends a blank frame and closes the stream.

## Select a source

```sh
mlaudiospectrum --list-devices
mlaudiospectrum --source mic --device 2 --rate 48000 --gain 6 --floor -60
mlaudiospectrum --source x32 --mixer x32rack --host matelight --fps 20
```

* `python mlaudiospectrum.py` and `python x32.py --mixer x32rack` are source-checkout shortcuts. The old hard-coded venue hosts are gone. Set `--host` and `--port` explicitly when deploying. Only one sender should drive the wall.
* Microphone capture opens mono input only. A 20 ms hop updates a 4,096-sample Hann window. Peak dBFS is pooled in eight 25 Hz bands between 30 and 230 Hz and 32 geometric bands up to 16 kHz. Short peaks survive between display ticks. Use a device-supported rate from 32 to 96 kHz. Try `--fft-size 2048` at 48 kHz for shorter history or 8192 for finer frequency resolution.
* X32 uses the original batch subscription to meter 15. Defaults are UDP 10023 on the mixer and 10042 locally. Change them with `--mixer-port` and `--listen-port`. The client renews every five seconds, rejects unexpected senders and malformed blobs, and pools all 100 bands into 40 columns by peak. The [X32 OSC protocol reference](https://tostibroeders.nl/wp-content/uploads/2020/02/X32-OSC.pdf#page=20) describes the signed, little-endian RTA levels. Mixer band centers differ from the microphone scale.
* Start with the room quiet. Raise `--floor` until background noise disappears. Adjust `--gain` during the loudest passage so the highest bars just reach red. Both settings use dB. `--dry-run` suppresses wall output only. Selecting X32 still contacts that mixer.
* Each frame is 1,920 row-major RGB bytes, top left first, then four zero bytes. One socket is reused. Set `--fps` between 1 and 60, default 20.

## Visual presets

Try `mlaudiospectrum --mode mirror --palette ocean` or combine these options with either live input.

| Mode | Motion |
|---|---|
| classic | 40 bars with a 20 ms rise, 220 ms release and white peaks held for 350 ms |
| mirror | 20 paired bands reflected about the center, bass in the middle |
| waterfall | Newest spectrum along the bottom, 1.6 seconds of history at 10 rows/s |
| beat | Rising bass briefly brightens the bars, then fades back to the palette |

Use `--palette classic`, `ocean`, `ember` or `violet`. Use `--no-peaks` for plain bars. A lost input starts fading after 300 ms. The waterfall retains its history as it scrolls off.

For room calibration use `mlaudiospectrum --source mic --calibrate 4 --auto-gain`. Keep the room quiet while measuring. The display stays dark until the measurement finishes. The noise floor is set 4 dB above the 95th percentile of peak levels, limited to −90 through −12 dB. Auto gain adjusts by at most 18 dB toward −6 dB, attenuating loud changes quickly and raising quieter passages slowly. Below-floor noise stays gated. Omit both flags to keep fixed levels.

## Live controls

Run `mlaudiospectrum --control 8765 --dry-run` and open [the local panel](http://127.0.0.1:8765/). This previews the actual output frames without requiring a wall, an audio device or a separate simulator. Remove `--dry-run` to send UDP. The panel is opt-in and listens only on 127.0.0.1. Use the printed URL on that computer.

![Spectrum controls with mirrored ocean bars and white peak markers](docs/control.png)

* Change the mode, palette, gain, floor, auto gain and peak hold while streaming. The preview updates about ten times a second. Wall output uses `--fps`.
* The input menu offers Demo plus the sources enabled on the command line. Use `--allow-mic` or start with `--source mic` to enable the microphone. Use `--mixer x32rack` for the mixer and `--pixel-port 1338` for the pixel feed. The panel cannot choose arbitrary devices or network destinations.
* Gain, floor and auto gain are remembered per input until exit. Startup calibration applies to the starting input only. Switching to Pixel feed closes capture and passes frames through unchanged. A failed device switch leaves the previous input active.

## Sharing the wall with matelight-pixel

Run both programs on one computer. Keep matelight-pixel running its usual wall or playlist. Route its UDP output to the spectrum process so only the latter sends to the physical display. This also works with versions that only have the pixel wall.

1. In matelight-pixel's `.env`, set `MATELIGHT_HOST=127.0.0.1` and `MATELIGHT_PORT=1338`, then restart that service.
2. Start the relay in pass-through mode. Replace `matelight` with the wall's hostname, or use `127.0.0.1` for a simulator on port 1337.

   ```sh
   mlaudiospectrum --source pixel --pixel-port 1338 --control 8765 --mixer x32rack --host matelight --port 1337
   ```

3. Use the spectrum panel to switch to X32. If no audio data arrives for 300 ms, the latest pixel frame takes over until audio data resumes. Quiet audio still counts as a signal. A pixel frame expires after one second without an update. Select Pixel feed to return to the ongoing playlist manually.

The spectrum panel shows the final output. The original pixel controls still manage the background stream. Keep the relay running while matelight-pixel points to it. To remove the relay, stop it and restore the original host and port in matelight-pixel, then restart that service.

## Testing

Run `python -m pytest` with the test extra installed. Tests use synthetic audio, generated OSC replies and local UDP sockets. For a venue check, sweep from 50 Hz to 15 kHz, verify mixer clipping lights the top row, disconnect the mixer for 15 seconds and confirm recovery. Check all four corners with a simulator before sending to a physical wall.

Original analyzers by coon and uk, c-base e.V.
