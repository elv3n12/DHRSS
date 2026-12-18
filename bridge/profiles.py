"""Résolution du profil de bureau, indépendante de Tk et du moteur audio."""
from dataclasses import dataclass
import http.client
import time
from xml.etree import ElementTree as ET

from pioneer import identify
from upnp import Renderer, require, wav_type

LABELS = {
    "auto": "Automatic (recommended)",
    "catalogue": "Music Server · manual start",
    "upnp": "Standard UPnP · auto-start",
    "pioneer": "Pioneer N-50AE · artwork and track info",
    "continu": "Pioneer N-50AE · continuous playback",
}
PROBE_ERRORS = (ValueError, KeyError, OSError, ET.ParseError, http.client.HTTPException)


@dataclass(frozen=True)
class Detection:
    family: str = "catalogue"
    identity: str = ""
    reason: str = ""

    @property
    def allowed(self):
        modes = ["auto", "catalogue"]
        if self.family in ("upnp", "pioneer"):
            modes.append("upnp")
        if self.family == "pioneer":
            modes.extend(("pioneer", "continu"))
        return modes


def probe(ip):
    """Lire le format et le transport. Un lecteur occupé garde ses capacités."""
    try:
        unit = Renderer(ip)
    except PROBE_ERRORS:
        return Detection(reason="UPnP control is unavailable")
    try:
        mime = wav_type(unit.call("GetProtocolInfo").get("Sink", ""), allow_wildcard=False)
    except PROBE_ERRORS:
        return Detection(identity=unit.identity, reason="WAV support could not be confirmed")
    try:
        require(unit.state() in ("STOPPED", "NO_MEDIA_PRESENT", "PLAYING", "PAUSED_PLAYBACK",
                                 "TRANSITIONING"), "Unknown playback state.")
        media = unit.call("GetMediaInfo")
        require("CurrentURI" in media and media.get("NrTracks", "").isdigit(), "Unknown queue state.")
    except PROBE_ERRORS:
        return Detection(identity=unit.identity, reason="Playback control could not be confirmed")
    if unit.model == "N-50AE" and "Pioneer" in unit.manufacturer and mime == "audio/wav":
        try:
            info = identify(unit)
            if any(s.get("id", "").upper() == "2B" and s.get("name") == "Network"
                   for s in info.iter("selector")):
                return Detection("pioneer", unit.identity)
        except PROBE_ERRORS:
            pass
    return Detection("upnp", unit.identity)


def detect_for_start(ip, previous):
    """Retry a saved automatic player while the local network becomes available."""
    old = previous.get("mode")
    for wait in (0, 1, 3):
        if wait:
            time.sleep(wait)
        result = probe(ip)
        if previous.get("identity") and result.identity and previous["identity"] != result.identity:
            return result
        if old not in ("pioneer", "continu", "upnp") or old in result.allowed:
            break
    return result


@dataclass(frozen=True)
class Choice:
    profile: str = "auto"
    autoplay: bool = False
    covers: bool = True

    def mode(self, detected):
        require(self.profile in detected.allowed, "This profile is unavailable for this player.")
        if self.profile != "auto":
            return self.profile
        if not self.autoplay or detected.family == "catalogue":
            return "catalogue"
        if detected.family == "pioneer":
            return "pioneer" if self.covers else "continu"
        return "upnp"

    def settings(self, detected):
        return dict(profile=self.profile, autoplay=self.autoplay, covers=self.covers,
                    mode=self.mode(detected), identity=detected.identity)


def restore(detected, saved):
    """Migrer les quatre anciens modes sans autoriser un autre ampli par erreur."""
    default = Choice(autoplay=detected.family == "pioneer")
    if not saved:
        return default
    if saved.get("identity") and saved["identity"] != detected.identity:
        return Choice()
    old = saved.get("mode")
    if "profile" not in saved:
        if old in ("pioneer", "continu"):
            return Choice(autoplay=detected.family == "pioneer", covers=old == "pioneer")
        if old == "upnp" and "upnp" in detected.allowed:
            return Choice(autoplay=True)
        return Choice() if old == "catalogue" else default
    profile = saved["profile"]
    if profile not in detected.allowed or (old in ("pioneer", "continu") and detected.family != "pioneer"):
        return Choice()
    return Choice(profile, saved.get("autoplay") is True, saved.get("covers", True) is True)
