#!/usr/bin/env python3
"""Pont Soloist pour un lecteur UPnP. Music Server par défaut, commande Pioneer en option."""
import argparse
import contextlib
import json
import logging
from logging.handlers import RotatingFileHandler
import signal
import subprocess
import sys
import time

from infos_piste import Track
from pcm_direct import Stream
from pioneer import Pioneer, NET_NAMES, remote
from upnp import Renderer, require
from serveur_musique import publish, reader
from wav_stream import ERRORS, restore, serve, synchronize, interrupt

PAUSE_LIMIT = 7
LOG = logging.getLogger("dhrss")


def log(*args):
    if LOG.handlers:
        LOG.info(" ".join(map(str, args)))
    else:
        print(time.strftime("%H:%M:%S"), *args, flush=True)


class Live:
    def __init__(self):
        self.current = None

    def __call__(self, count):
        current = self.current
        return current(count) if current else bytes(count)


@contextlib.contextmanager
def playback(device, srv):
    # Cette fonction n'est jamais appelée en mode catalogue.
    original, levels = device.preflight()
    require(original == "2B", "Le démarrage automatique nécessite Network.")
    require(not srv.lock.locked(), "Lecture manuelle déjà en cours.")
    try:
        device.call("SetAVTransportURI", CurrentURI=srv.url,
                    CurrentURIMetaData=srv.artwork.didl(srv.url, None))
        require(device.call("GetMediaInfo").get("CurrentURI") == srv.url,
                "La source a changé.")
        device.call("Play", Speed="1")
        yield
    finally:
        try:
            report = restore(device, original, levels, srv.url)
        finally:
            srv.paused.clear()
        log("Restitution", json.dumps(report, ensure_ascii=False))


def watch(device, srv, paused, age):
    require(device.source() == "2B", "Changement d’entrée.")
    media = device.call("GetMediaInfo")
    require(media.get("CurrentURI") == srv.url and not media.get("NextURI"), "Autre file.")
    state = device.state()
    require(state not in ("STOPPED", "NO_MEDIA_PRESENT") or age < 5, "Arrêt du lecteur.")
    require(state != "PAUSED_PLAYBACK" or srv.paused.is_set(), "Pause locale.")
    if not paused and state in ("PLAYING", "TRANSITIONING"):
        srv.paused.clear()
    synchronize(device, srv, state, paused)
    if state == "PLAYING" and age > 2:
        require(srv.lock.locked(), "Le lecteur ne demande plus le flux.")
        return True
    return None if state == "TRANSITIONING" else False


def refresh(device, srv):
    # Le N-50AE rouvre la ressource, même à URI identique. Ne jamais rendre
    # cette commande à un appareil qui vient de changer de source.
    require(device.source() == "2B", "Changement d’entrée.")
    media = device.call("GetMediaInfo")
    require(media.get("CurrentURI") == srv.url and not media.get("NextURI"), "Autre file.")
    require(device.state() == "PLAYING", "Arrêt du lecteur.")
    device.call("SetAVTransportURI", CurrentURI=srv.url,
                CurrentURIMetaData=srv.artwork.didl(srv.url, None))
    log("Informations du nouveau titre transmises.")


@contextlib.contextmanager
def standard_playback(device, srv):
    """AVTransport uniquement. Le volume et les entrées restent sous contrôle local."""
    mime = device.audio_type()
    device.check_free()
    require(not srv.lock.locked(), "Lecture manuelle déjà en cours.")
    srv.mime = mime
    try:
        device.call("SetAVTransportURI", CurrentURI=srv.url,
                    CurrentURIMetaData=srv.artwork.didl(srv.url, None, mime))
        require(device.owns(srv.url), "La file a changé.")
        device.call("Play", Speed="1")
        yield
    finally:
        try:
            device.release(srv.url)
        finally:
            srv.mime = "audio/wav"


def standard_watch(device, srv, age):
    require(device.owns(srv.url), "Autre file.")
    state = device.state()
    if state == "PLAYING":
        if age > 5:
            require(srv.lock.locked(), "Le lecteur ne demande plus le flux.")
        return True
    require(state == "TRANSITIONING" or (age < 5 and state in ("STOPPED", "NO_MEDIA_PRESENT")),
            "Lecture interrompue sur le lecteur.")
    return None


def session(audio, ip, live, srv, mode, profile, deadline, continuous, cancel, identity=None):
    out = Stream(mode)
    live.current = audio.output = out
    sent = srv.sent
    try:
        # Relier les canaux avant la prise de main du lecteur. Ce délai est tamponné.
        for _ in range(40):
            if audio.route():
                break
            time.sleep(0.1)
        else:
            raise ValueError("Aucune sortie stéréo.")
        if profile == "pioneer":
            device = Pioneer(ip)
            controller = playback(device, srv)
        elif profile == "upnp":
            device = Renderer(ip)
            controller = standard_playback(device, srv)
        else:
            controller = contextlib.nullcontext()
        if identity and profile != "catalogue":
            require(device.identity == identity, "Le lecteur à cette adresse a changé. Relancez la recherche.")
        audio.now()
        srv.artwork.change(audio.item)
        published = srv.artwork.info
        if cancel.is_set():
            return
        with controller:
            start = report = time.monotonic()
            stable = start
            confirmed = False
            pause_start = None
            failures = 0
            while not cancel.is_set() and time.monotonic() < deadline:
                now = audio.now()
                if now is None:
                    failures += 1
                    require(failures < 4, "Perte de la commande Soloist.")
                    time.sleep(0.5)
                    continue
                failures = 0
                state, pos = now
                if state == "idle":
                    log("Spotify a rendu la main.")
                    return "idle"
                if audio.item:
                    srv.artwork.change(audio.item)
                if state != "paused":
                    pause_start = None
                elif profile == "upnp":
                    return "pause"
                elif pause_start is None:
                    pause_start = time.monotonic()
                elif profile == "pioneer" and time.monotonic() - pause_start >= PAUSE_LIMIT:
                    log("Pause prolongée, libération du lecteur.")
                    return "pause"
                require(not srv.closed.is_set() and not out.overflow, "Flux bloqué ou tampon plein.")
                age = time.monotonic() - start
                # La transition peut aussi correspondre à une pause tardive.
                active = False
                if profile == "pioneer":
                    active = watch(device, srv, state == "paused", age)
                elif profile == "upnp":
                    active = standard_watch(device, srv, age)
                if active is not None:
                    stable = time.monotonic()
                require(time.monotonic() - stable < 15, "Transition bloquée.")
                if (profile == "pioneer" and active and state == "playing" and not continuous and
                        published != srv.artwork.info and srv.artwork.info[0] != "DHRSS"):
                    refresh(device, srv)
                    published = srv.artwork.info
                    start = stable = time.monotonic()
                    confirmed = False
                    continue
                if profile == "pioneer" and active and not confirmed:
                    valid = remote(ip, "NFIQSTN") == "WAV/44.1kHz/24bit"
                    log("Pioneer", NET_NAMES.get(device.source()), "WAV/44.1kHz/24bit" if valid else "format à vérifier")
                    confirmed = valid
                if profile == "catalogue" and not srv.lock.locked():
                    log("Fin de la lecture manuelle.")
                    break
                if time.monotonic() >= report:
                    log(state, pos, "ms", "PCM", srv.sent - sent, "octets", "blocs non nuls",
                        out.output_nonzero, "trames de silence ajoutées", out.padded,
                        "GET", srv.requests, "pochettes envoyées", srv.artwork.hits)
                    report = time.monotonic() + 5
                if state in ("playing", "buffering"):
                    audio.route()
                time.sleep(0.75)
    finally:
        live.current = audio.output = None
        log("Fin", "PCM", srv.sent - sent, "octets", "trames reçues", out.real,
            "blocs non nuls", out.nonzero, "émis", out.output_nonzero,
            "silence ajouté", out.padded, "débordement", out.overflow)


def run(ip, mode, profile, seconds, continuous, engine, cancel, name="DHRSS", meter=None, identity=None):
    auto = profile != "catalogue"
    target = reader(ip)
    live = Live()
    live.meter = meter
    deadline = time.monotonic() + seconds if seconds else float("inf")
    with engine() as audio, serve(target, None, live) as srv, \
            publish(target, srv.url, None, Track(srv.url), name) as cat:
        srv.artwork = cat.track
        log("DHRSS prêt", mode, profile)
        report = 0
        # Une session restaurée au démarrage ne doit pas produire de son
        # avant que le récepteur ait été observé au repos.
        blocked = mode == "ecoute" and auto
        while not cancel.is_set() and time.monotonic() < deadline:
            require(not srv.closed.is_set(), "Erreur de diffusion.")
            now = audio.now()
            if now:
                srv.artwork.change(audio.item)
            status = now[0] if now else "attente d’association"
            manual = srv.lock.locked()
            if status in ("paused", "idle"):
                blocked = False
            if time.monotonic() >= report:
                log(status, "catalogue", cat.views, cat.browses, "GET", srv.requests,
                    "lecture manuelle", manual, "démarrage autorisé", not blocked)
                report = time.monotonic() + 15
            if status in ("playing", "buffering") and (manual or auto) and not blocked:
                log("Connexion", "Music Server" if manual else "UPnP automatique")
                reason = None
                try:
                    reason = session(audio, ip, live, srv, mode, "catalogue" if manual else profile,
                                     deadline, continuous, cancel, identity)
                except ERRORS + (subprocess.SubprocessError,) as exc:
                    log("Interruption", type(exc).__name__, str(exc) if type(exc) is ValueError else "")
                # Ne jamais reprendre la main après un arrêt par la télécommande.
                blocked = reason not in ("idle", "pause")
                if mode == "niveau-test" and reason != "pause":
                    break
            time.sleep(0.75)


if __name__ == "__main__":
    import threading
    from audio_engine import BASE, engine, display_name
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--niveau-test", action="store_true", help="Plafond ±2 sur 8 388 608")
    modes.add_argument("--ecouter", action="store_true", help="Niveau fourni par Soloist")
    parser.add_argument("--mode", choices=("catalogue", "upnp", "pioneer"), default="catalogue")
    parser.add_argument("--secondes", type=int, help="Durée facultative du service en secondes")
    parser.add_argument("--continu", action="store_true", help="Garder le flux ouvert entre les titres, sans rafraîchir la façade")
    parser.add_argument("--journal", action="store_true", help="Journal local à taille limitée")
    args = parser.parse_args()
    if args.secondes is None:
        args.secondes = 240 if args.niveau_test else 0
    if args.secondes < 0 or (args.niveau_test and not 5 <= args.secondes <= 540):
        parser.error("Durée non valable. Essais de 5 à 540 secondes.")
    if args.journal:
        handler = RotatingFileHandler(BASE / "service.log", maxBytes=1024*1024, backupCount=1, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%d/%m %H:%M:%S"))
        LOG.addHandler(handler)
        LOG.setLevel(logging.INFO)
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, interrupt)
    try:
        run((BASE / "lecteur").read_text().strip(), "ecoute" if args.ecouter else "niveau-test",
            args.mode, args.secondes, args.continu, engine, threading.Event(), display_name())
    except KeyboardInterrupt:
        log("Arrêt demandé.")
    except ERRORS + (subprocess.SubprocessError,) as exc:
        sys.exit("Arrêt — " + (str(exc) if type(exc) is ValueError else type(exc).__name__))
