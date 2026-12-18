import contextlib
import json
import http.client
import struct
import socket
import threading
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
import xml.etree.ElementTree as ET

import audio_engine
import relay as nas
import infos_piste
import demarrage_nas
import pioneer
import upnp
import serveur_musique as dms
from wav_stream import BPS, STEP, Handler, header, serve


class MusicServer(unittest.TestCase):
    url = "http://127.0.0.1:8080/a.wav"

    def test_description(self):
        text = ET.fromstring(dms.description("uuid:abc"))
        self.assertEqual(text.findtext(".//{*}friendlyName"), "DHRSS")
        self.assertEqual(text.findtext(".//{*}deviceType"), dms.MEDIA)
        for service in dms.TYPES:
            actions = ET.fromstring(dms.scpd(service)).findall(".//{*}action/{*}name")
            self.assertEqual({e.text for e in actions}, set(dms.ACTIONS[service]))

    def test_didl(self):
        request = f"""<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">
        <s:Body><u:Browse xmlns:u="{dms.TYPES[dms.CD]}"><ObjectID>0</ObjectID>
        <BrowseFlag>BrowseDirectChildren</BrowseFlag><StartingIndex>0</StartingIndex>
        <RequestedCount>0</RequestedCount></u:Browse></s:Body></s:Envelope>""".encode()
        response = ET.fromstring(dms.reply(dms.CD, request, self.url, 7200))
        data = ET.fromstring(response.findtext(".//Result")).find(".//{*}res")
        self.assertEqual(data.text, self.url)
        self.assertEqual(data.get("protocolInfo"), "http-get:*:audio/wav:*")
        self.assertEqual(data.get("duration"), "2:00:00.000")
        self.assertEqual(int(data.get("size")), 44 + BPS * 7200)
        self.assertEqual(data.get("bitsPerSample"), "24")
        self.assertEqual(data.get("sampleFrequency"), "44100")
        self.assertEqual(len(header(7200)), 44)
        live = ET.fromstring(dms.reply(dms.CD, request, self.url, None))
        track = ET.fromstring(live.findtext(".//Result")).find(".//{*}res")
        self.assertIsNone(track.get("size"))
        self.assertIsNone(track.get("duration"))

    def test_infinite_http(self):
        device = SimpleNamespace(ip="127.0.0.1", local="127.0.0.1")
        with serve(device, None, bytes) as srv:
            with contextlib.closing(http.client.HTTPConnection(device.ip, srv.server_port, timeout=3)) as c:
                c.request("GET", srv.path, headers={"Range": "bytes=0-"})
                res = c.getresponse()
                self.assertEqual(res.status, 200)
                self.assertIsNone(res.getheader("Content-Length"))
                self.assertIsNone(res.getheader("Content-Range"))
                self.assertEqual(res.getheader("Connection"), "close")
                data = res.read(44)
                for off in (4, 40):
                    self.assertEqual(struct.unpack_from("<I", data, off)[0], 0xffffffff)
                self.assertEqual(len(res.read(STEP*2)), STEP*2)
                self.assertGreaterEqual(srv.sent, STEP)

    def test_six_hours_without_clock_or_storage(self):
        # Exercer la boucle d'envoi réelle. Simuler l'horloge et compter
        # les octets au lieu d'écrire plus de cinq gigaoctets.
        limit = BPS * 6 * 3600
        packet = bytes(STEP)
        class Output:
            written = 0

            def write(self, data):
                self.written += len(data)

        class Clock:
            seconds = 0

            def is_set(self):
                return srv.sent >= limit

            def wait(self, delay):
                self.seconds += delay

        clock = Clock()
        srv = SimpleNamespace(artwork=None, mime="audio/wav", path="/test.wav", output=lambda n: packet,
                              total=None, header=header(None), closed=clock,
                              paused=threading.Event(), sent=0, requests=0, lock=threading.Lock())
        h = object.__new__(Handler)
        h.server, h.path, h.headers, h.wfile = srv, srv.path, {}, Output()
        h.send_response, h.send_header, h.end_headers = Mock(), Mock(), Mock()
        with patch("wav_stream.time.monotonic", lambda: clock.seconds):
            h.serve(True)
        self.assertEqual(clock.seconds, 21600)
        self.assertEqual(srv.requests, 1)
        self.assertEqual(srv.sent, 5715360000)
        self.assertEqual(h.wfile.written, 5715360044)
        self.assertFalse(srv.lock.locked())

    @patch("infos_piste.jpeg", return_value=b"\xff\xd8JPEG\xff\xd9")
    def test_image_and_names(self, get):
        def entity(value):
            return {"entity": {"decorations": {"identity": {"name": value}}}}
        uri = "https://i.scdn.co/image/" + "f"*40
        item = {"decorations": {"identity": {"name": "A < B & C"}, "parent": entity("Étude"),
                                "creators": [entity("X"), entity("Y")], "visual_identity": {
                                    "cover": [{"size": "default", "url": uri}]}}}
        device = SimpleNamespace(ip="127.0.0.1", local="127.0.0.1")
        with serve(device, None, bytes) as srv:
            t = srv.artwork = infos_piste.Track(srv.url)
            self.assertTrue(t.change(item))
            self.assertFalse(t.change(item))
            doc = ET.fromstring(t.didl(srv.url, None))
            self.assertEqual(doc.findtext(".//{*}title"), "A < B & C")
            self.assertEqual(doc.findtext(".//{*}artist"), "X, Y")
            self.assertEqual(doc.findtext(".//{*}album"), "Étude")
            self.assertEqual(doc.findtext(".//{*}albumArtURI"), t.base + t.path)
            path = t.path
            for code in (200, 200, 404):
                with contextlib.closing(http.client.HTTPConnection(device.ip, srv.server_port, timeout=3)) as c:
                    c.request("GET", path)
                    reply = c.getresponse()
                    self.assertEqual(reply.status, code)
                    reply.read()
                if t.hits == 2:
                    t.change({})
            get.assert_called_once()

    def test_only_spotify_images(self):
        for uri in ("http://i.scdn.co/image/"+"a"*40, "https://127.0.0.1/", "https://i.scdn.co/image/../x"):
            item = {"decorations": {"visual_identity": {"cover": [{"size": "default", "url": uri}]}}}
            self.assertEqual(infos_piste.extract(item)[-1], "")

    def test_pagination(self):
        params = dict(BrowseFlag="BrowseDirectChildren", ObjectID="0", StartingIndex="1")
        page = dms.browse(params, self.url, 30)
        self.assertEqual((page["NumberReturned"], page["TotalMatches"]), (0, 1))
        self.assertEqual(len(ET.fromstring(page["Result"])), 0)
        params.update(BrowseFlag="BrowseMetadata", StartingIndex="0")
        root = ET.fromstring(dms.browse(params, self.url, 30)["Result"])[0]
        self.assertEqual(root.get("childCount"), "1")
        params["ObjectID"] = "1"
        track = ET.fromstring(dms.browse(params, self.url, 30)["Result"])[0]
        self.assertEqual(track.get("parentID"), "0")
        params["ObjectID"] = "2"
        with self.assertRaises(ValueError):
            dms.browse(params, self.url, 30)

    def test_private(self):
        for addr in ("127.0.0.1", "203.0.113.1", "169.254.1.1", "localhost", "::1", "224.0.0.1"):
            with self.assertRaises(ValueError):
                upnp.private_ip(addr)
        self.assertEqual(upnp.private_ip("192.168.10.11"), "192.168.10.11")
        with self.assertRaises(ValueError):
            dms.reply(dms.CD, b"<!DOCTYPE test><test/>", self.url, 20)
        with dms.Catalog(("127.0.0.1", 0), dms.Handler) as catalog:
            catalog.target = "127.0.0.1"
            with socket.socket() as request:
                self.assertTrue(catalog.verify_request(request, ("127.0.0.1", 10)))
                self.assertFalse(catalog.verify_request(request, ("127.0.0.2", 10)))

    def test_ssdp(self):
        sock = Mock()
        srv = SimpleNamespace(uid="uuid:one", location=self.url)
        addr = ("127.0.0.1", 7000)
        dms.announce(sock, srv, None, addr, dms.MEDIA)
        packet, target = sock.sendto.call_args.args
        self.assertEqual(target, addr)
        self.assertIn(b"ST: urn:schemas-upnp-org:device:MediaServer:1\r\n", packet)
        self.assertIn(b"USN: uuid:one::", packet)
        sock.sendto.assert_called_once()
        dms.announce(sock, srv, None, addr, "other")
        sock.sendto.assert_called_once()


class Transport(unittest.TestCase):
    def test_no_refresh_of_other_song(self):
        device = Mock()
        device.source.return_value = "2B"
        device.call.return_value = {"CurrentURI": "elsewhere"}
        with self.assertRaises(ValueError):
            nas.refresh(device, Mock())
        device.call.assert_called_once_with("GetMediaInfo")

    def test_refresh_only_metadata(self):
        srv = Mock(url="http://127.0.0.1:8080/stream.wav")
        srv.artwork = infos_piste.Track(srv.url)
        srv.artwork.change({"decorations": {"identity": {"name": "Deuxième titre"}}})
        device = Mock()
        device.state.return_value = "PLAYING"
        device.source.return_value = "2B"
        device.call.return_value = {"CurrentURI": srv.url}
        with patch("relay.log"):
            nas.refresh(device, srv)
        self.assertEqual([x.args[0] for x in device.call.call_args_list],
                         ["GetMediaInfo", "SetAVTransportURI"])
        self.assertEqual(device.call.call_args.kwargs["CurrentURI"], srv.url)
        self.assertIn("Deuxième titre", device.call.call_args.kwargs["CurrentURIMetaData"])

    @patch("pioneer.time.sleep")
    @patch("pioneer._remote")
    def test_retry_queries_only(self, remote, sleep):
        remote.side_effect = [ValueError(), "Sxx"]
        self.assertEqual(pioneer.remote("127.0.0.1", "NSTQSTN"), "Sxx")
        with self.assertRaises(ValueError):
            pioneer.remote("127.0.0.1", "SLI45")
        self.assertEqual(remote.call_count, 2)

    @patch("demarrage_nas.running", return_value=None)
    @patch("demarrage_nas.sp.run")
    def test_start_requires_probe(self, run, running):
        self.assertFalse(demarrage_nas.ready())
        run.assert_not_called()
        running.return_value = 456
        run.return_value.returncode = 1
        self.assertFalse(demarrage_nas.ready())
        run.return_value.returncode = 0
        self.assertTrue(demarrage_nas.ready())
    @patch("pioneer.remote", side_effect=["01", "Pxx"])
    def test_native_busy(self, _):
        p = object.__new__(pioneer.Pioneer)
        p.ip = "127.0.0.1"
        p.source = lambda: "2B"
        p.sources = {"2B": "Network"}
        p.call = Mock()
        with self.assertRaisesRegex(ValueError, "already busy"):
            p.preflight()
        p.call.assert_not_called()

    def test_auto_network_only(self):
        device, srv = Mock(), Mock()
        for source in ("27", "45", "2F"):
            device.preflight.return_value = (source, ("50", "0"))
            with self.assertRaises(ValueError):
                with nas.playback(device, srv):
                    self.fail("source occupée")
        device.call.assert_not_called()

    def test_other_media(self):
        device = Mock()
        device.source.return_value = "2B"
        device.call.return_value = {"CurrentURI": "elsewhere"}
        with self.assertRaises(ValueError):
            nas.watch(device, Mock(), True, 20)
        device.call.assert_called_once_with("GetMediaInfo")

    def test_late_transition(self):
        device, srv = Mock(), Mock()
        device.source.return_value = "2B"
        device.state.return_value = "TRANSITIONING"
        device.call.return_value = {"CurrentURI": srv.url}
        srv.paused = threading.Event()
        srv.paused.set()
        self.assertIsNone(nas.watch(device, srv, True, 3600))
        self.assertTrue(srv.paused.is_set())
        self.assertIsNone(nas.watch(device, srv, False, 3601))
        self.assertFalse(srv.paused.is_set())

    @patch("audio_engine.sp.run")
    def test_buffering(self, run):
        audio = audio_engine.Audio({}, Mock(), None)
        audio.client = Mock()
        audio.server.poll.return_value = audio.client.poll.return_value = None
        run.return_value.returncode = 0
        for state in ("buffering", "playing", "paused"):
            run.return_value.stdout = json.dumps(dict(is_active=True, status=state, position={"position_ms": 42}))
            self.assertEqual(audio.now(), (state, 42))
        run.return_value.stdout = '{"is_active": false}'
        self.assertEqual(audio.now(), ("idle", 0))

    def test_passthrough(self):
        live = nas.Live()
        self.assertEqual(live(STEP), bytes(STEP))
        live.current = nas.Stream("ecoute")
        block = bytes(range(252)) * 300
        live.current.feed(block)
        self.assertEqual(live(STEP), block[:STEP])
        live.current = None
        self.assertEqual(live(STEP), bytes(STEP))
