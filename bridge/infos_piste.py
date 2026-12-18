"""Métadonnées Soloist et pochette JPEG en mémoire pour le lecteur autorisé."""
import http.client
import re
import secrets
import threading
from urllib.parse import urlsplit

from wav_stream import metadata

COVER = re.compile(r"https://i\.scdn\.co(/image/[a-f0-9]{40})")
LIMIT = 1024 * 1024


def clean(text):
    if not isinstance(text, str):
        return ""
    return "".join(ch for ch in text if ch.isprintable())[:256].strip()


def name(entity):
    data = (entity or {}).get("decorations") or {}
    return clean((data.get("identity") or {}).get("name"))


def extract(item):
    data = item.get("decorations") or {}
    creators = [name(entry.get("entity")) for entry in data.get("creators") or [] if isinstance(entry, dict)]
    parent = (data.get("parent") or {}).get("entity")
    images = (data.get("visual_identity") or {}).get("cover") or []
    choices = {}
    for entry in images:
        if isinstance(entry, dict) and isinstance(entry.get("url"), str):
            match = COVER.fullmatch(entry["url"])
            if match:
                choices[entry.get("size")] = match[1]
    path = next((choices[k] for k in ("default", "small", "large", "xlarge") if k in choices), "")
    return name(item) or "DHRSS", clean(", ".join(filter(None, creators))), name(parent), path


def jpeg(path):
    if not COVER.fullmatch("https://i.scdn.co" + path):
        return None
    conn = http.client.HTTPSConnection("i.scdn.co", timeout=3)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        if response.status != 200 or response.getheader("Content-Type", "").split(";")[0] != "image/jpeg":
            return None
        data = response.read(LIMIT+1)
        if len(data) <= LIMIT and data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"):
            return data
    except (OSError, http.client.HTTPException):
        return None
    finally:
        conn.close()
    return None


class Track:
    def __init__(self, url):
        self.base = "http://" + urlsplit(url).netloc
        self.lock = threading.Lock()
        self.info = extract({})
        self.path = ""
        self.image = None
        self.hits = 0

    def change(self, item):
        info = extract(item or {})
        with self.lock:
            if info == self.info:
                return False
            if info[3] != self.info[3]:
                self.image = None
                self.path = "/art/" + secrets.token_hex(18) + ".jpg" if info[3] else ""
            self.info = info
        return True

    def didl(self, url, seconds, mime="audio/wav"):
        with self.lock:
            title, artist, album, _ = self.info
            art = self.base + self.path if self.path else ""
        return metadata(url, seconds, title, artist, album, art, mime)

    def respond(self, handler, send):
        with self.lock:
            path, src, data = self.path, self.info[3], self.image
        if not path or path != handler.path:
            handler.send_error(404)
            return
        if not data:
            # Aucun accès au réseau dans le fil audio. Ne suivre aucune redirection.
            data = jpeg(src)
            if not data:
                handler.send_error(502)
                return
            with self.lock:
                if self.path == path:
                    self.image = data
        try:
            handler.send_response(200)
            handler.send_header("Content-Type", "image/jpeg")
            handler.send_header("Content-Length", str(len(data)))
            handler.send_header("Cache-Control", "private, no-store")
            handler.end_headers()
            if send:
                handler.wfile.write(data)
                with self.lock:
                    self.hits += 1
        except OSError:
            pass
