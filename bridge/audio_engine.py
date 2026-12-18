#!/usr/bin/env python3
"""Sortie privée PipeWire d’un client Soloist sur Linux x86-64 ou ARM64."""
import contextlib
import fcntl
from playback_state import parse
import os
from pathlib import Path
import select
import subprocess as sp
import tempfile
import threading
import time

from reference import RATE, reference, digest
from pcm_direct import expected, Stream
from wav_stream import FRAME, require

BASE = Path(__file__).resolve().parent
ENGINE = BASE / "moteur"
STATE = BASE / "etat"


def display_name():
    from upnp import bridge_name
    return bridge_name((BASE / "nom").read_text(encoding="utf-8"))



def command(exe, *args):
    lib = ENGINE / "lib"
    arm = lib / "ld-linux-aarch64.so.1"
    loader = arm if arm.is_file() else lib / "ld-linux-x86-64.so.2"
    return [str(loader), "--library-path", str(lib), str(ENGINE / exe), *args]


def private_dir(path):
    stat = path.lstat()
    require(not path.is_symlink() and path.is_dir() and stat.st_uid == os.getuid()
            and stat.st_mode & 0o077 == 0, "Your account must own the folder and have exclusive access (mode 700).")


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except sp.TimeoutExpired:
            proc.kill()
            proc.wait()


def settings(tmp):
    lib = ENGINE / "lib"
    return dict(PATH="/bin:/usr/bin", LANG="C", HOME=str(tmp), TMPDIR=str(tmp),
                XDG_RUNTIME_DIR=str(tmp), PIPEWIRE_CONFIG_DIR=str(tmp),
                PIPEWIRE_MODULE_DIR=str(lib / "pipewire-0.3"), SPA_PLUGIN_DIR=str(lib / "spa-0.2"))


@contextlib.contextmanager
def engine(control=False):
    """Le relais n’a besoin d’aucun paquet système supplémentaire."""
    os.umask(0o077)
    private_dir(BASE)
    if not control:
        private_dir(STATE)
    with (BASE / "service.lock").open("a") as lock, tempfile.TemporaryDirectory() as name, \
            contextlib.ExitStack() as cleanup:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        tmp = Path(name)
        env = settings(tmp)
        fifo = tmp / "pcm"
        os.mkfifo(fifo, 0o600)
        fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
        cleanup.callback(os.close, fd)
        for file in ("client.conf", "pipewire.conf"):
            text = (ENGINE / file).read_text().replace("@PCM@", str(fifo))
            (tmp / file).write_text(text)
        server = sp.Popen(command("pipewire"), env=env, stdin=sp.DEVNULL, stdout=sp.DEVNULL,
                          stderr=None if control else sp.DEVNULL)
        cleanup.callback(stop, server)
        for _ in range(60):
            if (tmp / "pipewire-0").is_socket() or server.poll() is not None:
                break
            time.sleep(0.05)
        require(server.poll() is None and (tmp / "pipewire-0").is_socket(), "PipeWire failed to start.")
        audio = Audio(env, server, fd)
        for _ in range(30):
            try:
                inputs = audio.links("-i")
            except sp.CalledProcessError:
                inputs = []
            if all("DHRSS:playback_" + channel in inputs for channel in ("FL", "FR")):
                break
            time.sleep(0.1)
        else:
            raise ValueError("PipeWire stereo output is unavailable.")
        if control:
            raw = tmp / "reference"
            raw.write_bytes(bytes(RATE * 16) + reference() + bytes(RATE * 8))
            cmd = command("pw-cat", "--playback", "--raw", "--rate=44100", "--channels=2",
                          "--format=f32", "--target=0", "-P",
                          "{ node.name = Player adapter.auto-port-config = "
                          "{ mode = dsp monitor = false position = preserve } }", "-")
            source = cleanup.enter_context(raw.open("rb"))
        else:
            source = sp.DEVNULL
            cmd = command("soloist", "--data-dir", str(STATE), "--cache-dir", str(BASE / "cache"),
                          "--cache-size", "100", "-n", display_name(), "--audio-device", "DHRSS",
                          "--ws", "127.0.0.1:0", "--initial-volume", "10")
        audio.client = sp.Popen(cmd, stdin=source, stdout=sp.DEVNULL, stderr=None if control else sp.DEVNULL,
                                env=env, cwd=tmp)
        cleanup.callback(stop, audio.client)
        thread = threading.Thread(target=audio.read, daemon=True)
        thread.start()
        cleanup.callback(thread.join, 2)
        cleanup.callback(audio.closed.set)
        yield audio


class Audio:
    def __init__(self, env, server, fd):
        self.env, self.server, self.fd = env, server, fd
        self.closed = threading.Event()
        self.output = None
        self.carry = b""
        self.item = {}

    def read(self):
        try:
            while not self.closed.is_set():
                if select.select([self.fd], [], [], 0.1)[0]:
                    data = self.carry + os.read(self.fd, 65536)
                    n = len(data) // FRAME * FRAME
                    self.carry = data[n:]
                    out = self.output
                    if out is not None:
                        out.feed(data[:n])
        finally:
            self.closed.set()

    def links(self, arg):
        return sp.check_output(command("pw-link", arg), env=self.env, timeout=3,
                               stderr=sp.DEVNULL, text=True).splitlines()

    def route(self):
        ports = self.links("-o")
        if len(ports) != 2:
            return False
        linked = "\n".join(self.links("-l"))
        for index, channel in enumerate(("FL", "FR")):
            target = "DHRSS:playback_" + channel
            if target not in linked:
                source = next((p for p in ports if p.endswith(":output_" + channel)), ports[index])
                res = sp.run(command("pw-link", source, target), env=self.env, timeout=3,
                             stdout=sp.DEVNULL, stderr=sp.DEVNULL)
                if res.returncode:
                    return False
        return True

    def now(self):
        require(not self.closed.is_set() and self.server.poll() is None, "Audio output closed.")
        code = self.client.poll()
        require(code is None, f"Soloist stopped (code {code}).")
        proc = sp.run(command("soloist", "ctl", "now", "--json", "-D", str(STATE)),
                      stdout=sp.PIPE, stderr=sp.DEVNULL, timeout=3, env=self.env)
        if proc.returncode:
            return None
        return parse(self, proc.stdout)


def control():
    marker = expected()
    with engine(True) as audio:
        output = Stream("ecoute")
        audio.output = output
        for _ in range(40):
            if audio.route():
                break
            time.sleep(0.05)
        else:
            raise ValueError("Audio routing failed.")
        audio.client.wait(timeout=8)
        time.sleep(0.15)
        with output.lock:
            data = bytes(output.pending)
        off = data.find(marker)
        require(off >= 0 and off % FRAME == 0 and not output.overflow,
                f"PCM24 reference not found in {len(data)} bytes.")
        print("PCM24 verified", len(marker) // FRAME, "frames", digest(data[off:off+len(marker)]))


if __name__ == "__main__":
    control()
