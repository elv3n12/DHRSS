"""Catalogue UPnP minimal à une piste en direct, limité à un lecteur du LAN."""
import contextlib
import http.server
import secrets
import socket
import sys
import threading
import time
from types import SimpleNamespace
import uuid
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from upnp import private_ip, require
from wav_stream import metadata

SSDP = ("239.255.255.250", 1900)
SERVER = "Linux/4.4 UPnP/1.0 DHRSS/0.1"
MEDIA = "urn:schemas-upnp-org:device:MediaServer:1"
CD, CM = "ContentDirectory", "ConnectionManager"
TYPES = {name: "urn:schemas-upnp-org:service:" + name + ":1" for name in (CD, CM)}
PROTO = "http-get:*:audio/wav:*"
ACTIONS = {
    CD: {"Browse": ("ObjectID BrowseFlag Filter StartingIndex RequestedCount SortCriteria",
                    "Result NumberReturned TotalMatches UpdateID"),
         "GetSystemUpdateID": ("", "Id"), "GetSearchCapabilities": ("", "SearchCaps"),
         "GetSortCapabilities": ("", "SortCaps")},
    CM: {"GetProtocolInfo": ("", "Source Sink"),
         "GetCurrentConnectionIDs": ("", "ConnectionIDs"),
         "GetCurrentConnectionInfo": ("ConnectionID", "RcsID AVTransportID ProtocolInfo "
                                      "PeerConnectionManager PeerConnectionID Direction Status")}
}


def reader(ip):
    # Aucun contrôle propriétaire ni recherche d'autres appareils.
    target = private_ip(ip)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
        route.connect((target, 1900))
        local = private_ip(route.getsockname()[0])
    require(local != target, "The computer running DHRSS and the player must have different IP addresses.")
    return SimpleNamespace(ip=target, local=local)


def description(uid, label="DHRSS"):
    services = "".join(
        f"<service><serviceType>{kind}</serviceType><serviceId>urn:upnp-org:serviceId:{name}</serviceId>"
        f"<SCPDURL>/{name}.xml</SCPDURL><controlURL>/{name}</controlURL>"
        f"<eventSubURL></eventSubURL></service>" for name, kind in TYPES.items())
    return ('<root xmlns="urn:schemas-upnp-org:device-1-0"><specVersion><major>1</major><minor>0</minor>'
            f'</specVersion><device><deviceType>{MEDIA}</deviceType><friendlyName>{escape(label)}</friendlyName>'
            '<manufacturer>Local</manufacturer><modelName>PCM 24</modelName>'
            f'<UDN>{uid}</UDN><serviceList>{services}</serviceList></device></root>')


def scpd(service):
    root = ET.fromstring('<scpd xmlns="urn:schemas-upnp-org:service-1-0"><specVersion>'
                         '<major>1</major><minor>0</minor></specVersion></scpd>')
    actions = ET.SubElement(root, "actionList")
    variables = ET.SubElement(root, "serviceStateTable")
    seen = set()
    for name, args in ACTIONS[service].items():
        action = ET.SubElement(actions, "action")
        ET.SubElement(action, "name").text = name
        arglist = ET.SubElement(action, "argumentList")
        for direction, fields in zip(("in", "out"), args):
            for arg in fields.split():
                var = "A_ARG_TYPE_" + arg
                entry = ET.SubElement(arglist, "argument")
                ET.SubElement(entry, "name").text = arg
                ET.SubElement(entry, "direction").text = direction
                ET.SubElement(entry, "relatedStateVariable").text = var
                if var not in seen:
                    seen.add(var)
                    kind = "string"
                    if arg in ("StartingIndex", "RequestedCount", "NumberReturned", "TotalMatches", "UpdateID", "Id"):
                        kind = "ui4"
                    elif arg in ("ConnectionID", "PeerConnectionID", "AVTransportID", "RcsID"):
                        kind = "i4"
                    state = ET.SubElement(variables, "stateVariable", sendEvents="no")
                    ET.SubElement(state, "name").text = var
                    ET.SubElement(state, "dataType").text = kind
    return ET.tostring(root, encoding="unicode")


def browse(params, wav, seconds, track=None, label="DHRSS"):
    direct = params["BrowseFlag"] == "BrowseDirectChildren"
    obj = params["ObjectID"]
    require((direct and obj == "0") or (params["BrowseFlag"] == "BrowseMetadata" and obj in ("0", "1")),
            "Unknown object")
    start = int(params.get("StartingIndex", "0"))
    require(start >= 0 and int(params.get("RequestedCount", "0")) >= 0, "Invalid page range")
    doc = (track.didl(wav, seconds) if track and track.info[0] != "DHRSS"
           else metadata(wav, seconds, label + " - Live 24-bit"))
    count = 1
    if direct and start:
        count = 0
        doc = doc.split("<item ", 1)[0] + "</DIDL-Lite>"
    elif not direct and obj == "0":
        doc = (doc.split("<item ", 1)[0] + '<container id="0" parentID="-1" restricted="1" childCount="1">'
               f'<dc:title>{escape(label)}</dc:title><upnp:class>object.container</upnp:class></container></DIDL-Lite>')
    return dict(Result=doc, NumberReturned=count, TotalMatches=1, UpdateID=1)


def reply(service, body, wav, seconds, track=None, label="DHRSS"):
    require(b"<!" not in body and b"\x00" not in body, "XML rejected")
    data = ET.fromstring(body).find("{*}Body")
    require(data is not None and len(data) == 1, "Action required")
    action = data[0]
    name = action.tag.split("}")[-1]
    require(name in ACTIONS[service] and action.tag == f"{{{TYPES[service]}}}{name}", "Unknown action")
    params = {e.tag.split("}")[-1]: e.text or "" for e in action}
    if name == "Browse":
        result = browse(params, wav, seconds, track, label)
    else:
        result = {"GetProtocolInfo": dict(Source=PROTO, Sink=""),
                  "GetCurrentConnectionIDs": dict(ConnectionIDs="0"),
                  "GetCurrentConnectionInfo": dict(RcsID=-1, AVTransportID=-1, ProtocolInfo=PROTO,
                                                   PeerConnectionManager="", PeerConnectionID=-1,
                                                   Direction="Output", Status="OK"),
                  "GetSystemUpdateID": dict(Id=1), "GetSearchCapabilities": dict(SearchCaps=""),
                  "GetSortCapabilities": dict(SortCaps="")}[name]
    fields = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in result.items())
    return ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
            f'<u:{name}Response xmlns:u="{TYPES[service]}">{fields}</u:{name}Response></s:Body></s:Envelope>')


class Catalog(http.server.ThreadingHTTPServer):
    def verify_request(self, request, address):
        request.settimeout(4)
        return address[0] == self.target


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def xml(self, text):
        data = ('<?xml version="1.0" encoding="utf-8"?>' + text).encode()
        self.send_response(200)
        self.send_header("Content-Type", 'text/xml; charset="utf-8"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self):
        if self.path == self.server.descriptor:
            self.server.views += 1
            self.xml(description(self.server.uid, self.server.label))
        elif self.path in ("/ContentDirectory.xml", "/ConnectionManager.xml"):
            self.xml(scpd(self.path[1:-4]))
        else:
            self.send_error(404)

    do_HEAD = do_GET

    def do_POST(self):
        try:
            n = int(self.headers["Content-Length"] or 0)
            require(self.path[1:] in TYPES and 0 < n <= 16384, "Invalid request")
            data = self.rfile.read(n)
            result = reply(self.path[1:], data, self.server.wav, self.server.seconds, self.server.track, self.server.label)
            if "BrowseResponse" in result:
                self.server.browses += 1
            self.xml(result)
        except (KeyError, ValueError, ET.ParseError):
            self.send_error(400)


def announce(sock, srv, event, dest=SSDP, query=None):
    for st in ("upnp:rootdevice", srv.uid, MEDIA, *TYPES.values()):
        if query and query not in ("ssdp:all", st):
            continue
        usn = srv.uid if st == srv.uid else srv.uid + "::" + st
        start = (f"HTTP/1.1 200 OK\r\nEXT:\r\nST: {st}" if query else
                 f"NOTIFY * HTTP/1.1\r\nHOST: {SSDP[0]}:1900\r\nNT: {st}\r\nNTS: ssdp:{event}")
        msg = (f"{start}\r\nUSN: {usn}\r\nCACHE-CONTROL: max-age=120\r\n"
               f"LOCATION: {srv.location}\r\nSERVER: {SERVER}\r\n\r\n")
        sock.sendto(msg.encode("ascii"), dest)


def searches(sock, srv):
    next_send = 0
    while not srv.closed.is_set():
        if time.monotonic() >= next_send:
            announce(sock, srv, "alive")
            next_send = time.monotonic() + 55
        try:
            data, addr = sock.recvfrom(4096)
        except socket.timeout:
            continue
        if addr[0] == srv.target and data.startswith(b"M-SEARCH * HTTP/1.1\r\n"):
            fields = {k.strip().lower(): v.strip() for k, v in
                      (s.split(":", 1) for s in data.decode("latin1").splitlines() if ":" in s)}
            if fields.get("st") and "ssdp:discover" in fields.get("man", "").lower():
                announce(sock, srv, None, addr, fields["st"])
    announce(sock, srv, "byebye")


@contextlib.contextmanager
def publish(device, wav, seconds, track=None, label="DHRSS"):
    with Catalog((device.local, 0), Handler) as srv, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        srv.views = srv.browses = 0
        srv.label = label
        srv.track = track
        srv.target, srv.wav, srv.seconds = device.ip, wav, seconds
        srv.uid = "uuid:" + str(uuid.uuid4())
        srv.descriptor = "/" + secrets.token_hex(12) + ".xml"
        srv.location = f"http://{device.local}:{srv.server_port}{srv.descriptor}"
        srv.closed = threading.Event()
        interface = socket.inet_aton(device.local)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        # Sur macOS, envoyer depuis l’adresse du groupe multicast échoue (EADDRNOTAVAIL).
        if sys.platform == "darwin":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        sock.bind(("" if sys.platform in ("win32", "darwin") else SSDP[0], SSDP[1]))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(SSDP[0]) + interface)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, interface)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        sock.settimeout(0.3)
        threads = [threading.Thread(target=srv.serve_forever, daemon=True),
                   threading.Thread(target=searches, args=(sock, srv), daemon=True)]
        for worker in threads:
            worker.start()
        try:
            yield srv
        finally:
            srv.closed.set()
            srv.shutdown()
            for worker in threads:
                worker.join(timeout=2)
