"""Check the WSL 2 stereo PCM path with a synthetic signal. No Soloist or sound card."""
import argparse
import contextlib
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "bridge"), str(ROOT)]
from pcm_direct import Stream, expected
from reference import digest
from wav_stream import BPS, FRAME, require


class Pipe:
    """The guest sends only raw bytes on stdout. DHRSS reads them on Windows."""

    def feed(self, block):
        sys.stdout.buffer.write(block)
        sys.stdout.buffer.flush()


def guest():
    import audio_engine
    import install

    require(platform.machine() == "x86_64" and os.getuid() != 0, "Use a regular Linux x64 account.")
    print("Guest kernel", platform.release(), file=sys.stderr)
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        base = Path(tmp)
        # Keep all test state in a private Linux filesystem. No user profile is opened.
        audio_engine.BASE = base
        audio_engine.ENGINE = base / "moteur"
        audio_engine.ENGINE.mkdir(mode=0o700)
        with contextlib.redirect_stdout(sys.stderr):
            install.prepare(base / "packages", "amd64", audio_engine.ENGINE)
        with audio_engine.engine(control=True) as audio:
            audio.output = Pipe()
            for _ in range(40):
                if audio.route():
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError("The test source did not connect to the private sink.")
            require(audio.client.wait(timeout=10) == 0, "Test source failed.")
            time.sleep(0.15)


def verify(data):
    require(0 < len(data) <= BPS * 8 and len(data) % FRAME == 0, "Incomplete PCM frames.")
    marker = expected()
    offset = data.find(marker)
    require(offset >= 0 and offset % FRAME == 0, "Missing or damaged stereo PCM24 reference.")
    require(not any(data[:offset]) and not any(data[offset + len(marker):]), "Unexpected extra audio.")
    output = Stream("ecoute")
    # Windows pipes can split a six-byte stereo frame across reads.
    for i in range(0, len(data), 4093):
        output.feed(data[i:i+4093])
    received = output(len(data))
    require(received == data and not output.padded, "The DHRSS buffer changed the signal.")
    print("Verified", len(marker) // FRAME, "stereo frames at 24-bit / 44.1 kHz",
          "SHA-256", digest(received[offset:offset+len(marker)]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--distribution", help="Existing WSL 2 x64 distribution")
    mode.add_argument("--guest", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument("--buffer-only", action="store_true", help="Local positive and negative checks")
    parser.add_argument("--user", help="Regular Linux user, if different from the distribution default")
    args = parser.parse_args()
    if args.guest:
        guest()
    elif args.buffer_only:
        original = expected()
        verify(original)
        for damaged in (original[:-1], bytes([original[0] ^ 1]) + original[1:], original * 2):
            try:
                verify(damaged)
            except ValueError:
                continue
            raise RuntimeError("The negative control passed unexpectedly.")
        print("Rejected an incomplete frame, a one-bit change and repeated audio.")
    else:
        require(sys.platform == "win32", "Run the host test on Windows.")
        cmd = ["wsl.exe", "--distribution", args.distribution,
               *(["--user", args.user] if args.user else []), "--cd", str(ROOT),
               "--exec", "/usr/bin/python3", "-B", "experiments/wsl_pcm.py", "--guest"]
        verify(subprocess.check_output(cmd, stdin=subprocess.DEVNULL, timeout=220))
