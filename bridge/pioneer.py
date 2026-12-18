"""Profil complémentaire du N-50AE, avec contrôle de la source par eISCP."""
import socket
import struct
import time
import xml.etree.ElementTree as ET

from upnp import Renderer, require

NET_NAMES = {"27": "M.Server", "2B": "Network"}


def read_exact(sock, count):
    data = bytearray()
    while len(data) < count:
        block = sock.recv(count - len(data))
        require(block, "Incomplete eISCP response.")
        data.extend(block)
    return bytes(data)


def remote(ip, command):
    # Le N-50AE peut fermer une deuxième connexion d'état pendant la première.
    # Seules les demandes de lecture courtes sont rejouables.
    require(command in {"NRIQSTN", "SLIQSTN", "PWRQSTN", "NSTQSTN", "NFIQSTN"},
            "Remote command not allowed.")
    for delay in (0.18, 0.35):
        try:
            return _remote(ip, command)
        except (OSError, ValueError):
            time.sleep(delay)
    return _remote(ip, command)


def _remote(ip, command):
    msg = b"!1" + command.encode() + b"\r"
    with socket.create_connection((ip, 60128), timeout=3) as sock:
        sock.sendall(struct.pack("!4sIIB3x", b"ISCP", 16, len(msg), 1) + msg)
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            magic, head, size, version = struct.unpack("!4sIIB3x", read_exact(sock, 16))
            require((magic, head, version) == (b"ISCP", 16, 1) and 0 < size < 500000,
                    "Unexpected eISCP frame.")
            result = read_exact(sock, size).rstrip(b"\0\x1a\r\n")
            if result.startswith(msg[:5]):
                return result[5:].decode(errors="replace")
    raise ValueError("The player did not respond to the remote command.")


def identify(unit):
    """Confirmer le modèle et les sources sans changer l’état du lecteur."""
    require(unit.model == "N-50AE" and "Pioneer" in unit.manufacturer
            and "RenderingControl" in unit.services, "Unexpected UPnP model.")
    info = ET.fromstring(remote(unit.ip, "NRIQSTN"))
    require(info.findtext(".//model") == "N-50AE", "The eISCP model does not match.")
    return info


class Pioneer(Renderer):
    def __init__(self, ip):
        super().__init__(ip)
        info = identify(self)
        self.firmware = info.findtext(".//firmwareversion", "")
        self.sources = {e.get("id", "").upper(): e.get("name") for e in info.iter("selector")}

    def source(self):
        return remote(self.ip, "SLIQSTN").upper()

    def levels(self):
        return (self.call("GetVolume")["CurrentVolume"], self.call("GetMute")["CurrentMute"])

    def preflight(self):
        require(remote(self.ip, "PWRQSTN") == "01", "Turn on your player and select Network.")
        current = self.source()
        permitted = NET_NAMES
        require(current in permitted and self.sources.get(current) == permitted[current],
                "Input unavailable. Choose an idle input from " + ", ".join(permitted.values()))
        require(remote(self.ip, "NSTQSTN").startswith("S"), "The network service is already busy.")
        self.check_free()
        require(self.audio_type() == "audio/wav", "WAV is unavailable on this model.")
        return current, self.levels()
