"""Client UPnP AV limité à l’adresse choisie par le propriétaire."""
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
            "Choisissez un nom de 1 à 40 caractères, sans tiret initial (63 octets maximum).")
    return name


def private_ip(value):
    addr = ipaddress.IPv4Address(value)
    require(any(addr in ipaddress.ip_network(n) for n in
                ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")), "Adresse hors réseau privé.")
    return str(addr)


def endpoint(url, ip):
    u = urllib.parse.urlsplit(url)
    require(u.scheme == "http" and u.hostname == ip and u.username is None and not u.fragment,
            "URL UPnP hors du lecteur identifié.")
    return u.port or 80, u.path + ("?" + u.query if u.query else "")


def xml_request(ip, url, payload=None, action=None):
    port, path = endpoint(url, ip)
    conn = http.client.HTTPConnection(ip, port, timeout=4)
    try:
        if payload is None:
            conn.request("GET", path)
        else:
            conn.request("POST", path, payload.encode(),
                         {"Content-Type": 'text/xml; charset="utf-8"', "SOAPACTION": f'"{action}"'})
        response = conn.getresponse()
        data = response.read(500001)
        require(len(data) <= 500000 and b"<!DOCTYPE" not in data.upper(), "Réponse XML inattendue.")
        node = ET.fromstring(data)
        code = node.findtext(".//{*}errorCode", "")
        require(response.status == 200 and not code, f"Commande {action}, HTTP {response.status}, UPnP {code}")
        return node
    finally:
        conn.close()


def discover(ip, local):
    search = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
              'MAN: "ssdp:discover"\r\nMX: 2\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n')
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((local, 0))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(local))
        for _ in range(2):
            sock.sendto(search.encode(), ("239.255.255.250", 1900))
            until = time.monotonic() + 3
            while time.monotonic() < until:
                sock.settimeout(max(0.1, until - time.monotonic()))
                try:
                    data, addr = sock.recvfrom(10240)
                except socket.timeout:
                    break
                if addr[0] != ip:
                    continue
                found = re.search(r"^location: *(.*)", data.decode("latin1"), re.I | re.M)
                if not found:
                    continue
                url = found[1].strip()
                root = xml_request(ip, url)
                return parse_renderer(root, url, ip)
    raise ValueError("Aucun MediaRenderer UPnP à cette adresse. Essayer le mode catalogue.")


def parse_renderer(root, url, ip):
    # Ne pas combiner des services appartenant à des zones différentes.
    devices = [d for d in root.iterfind(".//{*}device")
               if re.fullmatch(r"urn:schemas-upnp-org:device:MediaRenderer:[1-9][0-9]*",
                               d.findtext("{*}deviceType", ""))]
    require(len(devices) == 1, "Lecteur UPnP absent ou plusieurs zones. Utiliser le catalogue.")
    dev = devices[0]
    base = root.findtext("{*}URLBase") or url
    endpoint(base, ip)
    services = {}
    for item in dev.findall("{*}serviceList/{*}service"):
        kind = item.findtext("{*}serviceType", "")
        match = re.fullmatch(r"urn:schemas-upnp-org:service:(\w+):[1-9][0-9]*", kind)
        if match and match[1] in ACTIONS:
            path = item.findtext("{*}controlURL")
            require(path and match[1] not in services, "Déclaration de service ambiguë.")
            control = urllib.parse.urljoin(base, path)
            endpoint(control, ip)
            services[match[1]] = kind, control
    require({"AVTransport", "ConnectionManager"} <= services.keys(),
            "Services AVTransport ou ConnectionManager absents. Utiliser le catalogue.")
    return services, dev.findtext("{*}manufacturer", ""), dev.findtext("{*}modelName", "")


def wav_type(sink):
    types = set()
    for entry in sink.lower().split(","):
        fields = entry.strip().split(":", 3)
        if len(fields) == 4 and fields[0] == "http-get":
            types.add(fields[2].split(";", 1)[0].strip())
    for mime in ("audio/wav", "audio/x-wav"):
        if mime in types:
            return mime
    if "*" in types or "audio/*" in types:
        return "audio/wav"
    raise ValueError("Aucun format WAV annoncé sur HTTP. Essayer le catalogue.")


def empty_next(media):
    return media.get("NextURI", "") in ("", "NOT_IMPLEMENTED")


class Renderer:
    def __init__(self, ip):
        self.ip = private_ip(ip)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
            route.connect((self.ip, 1900))
            self.local = private_ip(route.getsockname()[0])
        require(self.local != self.ip, "Adresses du relais et du lecteur identiques.")
        self.services, self.manufacturer, self.model = discover(self.ip, self.local)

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
        require(reply is not None, f"Réponse {name} absente.")
        return {e.tag.split("}")[-1]: e.text or "" for e in reply}

    def state(self):
        return self.call("GetTransportInfo")["CurrentTransportState"]

    def audio_type(self):
        return wav_type(self.call("GetProtocolInfo").get("Sink", ""))

    def check_free(self):
        require(self.state() in ("STOPPED", "NO_MEDIA_PRESENT"), "Transport déjà occupé.")
        media = self.call("GetMediaInfo")
        require(media.get("NrTracks") == "0" and media.get("CurrentURI") == "" and empty_next(media),
                "Une file de lecture est chargée ou son état est inconnu.")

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
    print("Lecteur", "".join(c for c in label if c.isprintable())[:128])
    print("Format annoncé", unit.audio_type())
    unit.check_free()
    print("Transport UPnP libre. Vérifier manuellement l’entrée active sur l’ampli.")
    print("La lecture d’un WAV 24 bits sans durée reste à tester sur ce modèle.")
