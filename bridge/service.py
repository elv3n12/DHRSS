#!/usr/bin/env python3
"""Manage your DHRSS bridge on Linux."""
import argparse
import fcntl
import getpass
import os
from pathlib import Path
import signal
import subprocess as sp
import sys
import time
import warnings

from audio_engine import BASE, STATE, command, private_dir

PID = BASE / "service.pid"
LOG = BASE / "service.log"
CLIENT = str(BASE / "relay.py")
# Keep existing installations and DSM startup tasks working.
COMMANDS = {"pair": "associer", "check": "verifier", "start": "demarrer",
            "stop": "arreter", "status": "etat", "logs": "suivre", "rename": "renommer",
            "continuous": "continu", "catalogue": "catalogue", "upnp": "upnp", "pioneer": "pioneer"}


def running():
    try:
        pid = int(PID.read_text())
        if pid < 2:
            return None
        process = Path("/proc") / str(pid)
        if process.stat().st_uid != os.getuid():
            return None
        args = (process / "cmdline").read_bytes().split(b"\0")
        if args[1:3] == [b"-u", os.fsencode(CLIENT)] and (process / "cwd").resolve() == BASE:
            return pid
    except (OSError, ValueError):
        pass
    return None


def associate():
    if running():
        sys.exit("Stop the bridge before changing your Spotify Soloist Key.")
    if not sys.stdin.isatty():
        sys.exit("Run the pairing command from an interactive terminal.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            key = getpass.getpass("Spotify Soloist Key (hidden) > ").strip()
        except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
            sys.exit("Hidden input is unavailable or was cancelled.")
    if not key or any(c.isspace() for c in key):
        sys.exit("Your Spotify Soloist Key cannot be empty or contain spaces.")
    try:
        result = sp.run(command("soloist", "setup-api-key", "--data-dir", str(STATE)),
                        input=(key + "\n").encode(), stdout=sp.DEVNULL, stderr=sp.DEVNULL,
                        timeout=15)
    except (OSError, sp.TimeoutExpired):
        sys.exit("Could not start Soloist. Check the version and processor architecture.")
    if result.returncode:
        sys.exit(f"Could not save your Spotify Soloist Key (code {result.returncode}).")
    print("Spotify Soloist Key saved. Finish pairing in Spotify.")


def start(profile):
    if running():
        print("Service is already running.")
        return
    args = [sys.executable, "-u", CLIENT, "--ecouter", "--secondes", "0", "--journal"]
    if profile == "demarrer":
        profile = (BASE / "mode").read_text().strip()
    if profile == "continu":
        args.append("--continu")
        profile = "pioneer"
    if profile not in ("upnp", "catalogue", "pioneer"):
        sys.exit("Unknown mode. Choose upnp, catalogue or pioneer.")
    args.extend(("--mode", profile))
    with LOG.open("ab") as stream:
        proc = sp.Popen(args, cwd=BASE, stdout=stream, stderr=sp.STDOUT, stdin=sp.DEVNULL,
                        start_new_session=True)
    PID.write_text(str(proc.pid) + "\n")
    for _ in range(24):
        time.sleep(0.5)
        if proc.poll() is not None:
            sys.exit("Startup interrupted. Check service.log.")
        if (STATE / "ws.port").exists():
            test = sp.run(command("soloist", "ctl", "status", "-D", str(STATE)),
                          stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=4)
            if test.returncode == 0 and running() == proc.pid:
                print("Service running, PID", proc.pid)
                return
    sys.exit("Waiting for Soloist. Check service.log before restarting.")


def stop():
    pid = running()
    if not pid:
        print("Service stopped.")
        return
    os.kill(pid, signal.SIGTERM)
    for _ in range(60):
        time.sleep(0.5)
        if not running():
            PID.unlink()
            print("Service stopped.")
            return
    sys.exit("Shutdown is still in progress. Check the log.")


def follow():
    pid = running()
    if not pid:
        sys.exit("Service stopped.")
    print("DHRSS • Live log • Ctrl+C closes the log and leaves the bridge running", flush=True)
    try:
        while running() == pid:
            with LOG.open() as stream:
                for line in stream.readlines()[-8:]:
                    print(line.rstrip(), flush=True)
                while running() == pid:
                    line = stream.readline()
                    if line:
                        print(line.rstrip(), flush=True)
                    elif not LOG.exists() or LOG.stat().st_ino != os.fstat(stream.fileno()).st_ino:
                        time.sleep(0.2)
                        break
                    else:
                        time.sleep(1)
    except KeyboardInterrupt:
        pass


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    aliases = {old: new for new, old in COMMANDS.items()}
    parser.add_argument("command", type=lambda value: aliases.get(value, value), choices=tuple(COMMANDS))
    parser.add_argument("name", nargs="?", help="New bridge name")
    options = parser.parse_args(argv)
    if (options.command == "rename") != (options.name is not None):
        parser.error('To change the bridge name, run service.py rename "Living Room".')
    return parser, COMMANDS[options.command], options.name


def main():
    os.umask(0o077)
    parser, cmd, new_name = parse_args()
    if sys.platform != "linux" or os.geteuid() == 0:
        sys.exit("Use a regular Linux account on the bridge.")
    private_dir(BASE)
    private_dir(STATE)
    if cmd == "verifier":
        from upnp import diagnose
        from wav_stream import ERRORS
        try:
            diagnose((BASE / "lecteur").read_text().strip())
        except ERRORS as error:
            sys.exit("Diagnostic interrupted. " + str(error))
        return
    if cmd == "suivre":
        follow()
        return
    with (BASE / "gestion.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if cmd == "renommer":
            from upnp import bridge_name
            if running():
                sys.exit("Stop the bridge before renaming it.")
            try:
                name = bridge_name(new_name)
            except ValueError as error:
                parser.error(str(error))
            (BASE / "nom.tmp").write_text(name + "\n", encoding="utf-8")
            (BASE / "nom.tmp").replace(BASE / "nom")
            print("Name saved for the next start", name)
        elif cmd == "associer":
            associate()
        elif cmd == "etat":
            print("Service running, PID " + str(running()) if running() else "Service stopped.")
        elif cmd == "arreter":
            stop()
        else:
            start(cmd)


if __name__ == "__main__":
    main()
