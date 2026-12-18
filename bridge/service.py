#!/usr/bin/env python3
"""Gestion locale du service utilisateur sur un relais Linux."""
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
        sys.exit("Arrêter le pont avant de modifier la clé.")
    if not sys.stdin.isatty():
        sys.exit("Lancer associer depuis un terminal interactif.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            key = getpass.getpass("Clé Soloist personnelle (saisie masquée) > ").strip()
        except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
            sys.exit("Saisie masquée indisponible ou annulée.")
    if not key or any(c.isspace() for c in key):
        sys.exit("Clé vide ou contenant des espaces.")
    try:
        result = sp.run(command("soloist", "setup-api-key", "--data-dir", str(STATE)),
                        input=(key + "\n").encode(), stdout=sp.DEVNULL, stderr=sp.DEVNULL,
                        timeout=15)
    except (OSError, sp.TimeoutExpired):
        sys.exit("Impossible de lancer Soloist. Vérifier la version et l’architecture.")
    if result.returncode:
        sys.exit(f"Échec de l’enregistrement de la clé (code {result.returncode}).")
    print("Clé enregistrée par Soloist. L’association se termine dans Spotify.")


def start(profile):
    if running():
        print("Service déjà en marche.")
        return
    args = [sys.executable, "-u", CLIENT, "--ecouter", "--secondes", "0", "--journal"]
    if profile == "demarrer":
        profile = (BASE / "mode").read_text().strip()
    if profile == "continu":
        args.append("--continu")
        profile = "pioneer"
    if profile not in ("upnp", "catalogue", "pioneer"):
        sys.exit("Mode inconnu. Choisir upnp, catalogue ou pioneer.")
    args.extend(("--mode", profile))
    with LOG.open("ab") as stream:
        proc = sp.Popen(args, cwd=BASE, stdout=stream, stderr=sp.STDOUT, stdin=sp.DEVNULL,
                        start_new_session=True)
    PID.write_text(str(proc.pid) + "\n")
    for _ in range(24):
        time.sleep(0.5)
        if proc.poll() is not None:
            sys.exit("Démarrage interrompu. Consulter service.log.")
        if (STATE / "ws.port").exists():
            test = sp.run(command("soloist", "ctl", "status", "-D", str(STATE)),
                          stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=4)
            if test.returncode == 0 and running() == proc.pid:
                print("Service actif, PID", proc.pid)
                return
    sys.exit("Commande Soloist en attente. Consulter service.log avant de relancer.")


def stop():
    pid = running()
    if not pid:
        print("Service arrêté.")
        return
    os.kill(pid, signal.SIGTERM)
    for _ in range(60):
        time.sleep(0.5)
        if not running():
            PID.unlink()
            print("Service arrêté.")
            return
    sys.exit("Arrêt toujours en cours. Vérifier le journal.")


def follow():
    pid = running()
    if not pid:
        sys.exit("Service arrêté.")
    print("DHRSS • Suivi en direct • Ctrl+C quitte seulement le suivi", flush=True)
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


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commande", choices=("renommer", "associer", "verifier", "demarrer", "upnp", "pioneer", "continu", "catalogue", "arreter", "etat", "suivre"))
    parser.add_argument("nom", nargs="?", help="Nouveau nom pour la commande renommer")
    options = parser.parse_args()
    cmd = options.commande
    if (cmd == "renommer") != (options.nom is not None):
        parser.error('Utiliser renommer "Nom du pont" pour changer le nom.')
    if sys.platform != "linux" or os.geteuid() == 0:
        sys.exit("Utiliser un compte Linux ordinaire sur le relais.")
    private_dir(BASE)
    private_dir(STATE)
    if cmd == "verifier":
        from upnp import diagnose
        from wav_stream import ERRORS
        try:
            diagnose((BASE / "lecteur").read_text().strip())
        except ERRORS as error:
            sys.exit("Diagnostic interrompu. " + str(error))
        return
    if cmd == "suivre":
        follow()
        return
    with (BASE / "gestion.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if cmd == "renommer":
            from upnp import bridge_name
            if running():
                sys.exit("Arrêter le pont avant de le renommer.")
            try:
                name = bridge_name(options.nom)
            except ValueError as error:
                parser.error(str(error))
            (BASE / "nom.tmp").write_text(name + "\n", encoding="utf-8")
            (BASE / "nom.tmp").replace(BASE / "nom")
            print("Nom enregistré au prochain démarrage", name)
        elif cmd == "associer":
            associate()
        elif cmd == "etat":
            print("Service actif, PID " + str(running()) if running() else "Service arrêté.")
        elif cmd == "arreter":
            stop()
        else:
            start(cmd)


if __name__ == "__main__":
    main()
