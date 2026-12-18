"""Un lecteur UPnP de test sans profil constructeur ni service de volume."""
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from infos_piste import Track
import relay
import upnp
import wav_stream

IP = "127.0.0.1"
DESCRIPTION = """<root xmlns="urn:schemas-upnp-org:device-1-0">
<URLBase>{base}/media/</URLBase><device>
<deviceType>urn:schemas-upnp-org:device:MediaRenderer:2</deviceType>
<manufacturer>Example</manufacturer><modelName>Test</modelName>
<serviceList>
<service><serviceType>urn:schemas-upnp-org:service:AVTransport:2</serviceType>
<controlURL>transport</controlURL></service>
<service><serviceType>urn:schemas-upnp-org:service:ConnectionManager:1</serviceType>
<controlURL>/formats</controlURL></service>
</serviceList></device></root>"""


class Endpoint(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        srv = self.server
        body = ET.fromstring(self.rfile.read(int(self.headers["Content-Length"])))
        service, name = self.headers["SOAPACTION"].strip('"').split("#")
        args = {e.tag: e.text or "" for e in body[0][0]}
        srv.actions.append(name)
        reply = {}
        if name == "GetProtocolInfo":
            reply["Sink"] = "http-get:*:audio/x-wav:*"
        elif name == "GetMediaInfo":
            reply.update(CurrentURI=srv.uri, NextURI=srv.next, NrTracks=int(bool(srv.uri)))
        elif name == "GetTransportInfo":
            reply["CurrentTransportState"] = srv.state
        elif name == "SetAVTransportURI":
            srv.uri = args["CurrentURI"]
            if srv.uri:
                srv.meta = ET.fromstring(args["CurrentURIMetaData"])
        elif name == "Play":
            srv.state = "PLAYING"
            url = urlsplit(srv.uri)
            client = http.client.HTTPConnection(url.hostname, url.port, timeout=3)
            try:
                client.request("GET", url.path)
                with client.getresponse() as res:
                    srv.mime = res.getheader("Content-Type")
                    srv.payload = res.read(44 + 12)
            finally:
                client.close()
        elif name == "Stop":
            srv.state = "STOPPED"
        else:
            self.send_error(400)
            return
        data = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in reply.items())
        response = ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
                    f'<u:{name}Response xmlns:u="{service}">{data}</u:{name}Response>'
                    '</s:Body></s:Envelope>').encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)


class Generic(unittest.TestCase):
    def test_select_mime(self):
        self.assertEqual(upnp.wav_type("http-get:*:audio/x-wav:*,http-get:*:audio/WAV:*"), "audio/wav")
        self.assertEqual(upnp.wav_type("http-get:*:*:*"), "audio/wav")
        for value in ("", "http-get:*:audio/flac:*", "rtsp:*:audio/wav:*"):
            with self.assertRaises(ValueError):
                upnp.wav_type(value)

    def test_same_host_and_single_renderer(self):
        base = "http://127.0.0.1:8080"
        xml = DESCRIPTION.format(base=base)
        services, manufacturer, _ = upnp.parse_renderer(ET.fromstring(xml), base, IP)
        self.assertEqual(services["AVTransport"][1], base + "/media/transport")
        self.assertEqual(services["ConnectionManager"][1], base + "/formats")
        self.assertEqual(manufacturer, "Example")
        for bad in (xml.replace(base, "http://other"), xml.replace("transport", "http://other/a"),
                    xml.replace("</root>", "<device><deviceType>urn:schemas-upnp-org:device:"
                                "MediaRenderer:1</deviceType></device></root>")):
            with self.assertRaises(ValueError):
                upnp.parse_renderer(ET.fromstring(bad), base, IP)

    @patch("pioneer.remote", side_effect=AssertionError("Commande propriétaire"))
    def test_control_and_audio(self, remote):
        with ThreadingHTTPServer((IP, 0), Endpoint) as unit:
            base = f"http://{IP}:{unit.server_port}"
            unit.actions, unit.uri, unit.next, unit.state = [], "", "NOT_IMPLEMENTED", "STOPPED"
            device = object.__new__(upnp.Renderer)
            device.ip = IP
            device.services, _, _ = upnp.parse_renderer(ET.fromstring(DESCRIPTION.format(base=base)), base, IP)
            thread = threading.Thread(target=unit.serve_forever, daemon=True)
            thread.start()
            try:
                with wav_stream.serve(SimpleNamespace(ip=IP, local=IP), None, lambda n: b"a"*n) as stream:
                    stream.artwork = Track(stream.url)
                    with relay.standard_playback(device, stream):
                        self.assertTrue(relay.standard_watch(device, stream, 1))
                        self.assertEqual(unit.mime, "audio/x-wav")
                        self.assertEqual(unit.meta.find(".//{*}res").get("protocolInfo"), "http-get:*:audio/x-wav:*")
                        self.assertEqual(unit.payload, wav_stream.header(None) + b"a"*12)
                    self.assertEqual((unit.uri, unit.state), ("", "STOPPED"))
                    self.assertEqual(unit.actions.count("Stop"), 1)
                    self.assertEqual(stream.mime, "audio/wav")
                    remote.assert_not_called()
            finally:
                unit.shutdown()
                thread.join(3)

    def test_busy_or_ownership_lost(self):
        device = object.__new__(upnp.Renderer)
        for current, following in (("elsewhere", ""), ("mine", "queued")):
            with patch.object(device, "call") as call:
                call.side_effect = lambda name: ({"CurrentTransportState": "STOPPED"}
                                                 if name == "GetTransportInfo" else
                                                 {"CurrentURI": current, "NextURI": following, "NrTracks": "1"})
                with self.assertRaises(ValueError):
                    device.check_free()
                device.release("mine")
                self.assertTrue(all(c.args[0].startswith("Get") for c in call.call_args_list))

    def test_ssdp_location(self):
        packet = (b'HTTP/1.1 200 OK\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n'
                  b'LOCATION: http://192.168.10.40:8080/description.xml\r\n\r\n')
        self.assertEqual(upnp.renderer_location(packet, "192.168.10.40"),
                         "http://192.168.10.40:8080/description.xml")
        for invalid in [packet.replace(b"40:8080", b"41:8080"), packet.replace(b"200", b"302"),
                        packet.replace(b"MediaRenderer", b"MediaServer"), packet.replace(b"LOCATION", b"X")]:
            with self.assertRaises(ValueError):
                upnp.renderer_location(invalid, "192.168.10.40")

    @patch("upnp.announcements")
    @patch("upnp.xml_request")
    def test_discovery_uses_descriptions_only(self, query, announcements):
        candidates = [("192.168.10.40", "http://192.168.10.40/desc.xml"),
                      ("192.168.10.41", "http://192.168.10.41/desc.xml")]
        announcements.return_value = candidates
        def respond(ip, url, timeout):
            if ip.endswith(".41"):
                raise OSError()
            text = DESCRIPTION.format(base="http://" + ip).replace("<device>", "<device><friendlyName>Salon</friendlyName>")
            return ET.fromstring(text.replace("Example", "Pioneer").replace("Test", "N-50AE"))
        query.side_effect = respond
        self.assertEqual(upnp.find_players(),
                         [dict(ip="192.168.10.40", model="N-50AE", label="Salon · N-50AE", pioneer=True)])
        self.assertEqual(query.call_count, 2)

    @patch("upnp.xml_request")
    def test_list_player_without_transport_for_manual_mode(self, query):
        xml = DESCRIPTION.format(base="http://192.168.10.40").replace(":AVTransport:", ":Other:")
        query.return_value = ET.fromstring(xml)
        device = upnp.describe_candidate(("192.168.10.40", "http://192.168.10.40/desc.xml"))
        self.assertEqual(device["label"], "Example · Test")
        with self.assertRaises(ValueError):
            upnp.parse_renderer(query.return_value, "http://192.168.10.40/desc.xml", device["ip"])
