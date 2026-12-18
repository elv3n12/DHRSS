#!/usr/bin/env python3
"""Set up a Linux bridge in a new private folder without a system-wide installation."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

from bridge.client_archive import unpack
from bridge.upnp import private_ip, bridge_name

ROOT = Path(__file__).resolve().parent
TOOLS = ROOT / "installer"
TRIPLE = {"amd64": "x86_64-linux-gnu", "arm64": "aarch64-linux-gnu"}
MODULES = ("audio_engine", "client_archive", "demarrage_nas", "infos_piste", "pcm_direct",
           "pioneer", "playback_state", "reference", "relay", "service", "serveur_musique", "upnp", "wav_stream")
CLOCK = """context.properties = {
    default.clock.rate = 44100
    default.clock.allowed-rates = [ 44100 ]
    default.clock.quantum = 2048
    default.clock.max-quantum = 4096
    module.rt = false
    module.portal = false
    module.jackdbus-detect = false
    module.x11.bell = false
    support.dbus = false
}"""
STREAM = """stream.properties = {
    adapter.auto-port-config = { mode = dsp monitor = false position = preserve }
}"""


def merge_config(default, extension, key, start, end):
    head = key + " = " + start
    before, found, block = default.partition(head)
    if not found or not extension.strip().startswith(head) or not extension.strip().endswith(end):
        raise ValueError(f"Unknown section {key}.")
    base, cut, rest = block.partition("\n" + end)
    if not cut:
        raise ValueError(f"Incomplete section {key}.")
    return before + head + base + "\n" + extension.strip()[len(head):-1] + cut + rest


def download(cache, name, spec):
    rel, sha = spec
    path = cache / (name + ".deb")
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=cache) as folder:
            tmp = Path(folder) / "download.deb"
            subprocess.run(["curl", "-q", "-fsSL", "--proto", "=https", "--max-time", "50",
                            "--retry", "1", "-o", str(tmp), "https://deb.debian.org/debian/" + rel],
                           check=True)
            tmp.replace(path)
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError(f"SHA-256 mismatch for {name}. Check the cache and manifest.")
    return path


def extract_deb(path, root):
    if sys.platform == "darwin":
        data = subprocess.check_output(["/usr/bin/tar", "-xOf", str(path), "data.tar.*"])
        subprocess.run(["/usr/bin/tar", "-xf", "-", "-C", str(root)], input=data, check=True)
    else:
        subprocess.run(["dpkg-deb", "-x", str(path), str(root)], check=True)


def prepare(cache, arch, dest):
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    packages = json.loads((TOOLS / (arch + ".json")).read_text())
    print(f"Preparing Linux {arch} with {len(packages)} Debian packages.", flush=True)
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        tasks = [pool.submit(download, cache, name, spec) for name, spec in packages.items()]
        files = []
        for index, task in enumerate(tasks, 1):
            files.append(task.result())
            print(f"[{index}/{len(tasks)}] {files[-1].name} verified", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        for file in files:
            extract_deb(file, root)
        lib = root / "usr/lib" / TRIPLE[arch]
        for path in lib.rglob("*"):
            if path.is_symlink() and (path.readlink().is_absolute() or
                                      not path.resolve().is_relative_to(lib)):
                raise ValueError(f"External link in {path.name}")
        shutil.copytree(lib, dest / "lib", symlinks=True)
        for name in ("pw-link", "pipewire", "pw-cat"):
            shutil.copyfile(root / "usr/bin" / name, dest / name)
            (dest / name).chmod(0o700)
        defaults = root / "usr/share/pipewire"
        client = merge_config((defaults / "client.conf").read_text(), STREAM, "stream.properties", "{", "}")
        daemon = merge_config((defaults / "pipewire.conf").read_text(), CLOCK, "context.properties", "{", "}")
        sink = (TOOLS / "sink.conf").read_text().replace("/run/pcm", "@PCM@")
        (dest / "client.conf").write_text(client)
        (dest / "pipewire.conf").write_text(merge_config(daemon, sink, "context.modules", "[", "]"))


def install(archive, player, dest, cache, mode="catalogue", name="DHRSS"):
    ip = private_ip(player)
    name = bridge_name(name)
    if dest.is_symlink() or dest.exists():
        raise ValueError("Choose a new folder to keep your current installation.")
    dest = dest.resolve()
    cache = cache.resolve()
    if any(p.is_relative_to(ROOT) for p in (dest, cache)):
        raise ValueError("Keep the bridge and its cache outside the repository.")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        staged = Path(tmp) / "bridge"
        staged.mkdir(mode=0o700)
        engine = staged / "moteur"
        engine.mkdir(mode=0o700)
        arch = unpack(archive, engine)
        prepare(cache / arch, arch, engine)
        for module in MODULES:
            shutil.copyfile(ROOT / "bridge" / (module + ".py"), staged / (module + ".py"))
        (staged / "etat").mkdir(mode=0o700)
        (staged / "nom").write_text(name + "\n", encoding="utf-8")
        (staged / "mode").write_text(mode + "\n")
        (staged / "lecteur").write_text(ip + "\n")
        shutil.copyfile(ROOT / "LICENSE", staged / "LICENSE")
        staged.rename(dest)
    print("Bridge ready in", dest)
    print("On your Linux host, open this folder and run python3 audio_engine.py")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--soloist", required=True, type=Path, help="Official Linux .tar.gz archive")
    parser.add_argument("--player", required=True, help="Private IPv4 address of the player")
    parser.add_argument("--name", default="DHRSS", help="Bridge name in Spotify and Music Server")
    parser.add_argument("--mode", choices=("catalogue", "upnp", "pioneer", "continuous"),
                        type=lambda value: "continuous" if value == "continu" else value, default="catalogue")
    parser.add_argument("--dest", type=Path, default=Path.home() / "DHRSS")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/dhrss")
    args = parser.parse_args(argv)
    if args.mode == "continuous":
        args.mode = "continu"
    return parser, args


if __name__ == "__main__":
    os.umask(0o077)
    parser, args = parse_args()
    if sys.version_info < (3, 9):
        parser.error("Setup requires Python 3.9 or later.")
    if os.geteuid() == 0:
        parser.error("Use a regular user account.")
    try:
        install(args.soloist.expanduser(), args.player, args.dest.expanduser(), args.cache.expanduser(), args.mode, args.name)
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as error:
        parser.error(str(error))
