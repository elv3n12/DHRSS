#!/usr/bin/env python3
"""Transport HTTP WAV et restitution du lecteur après utilisation."""
import contextlib
import http.client
import http.server
import re
import secrets
import struct
import threading
import time
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from upnp import require

RATE = 44100
FRAME = 6
BPS = RATE * FRAME
STEP = BPS // 20
ERRORS = (OSError, ValueError, ET.ParseError, KeyError, http.client.HTTPException)


def next_write(start, played, count, pending, now):
    """Résorber la réserve accumulée à la réouverture sans altérer les trames."""
    deadline = start + played / BPS
    # Le lecteur cadence le DAC. Avancer uniquement l'envoi HTTP, au maximum
    # de la moitié d'un bloc, en gardant au moins une demi-seconde en réserve.
    advance = max(0, min((pending - BPS // 2) / BPS, count / (2 * BPS), deadline - now))
    return start - advance, max(0, deadline - advance - now)


def header(seconds):
    # Sur un flux non repositionnable, les deux tailles RIFF sont inconnues.
    size = int(seconds * BPS) if seconds is not None else 0xffffffff
    riff = size + 36 if seconds is not None else 0xffffffff
    return struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", riff, b"WAVE", b"fmt ", 16,
                       1, 2, RATE, BPS, FRAME, 24, b"data", size)


def metadata(url, seconds, title="Live 24-bit", artist="", album="", art="", mime="audio/wav"):
    length = "" if seconds is None else (
        f'size="{44 + seconds * BPS}" '
        f'duration="{seconds // 3600}:{seconds // 60 % 60:02}:{seconds % 60:02}.000" ')
    details = "".join(f"<{key}>{escape(text)}</{key}>" for key, text in
                      (("dc:creator", artist), ("upnp:artist", artist), ("upnp:album", album),
                       ("upnp:albumArtURI", art)) if text)
    return ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
            f'<item id="1" parentID="0" restricted="1"><dc:title>{escape(title)}</dc:title>'
            '<upnp:class>object.item.audioItem.musicTrack</upnp:class>'
            f'{details}<res protocolInfo="http-get:*:{mime}:*" {length}sampleFrequency="44100" '
            f'bitsPerSample="24" nrAudioChannels="2">{escape(url)}</res></item></DIDL-Lite>')


def interval(value, total):
    if not value:
        return 0, total
    match = re.fullmatch(r"bytes=([0-9]{1,12})-([0-9]{0,12})", value)
    require(match, "Invalid byte range.")
    first = int(match[1])
    if total is None:
        require(first == 0, "Cannot seek in a continuous stream.")
        return 0, None
    end = min(total, int(match[2]) + 1) if match[2] else total
    require(first < end, "Byte range outside the stream.")
    return first, end


class LocalAudio(http.server.ThreadingHTTPServer):
    allow_reuse_address = False

    def __init__(self, device, seconds, output):
        self.target = device.ip
        self.mime = "audio/wav"
        self.path = "/" + secrets.token_hex(24) + ".wav"
        self.header = header(seconds)
        self.total = None if seconds is None else len(self.header) + seconds * BPS
        self.artwork = None
        self.output = output
        self.lock = threading.Lock()
        self.closed = threading.Event()
        self.paused = threading.Event()
        self.sent = self.requests = 0
        super().__init__((device.local, 0), Handler)
        self.url = f"http://{device.local}:{self.server_port}{self.path}"

    def verify_request(self, request, address):
        return address[0] == self.target

    def handle_error(self, request, client_address):
        self.closed.set()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(4)

    def do_HEAD(self):
        self.serve(False)

    def do_GET(self):
        self.serve(True)

    def serve(self, send):
        srv = self.server
        if srv.artwork and self.path.startswith("/art/"):
            srv.artwork.respond(self, send)
            return
        if not secrets.compare_digest(self.path.encode(), srv.path.encode()):
            self.send_error(404)
            return
        requested = self.headers.get("Range")
        try:
            first, end = interval(requested, srv.total)
            if srv.output and first:
                raise ValueError("Cannot seek during live playback.")
        except ValueError:
            self.send_response(416)
            if srv.total is not None:
                self.send_header("Content-Range", f"bytes */{srv.total}")
            self.end_headers()
            return
        if send and not srv.lock.acquire(blocking=False):
            self.send_error(409)
            return
        try:
            partial = requested and end is not None
            self.send_response(206 if partial else 200)
            self.send_header("Content-Type", srv.mime)
            if end is not None:
                self.send_header("Content-Length", str(end - first))
            self.send_header("Accept-Ranges", "none" if srv.output else "bytes")
            if partial:
                self.send_header("Content-Range", f"bytes {first}-{end - 1}/{srv.total}")
            self.send_header("transferMode.dlna.org", "Streaming")
            self.send_header("Connection", "close")
            self.end_headers()
            if not send:
                return
            srv.requests += 1
            if first < 44:
                self.wfile.write(srv.header[first:end])
                first = 44 if end is None else min(44, end)
            start, played = time.monotonic(), 0
            while (end is None or first < end) and not srv.closed.is_set():
                if srv.paused.is_set():
                    held = time.monotonic()
                    while srv.paused.is_set() and not srv.closed.wait(0.05):
                        pass
                    start += time.monotonic() - held
                    continue
                count = STEP if end is None else min(STEP, end - first)
                data = srv.output(count) if srv.output else bytes(count)
                require(len(data) == count, "Insufficient audio data.")
                self.wfile.write(data)
                srv.sent += count
                meter = getattr(srv.output, "meter", None)
                if meter is not None:
                    meter.observe(data, srv.output.current)
                first += count
                played += count
                if srv.output:
                    stream = getattr(srv.output, "current", None)
                    queued = len(stream.pending) if stream else 0
                    start, delay = next_write(start, played, count, queued, time.monotonic())
                    srv.closed.wait(delay)
        except OSError:
            pass
        finally:
            if send:
                srv.lock.release()


@contextlib.contextmanager
def serve(device, seconds, output=None):
    with LocalAudio(device, seconds, output) as srv:
        worker = threading.Thread(target=srv.serve_forever, daemon=True)
        worker.start()
        try:
            yield srv
        finally:
            srv.closed.set()
            srv.shutdown()
            worker.join(timeout=3)


def restore(device, original, levels, url):
    from pioneer import remote
    if remote(device.ip, "PWRQSTN") != "01":
        return {"source_retablie": False, "interruption": "Player in standby"}
    media = device.call("GetMediaInfo")
    urls = {url}
    if media.get("CurrentURI") not in urls | {""} or media.get("NextURI", "") not in urls | {""}:
        return {"source_retablie": False, "interruption": "New playback queue"}
    owned = media["CurrentURI"] in urls
    if not owned and device.state() not in ("STOPPED", "NO_MEDIA_PRESENT"):
        return {"source_retablie": False, "interruption": "Playback changed"}
    if owned and device.state() not in ("STOPPED", "NO_MEDIA_PRESENT"):
        device.call("Stop")
        time.sleep(0.5)
    if owned and device.call("GetMediaInfo").get("CurrentURI") in urls:
        try:
            device.call("SetAVTransportURI", CurrentURI="", CurrentURIMetaData="")
        except ERRORS:
            pass
    final = device.call("GetMediaInfo")
    return {"source_retablie": device.source() == original,
            "volume_et_muet_identiques": device.levels() == levels,
            "transport_final": device.state(),
            "file_vide": not final.get("CurrentURI") and not final.get("NextURI")}


def synchronize(device, srv, state, paused):
    if paused and state == "PLAYING" and not srv.paused.is_set():
        require(device.call("GetMediaInfo").get("CurrentURI") == srv.url, "Another stream is playing.")
        device.call("Pause")
        srv.paused.set()
    elif not paused and state == "PAUSED_PLAYBACK" and srv.paused.is_set():
        require(device.call("GetMediaInfo").get("CurrentURI") == srv.url, "Another stream is playing.")
        srv.paused.clear()
        device.call("Play", Speed="1")


def interrupt(signum, frame):
    raise KeyboardInterrupt
