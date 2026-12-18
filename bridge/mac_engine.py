"""Soloist ARM64 et PipeWire isolés sans accès aux entrées ni aux sorties audio hôtes."""
import base64
import contextlib
import fcntl
import hashlib
import lzma
import os
from pathlib import Path
import pty
import select
import shutil
import subprocess as sp
import tempfile
import threading
import time
import tty

import install
import mac_pairing
from bridge.client_archive import unpack
from playback_state import parse
from reference import reference, RATE
from pcm_direct import expected
from upnp import bridge_name, require

TOOLS = install.TOOLS
VFKIT = "https://github.com/crc-org/vfkit/releases/download/v0.6.4/vfkit"
VFKIT_HASH = "0ed83fc8ca7aa708598835480dba1362406aa7cd1dab3b27464eb76327d9652d"
DEBS = {
    "kernel": ("pool/main/l/linux-signed-arm64/linux-image-6.12.117+deb13-cloud-arm64_6.12.117-1_arm64.deb",
               "cc33e288505c3271539beab498aeb4f25e27b8f7c0c49ddb6c506b6d3c50c22f"),
    "busybox": ("pool/main/b/busybox/busybox-static_1.37.0-6+b9_arm64.deb",
                "c833be48abfa16bc19c4966ec93e289ff1ce5d2f1476cad3a57bd105378cd15c"),
    "certificates": ("pool/main/c/ca-certificates/ca-certificates_20250419+deb13u1_all.deb",
                     "c10585ac22c7f617a73d394eea29ba71d0356f350ae973b19043d1b017f80f54"),
}
KERNEL_HASH = "be89d978265aed1d56dc97edb5b42d3a452e6bb3a474ec386b0e3eb76ea4a448"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(archive, folder, cache):
    cache.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp)
        tree, base = stage / "root", stage / "base"
        for path in ("bin", "run", "dev", "proc", "sys", "tmp", "engine", "etc/ssl/certs"):
            (tree / path).mkdir(parents=True)
        base.mkdir()
        engine = tree / "engine"
        require(unpack(archive, engine) == "arm64", "Choose the Soloist Linux ARM64 archive.")
        install.prepare(cache, "arm64", engine)
        cfg = engine / "pipewire.conf"
        cfg.write_text(cfg.read_text().replace("@PCM@", "/run/pcm"))
        for name, spec in DEBS.items():
            install.extract_deb(install.download(cache, name, spec), base)
        kernel = next(base.glob("boot/vmlinuz-*"))
        require(digest(kernel) == KERNEL_HASH, "Unexpected Linux kernel.")
        for driver in ("failover", "net_failover", "virtio_net"):
            source = next(base.rglob(driver + ".ko.xz"))
            (tree / (driver + ".ko")).write_bytes(lzma.decompress(source.read_bytes()))
        certs = sorted(base.glob("usr/share/ca-certificates/mozilla/*.crt"))
        require(certs, "Missing certificates.")
        (tree / "etc/ssl/certs/ca-certificates.crt").write_bytes(b"\n".join(c.read_bytes() for c in certs))
        (tree / "etc/passwd").write_text("root:x:0:0:root:/tmp:/bin/sh\n")
        (tree / "etc/group").write_text("root:x:0:\n")
        (tree / "etc/hosts").write_text("127.0.0.1 localhost dhrss\n")
        (tree / "etc/nsswitch.conf").write_text("hosts: files dns\n")
        (tree / "reference.raw").write_bytes(bytes(RATE * 16) + reference() + bytes(RATE * 8))
        for src, name in ((base / "usr/bin/busybox", "bin/busybox"),
                          (TOOLS / "guest-init.sh", "init"), (TOOLS / "guest-dhcp.sh", "dhcp")):
            shutil.copyfile(src, tree / name)
            (tree / name).chmod(0o700)
        (tree / "bin/sh").symlink_to("busybox")
        listing = "\n".join("./" + str(p.relative_to(tree)) for p in sorted(tree.rglob("*"))) + "\n"
        with (stage / "ramdisk").open("wb") as target:
            sp.run(["/usr/bin/cpio", "-o", "-H", "newc", "--owner=0:0"], input=listing.encode(),
                   cwd=tree, stdout=target, stderr=sp.DEVNULL, check=True, timeout=60)
        tool = cache / "vfkit"
        if not tool.exists():
            sp.run(["/usr/bin/curl", "-qfsSL", "--proto", "=https", "--max-time", "100",
                    VFKIT, "-o", str(stage / "download")], check=True)
            require(digest(stage / "download") == VFKIT_HASH, "The vfkit download failed verification.")
            (stage / "download").replace(tool)
        require(digest(tool) == VFKIT_HASH, "The local copy of vfkit failed verification.")
        shutil.copyfile(tool, stage / "vfkit")
        (stage / "vfkit").chmod(0o700)
        kernel.replace(folder / "Image")
        for name in ("vfkit", "ramdisk"):
            (stage / name).replace(folder / name)


def prepare(archive, root, events, verify=False):
    require(archive.is_file() and archive.name.endswith(".tar.gz"),
            "Choose the Soloist Linux ARM64 .tar.gz file.")
    engine = root / "moteur-mac"
    engine.mkdir(mode=0o700, exist_ok=True)
    parts = [digest(archive), VFKIT_HASH, KERNEL_HASH]
    parts.extend(digest(TOOLS / name) for name in ("guest-init.sh", "guest-dhcp.sh", "sink.conf", "arm64.json"))
    version = hashlib.sha256("-".join(parts).encode()).hexdigest()
    marker = engine / "version"
    files = ("Image", "vfkit", "ramdisk")
    if not marker.is_file() or marker.read_text() != version or not all((engine / n).is_file() for n in files):
        events.put(("message", "Preparing and testing the audio engine…"))
        with (engine / "machine.lock").open("a") as lock, tempfile.TemporaryDirectory(dir=engine) as tmp:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            candidate = Path(tmp)
            build(archive, candidate, root / "paquets")
            check(candidate)
            # A failed check keeps the working engine. A partial write forces a rebuild.
            marker.unlink(missing_ok=True)
            for name in files:
                (candidate / name).replace(engine / name)
            marker.write_text(version)
    elif verify:
        check(engine)
    return engine


@contextlib.contextmanager
def machine(folder, state=None):
    require(digest(folder / "vfkit") == VFKIT_HASH and digest(folder / "Image") == KERNEL_HASH,
            "Check the Mac audio engine files.")
    with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as cleanup:
        lock = cleanup.enter_context((folder / "machine.lock").open("a"))
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        work = Path(tmp)
        fifo = work / "audio"
        os.mkfifo(fifo, 0o600)
        audio = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
        serial, slave = pty.openpty()
        for fd in (serial, slave, audio):
            cleanup.callback(os.close, fd)
        tty.setraw(slave)
        mode = "check" if state is None else "live"
        boot = (f'linux,kernel={folder / "Image"},initrd={folder / "ramdisk"},'
                f'cmdline="console=hvc0 rootfstype=ramfs rdinit=/init loglevel=2 panic=-1 dhrss={mode}"')
        cmd = [str(folder / "vfkit"), "--cpus", "2", "--memory", "640", "--bootloader", boot,
               "--device", "virtio-serial,stdio", "--device", f"virtio-serial,logFilePath={fifo}",
               "--device", "virtio-rng"]
        if state is not None:
            require(state.is_dir() and not state.is_symlink() and "," not in str(state),
                    "The session folder is unavailable.")
            cmd += ["--device", "virtio-net,nat", "--device", f"virtio-fs,sharedDir={state},mountTag=dhrss-state"]
        with sp.Popen(cmd, stdin=slave, stdout=slave, stderr=sp.DEVNULL) as vm:
            try:
                yield vm, serial, audio
            finally:
                if vm.poll() is None:
                    os.write(serial, b"STOP\n")
                    try:
                        vm.wait(timeout=4)
                    except sp.TimeoutExpired:
                        vm.terminate()
                        try:
                            vm.wait(timeout=3)
                        except sp.TimeoutExpired:
                            vm.kill()


def check(folder):
    raw = bytearray()
    control = bytearray()
    with machine(folder) as (vm, serial, audio):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            ready = select.select([serial, audio], [], [], 0.3)[0]
            if not ready and vm.poll() is not None:
                break
            if serial in ready:
                control.extend(os.read(serial, 16384))
            if audio in ready:
                raw.extend(os.read(audio, 65536))
    marker = expected()
    require(b"DHRSS END check" in control and raw.find(marker) >= 0 and raw.find(marker) % 6 == 0,
            "The audio engine failed the PCM test.")


class VirtualAudio:
    def __init__(self, folder, root, events, name, key, local):
        self.local = local
        self.registration = None
        self.associated = False
        self.folder, self.state, self.events = folder, root / "etat", events
        require(len(key) <= 1024 and all(c.isprintable() and not c.isspace() for c in key),
                "Check your Spotify Soloist Key.")
        self.name, self.key = bridge_name(name), key
        self.output = None
        self.item = {}
        self.payload = self.last = None
        self.routed = False
        self.error = None
        self.closed = threading.Event()
        self.stamp = time.monotonic()

    def route(self):
        return self.routed and not self.error

    def now(self):
        require(not self.error, self.error or "")
        registration = self.registration
        require(self.associated or registration is None or registration.poll() is None,
                "Spotify discovery stopped. Restart DHRSS.")
        require(time.monotonic() - self.stamp < 24, "The audio engine is no longer responding.")
        return self.last

    def event(self, line):
        if line == b"DHRSS READY":
            os.write(self.serial, (self.name + "\n" + self.key + "\n").encode())
            self.key = ""
        elif line == b"DHRSS RUNNING":
            self.events.put(("message", "Soloist is running."))
        elif line.startswith(b"DHRSS PAIR ") and not self.associated and self.registration is None:
            _, _, address, port = line.decode("ascii").split()
            self.registration = self.stack.enter_context(mac_pairing.publish(self.local, self.name, address, port))
        elif line == b"DHRSS ROUTED":
            self.routed = True
        elif line == b"DHRSS WAIT":
            self.routed = False
        elif line == b"DHRSS STATUS":
            self.payload = bytearray()
        elif line in (b"DHRSS DONE", b"DHRSS IDLE"):
            if line.endswith(b"DONE") and self.payload:
                info = parse(self, base64.b64decode(self.payload, validate=True))
                if not self.associated:
                    self.associated = True
                    if self.registration is not None:
                        self.registration = None
                        self.stack.close()
            else:
                self.item = {}
                info = ("idle", 0)
            self.payload = None
            self.stamp = time.monotonic()
            if not self.last or self.last[0] != info[0]:
                self.events.put(("state", info[0]))
            self.last = info
        elif line.startswith(b"DHRSS END "):
            reason = line.split()[-1].decode("ascii", "ignore")
            self.error = {"key": "Check your Spotify Soloist Key.", "client-10": "Soloist expired. Import a new version in Advanced settings.",
                          "dhcp": "The audio engine is waiting for a network connection.",
                          "state": "Session unavailable.", "client-1": "Check your Spotify Soloist Key."}.get(
                              reason, "The audio engine stopped.")
        elif self.payload is not None:
            self.payload.extend(line)
            require(len(self.payload) < 1024 * 1024, "Response too large.")

    def receive(self):
        data = carry = b""
        self.payload = None
        try:
            while not self.closed.is_set():
                ready = select.select([self.serial, self.audio], [], [], 0.15)[0]
                if not ready and self.vm.poll() is not None:
                    self.error = self.error or "The audio engine shut down."
                    return
                if self.audio in ready:
                    block = carry + os.read(self.audio, 65536)
                    n = len(block) // 6 * 6
                    carry = block[n:]
                    out = self.output
                    if out is not None:
                        out.feed(block[:n])
                if self.serial in ready:
                    data += os.read(self.serial, 65536)
                    while b"\n" in data:
                        line, data = data.split(b"\n", 1)
                        self.event(line.strip())
                    require(len(data) < 65536, "Invalid audio engine response.")
        except (OSError, ValueError, TypeError, sp.SubprocessError):
            self.error = "The audio engine or Spotify discovery was interrupted."
        finally:
            if not self.error and not self.closed.is_set():
                self.error = "The audio engine stopped."

    @contextlib.contextmanager
    def engine(self):
        with machine(self.folder, self.state) as (self.vm, self.serial, self.audio), \
                contextlib.ExitStack() as self.stack:
            self.stamp = time.monotonic()
            worker = threading.Thread(target=self.receive, daemon=True)
            worker.start()
            try:
                yield self
            finally:
                self.closed.set()
                worker.join(timeout=6)
