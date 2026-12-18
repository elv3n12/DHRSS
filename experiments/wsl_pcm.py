"""Check the WSL 2 stereo PCM path with a synthetic signal. No Soloist or sound card."""
import argparse
import contextlib
import os
from pathlib import Path
import platform
import struct
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "bridge"), str(ROOT)]
from pcm_direct import Stream, expected
from reference import digest, RATE
from wav_stream import BPS, FRAME, STEP, require

SECONDS = 30


def signal(as_float):
    """Two low-level ramps with different periods and non-zero low bits."""
    data = bytearray()
    for i in range(SECONDS * RATE):
        left, right = i % 65521 - 32760, (31 * i) % 65537 - 32768
        if as_float:
            data.extend(struct.pack("<ff", left / 2**23, right / 2**23))
        else:
            data.extend(left.to_bytes(3, "little", signed=True))
            data.extend(right.to_bytes(3, "little", signed=True))
    return bytes(data)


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
        # Replace the short reference in this test process only.
        audio_engine.reference = lambda: signal(True)
        with audio_engine.engine(control=True) as audio:
            audio.output = Pipe()
            for _ in range(40):
                if audio.route():
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError("The test source did not connect to the private sink.")
            require(audio.client.wait(timeout=SECONDS + 12) == 0, "Test source failed.")
            time.sleep(0.15)


def verify(data, marker):
    require(len(data) % FRAME == 0, "Incomplete PCM frames.")
    offset = data.find(marker)
    require(offset >= 0 and offset % FRAME == 0, "Missing or damaged stereo PCM24 reference.")
    require(not any(data[:offset]) and not any(data[offset + len(marker):]), "Unexpected extra audio.")
    print("Verified", len(marker) // FRAME, "stereo frames at 24-bit / 44.1 kHz",
          "SHA-256", digest(data[offset:offset+len(marker)]))


def stream_test(cmd):
    marker = signal(False)
    output = Stream("ecoute")
    primed = threading.Event()
    finished = threading.Event()
    received = bytearray()

    def drain():
        primed.wait()
        start = time.monotonic()
        # Drain the normal buffer at the same rate and block size as the WAV server.
        while len(received) < BPS * (SECONDS + 6):
            with output.lock:
                available = len(output.pending)
            if available < STEP and (finished.is_set() or marker in received):
                # Once the entire reference has played, EOF may lag behind the last
                # silent frame while the guest stops PipeWire and removes the test files.
                finished.wait(3)
                with output.lock:
                    tail = len(output.pending)
                received.extend(output(tail // FRAME * FRAME))
                return
            received.extend(output(STEP))
            time.sleep(max(0, start + len(received) / BPS - time.monotonic()))

    consumer = threading.Thread(target=drain, daemon=True)
    consumer.start()
    total = 0
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as proc:
        timeout = threading.Timer(240, proc.kill)
        timeout.start()
        try:
            # Exercise partial frames at the Windows pipe boundary.
            while block := proc.stdout.read1(4093):
                output.feed(block)
                total += len(block)
                if total >= BPS // 4:
                    primed.set()
            require(proc.wait() == 0, "Guest failed.")
        finally:
            timeout.cancel()
            finished.set()
            primed.set()
    consumer.join(3)
    print("Audio buffer", total, "bytes in,", output.real, "frames out,",
          output.padded, "padded, overflow", output.overflow)
    require(not consumer.is_alive() and not output.overflow and not output.padded
            and len(received) == total, "Incomplete or interrupted stream.")
    verify(received, marker)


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
        output = Stream("ecoute")
        output.feed(original)
        verify(output(len(original)), original)
        for damaged in (original[:-1], bytes([original[0] ^ 1]) + original[1:], original * 2):
            try:
                verify(damaged, original)
            except ValueError:
                continue
            raise RuntimeError("The negative control passed unexpectedly.")
        print("Rejected an incomplete frame, a one-bit change and repeated audio.")
    else:
        require(sys.platform == "win32", "Run the host test on Windows.")
        cmd = ["wsl.exe", "--distribution", args.distribution,
               *(["--user", args.user] if args.user else []), "--cd", str(ROOT),
               "--exec", "/usr/bin/python3", "-B", "experiments/wsl_pcm.py", "--guest"]
        stream_test(cmd)
