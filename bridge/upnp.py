"""Client UPnP AV limité à l’adresse choisie par le propriétaire."""
import concurrent.futures
import hashlib
import http.client
import ipaddress
import re
import socket
import time
import urllib.parse
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

ACTIONS = {"AVTransport": ("GetMediaInfo", "GetTransportInfo",
                           "SetAVTransportURI", "Play", "Pause", "Stop"),
           "RenderingControl": ("GetMute", "GetVolume"),
           "ConnectionManager": ("GetProtocolInfo",)}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def bridge_name(value):
    name = value.strip()
    require(0 < len(name) <= 40 and len(name.encode("utf-8")) <= 63
            and name.isprintable() and not name.startswith("-"),
            "Use 1–40 characters (up to 63 bytes). The name cannot start with a hyphen.")
    return name


def private_ip(value):
    addr = ipaddress.IPv4Address(value)
    require(any(addr in ipaddress.ip_network(n) for n in
                ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")), "Use a private IPv4 address.")
    return str(addr)


def endpoint(url, ip):
    u = urllib.parse.urlsplit(url)
    require(u.scheme == "http" and u.hostname == ip and u.username is None and not u.fragment,
            "The UPnP address does not match the selected player.")
    return u.port or 80, u.path + ("?" + u.query if u.query else "")


def xml_request(ip, url, payload=None, action=None, timeout=4):
    port, path = endpoint(url, ip)
    conn = http.client.HTTPConnection(ip, port, timeout=timeout)
    try:
        if payload is None:
            conn.request("GET", path)
        else:
            conn.request("POST", path, payload.encode(),
                         {"Content-Type": 'text/xml; charset="utf-8"', "SOAPACTION": f'"{action}"'})
        response = conn.getresponse()
        data = response.read(500001)
        require(len(data) <= 500000 and b"<!DOCTYPE" not in data.upper(), "Unexpected XML response.")
        node = ET.fromstring(data)
        code = node.findtext(".//{*}errorCode", "")
        require(response.status == 200 and not code, f"Command {action}, HTTP {response.status}, UPnP {code}")
        return node
    finally:
        conn.close()


TARGET = "urn:schemas-upnp-org:device:MediaRenderer:1"
MULTICAST = ("239.255.255.250", 1900)
SEARCH = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
          'MAN: "ssdp:discover"\r\nMX: 2\r\nST: ' + TARGET + "\r\n\r\n").encode("ascii")


def renderer_location(data, ip):
    private_ip(ip)
    lines = data.decode("latin1").splitlines()
    require(lines and re.match(r"^HTTP/1\.[01] 200\b", lines[0]), "Invalid SSDP response.")
    fields = {k.lower().strip(): v.strip() for k, v in
              (s.split(":", 1) for s in lines[1:] if ":" in s)}
    require(re.fullmatch(r"urn:schemas-upnp-org:device:MediaRenderer:[1-9][0-9]*",
                         fields.get("st", ""), re.I), "This device is not a UPnP media renderer.")
    url = fields.get("location", "")
    endpoint(url, ip)
    return url


def announcements(local="", target=None, wait=2.6):
    """Une requête de découverte UPnP. Aucune commande de lecture ni balayage IP."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((local, 0))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        if local:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(local))
        sock.sendto(SEARCH, MULTICAST)
        until = time.monotonic() + wait
        seen = set()
        while time.monotonic() < until and len(seen) < 32:
            sock.settimeout(max(0.05, until - time.monotonic()))
            try:
                data, (ip, _) = sock.recvfrom(10240)
            except socket.timeout:
                return
            if (target and ip != target) or ip in seen:
                continue
            try:
                url = renderer_location(data, ip)
            except ValueError:
                continue
            seen.add(ip)
            yield ip, url


def description_name(value):
    return "".join(c for c in value if c.isprintable())[:64].strip()


def describe_candidate(candidate):
    ip, url = candidate
    try:
        root = xml_request(ip, url, timeout=1.8)
        # Garder le lecteur dans la liste même s’il ne propose pas de télécommande.
        unit = renderer_device(root)
        manufacturer = unit.findtext("{*}manufacturer", "")
        model = unit.findtext("{*}modelName", "")
        name = description_name(unit.findtext("{*}friendlyName", ""))
        model = description_name(model)
        label = name or description_name(manufacturer)
        if model and model.casefold() not in label.casefold():
            label = (label + " · " + model).strip(" ·")
        return {"ip": ip, "label": label or "UPnP player", "model": model,
                "pioneer": model == "N-50AE" and "Pioneer" in manufacturer}
    except (ValueError, OSError, ET.ParseError, http.client.HTTPException, StopIteration):
        return None


def find_players():
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        tasks = [pool.submit(describe_candidate, item) for item in announcements()]
        players = [t.result() for t in tasks]
    return sorted((p for p in players if p), key=lambda p: (p["label"].casefold(), p["ip"]))


def discover(ip, local):
    for _ in range(2):
        for _, url in announcements(local, ip, wait=3):
            root = xml_request(ip, url)
            services, manufacturer, model = parse_renderer(root, url, ip)
            udn = renderer_device(root).findtext("{*}UDN", "")
            identity = hashlib.sha256("\0".join((manufacturer, model, udn)).encode()).hexdigest()
            return services, manufacturer, model, identity
    raise ValueError("No UPnP player found at this address. Try Music Server.")


def renderer_device(root):
    # Ne pas combiner des services appartenant à des zones différentes.
    devices = [d for d in root.iterfind(".//{*}device")
               if re.fullmatch(r"urn:schemas-upnp-org:device:MediaRenderer:[1-9][0-9]*",
                               d.findtext("{*}deviceType", ""))]
    require(len(devices) == 1, "No player or multiple zones detected. Use Music Server.")
    return devices[0]


def parse_renderer(root, url, ip):
    dev = renderer_device(root)
    base = root.findtext("{*}URLBase") or url
    endpoint(base, ip)
    services = {}
    for item in dev.findall("{*}serviceList/{*}service"):
        kind = item.findtext("{*}serviceType", "")
        match = re.fullmatch(r"urn:schemas-upnp-org:service:(\w+):[1-9][0-9]*", kind)
        if match and match[1] in ACTIONS:
            path = item.findtext("{*}controlURL")
            require(path and match[1] not in services, "Ambiguous service description.")
            control = urllib.parse.urljoin(base, path)
            endpoint(control, ip)
            services[match[1]] = kind, control
    require({"AVTransport", "ConnectionManager"} <= services.keys(),
            "AVTransport or ConnectionManager unavailable. Use Music Server.")
    return services, dev.findtext("{*}manufacturer", ""), dev.findtext("{*}modelName", "")


def wav_type(sink, *, allow_wildcard=True):
    types = set()
    for entry in sink.lower().split(","):
        fields = entry.strip().split(":", 3)
        if len(fields) == 4 and fields[0] == "http-get":
            types.add(fields[2].split(";", 1)[0].strip())
    for mime in ("audio/wav", "audio/x-wav"):
        if mime in types:
            return mime
    if allow_wildcard and ("*" in types or "audio/*" in types):
        return "audio/wav"
    raise ValueError("No WAV support advertised over HTTP. Try Music Server.")


def empty_next(media):
    return media.get("NextURI", "") in ("", "NOT_IMPLEMENTED")


class Renderer:
    def __init__(self, ip):
        self.ip = private_ip(ip)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
            route.connect((self.ip, 1900))
            self.local = private_ip(route.getsockname()[0])
        require(self.local != self.ip, "The computer running DHRSS and the player must have different IP addresses.")
        self.services, self.manufacturer, self.model, self.identity = discover(self.ip, self.local)

    def call(self, name, **params):
        svc = next(key for key, actions in ACTIONS.items() if name in actions)
        kind, url = self.services[svc]
        args = {} if svc == "ConnectionManager" else {"InstanceID": "0"}
        if svc == "RenderingControl":
            args["Channel"] = "Master"
        args.update(params)
        body = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in args.items())
        soap = ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
                f'<u:{name} xmlns:u="{kind}">{body}</u:{name}></s:Body></s:Envelope>')
        tree = xml_request(self.ip, url, soap, kind + "#" + name)
        reply = tree.find(f".//{{*}}{name}Response")
        require(reply is not None, f"No response to {name}.")
        return {e.tag.split("}")[-1]: e.text or "" for e in reply}

    def state(self):
        return self.call("GetTransportInfo")["CurrentTransportState"]

    def audio_type(self):
        return wav_type(self.call("GetProtocolInfo").get("Sink", ""))

    def check_free(self):
        require(self.state() in ("STOPPED", "NO_MEDIA_PRESENT"), "The player is already busy.")
        media = self.call("GetMediaInfo")
        require(media.get("NrTracks") == "0" and media.get("CurrentURI") == "" and empty_next(media),
                "The playback queue is in use or its status is unknown.")

    def owns(self, url):
        media = self.call("GetMediaInfo")
        return media.get("CurrentURI") == url and empty_next(media)

    def release(self, url):
        # Une télécommande peut changer de source entre deux appels SOAP.
        if self.state() not in ("STOPPED", "NO_MEDIA_PRESENT") and self.owns(url):
            self.call("Stop")
        if self.state() in ("STOPPED", "NO_MEDIA_PRESENT") and self.owns(url):
            self.call("SetAVTransportURI", CurrentURI="", CurrentURIMetaData="")


def diagnose(ip):
    unit = Renderer(ip)
    # Le constructeur et le modèle proviennent d’un document XML du réseau.
    label = " ".join((unit.manufacturer, unit.model))
    print("Player", "".join(c for c in label if c.isprintable())[:128])
    print("Advertised format", unit.audio_type())
    unit.check_free()
    print("UPnP playback is available. Check the active input on your amplifier.")
    print("Live 24-bit WAV playback still needs testing on this player.")

if __name__ == "__main__":
    players = find_players()
    for player in players:
        print(player["label"], "•", player["ip"])
    if not players:
        print("No UPnP players found. Check your local network or use manual mode.")
