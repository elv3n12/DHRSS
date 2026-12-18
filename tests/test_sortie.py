import http.client
import io
import struct
import unittest
import wave
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pioneer
import upnp
import wav_stream as s


class Audio(unittest.TestCase):
    def test_wave(self):
        with wave.open(io.BytesIO(s.header(12))) as f:
            self.assertEqual(f.getparams()[:4], (2, 3, 44100, 529200))
        url = "http://127.0.0.1:8000/test.wav"
        res = ET.fromstring(s.metadata(url, 12)).find(".//{*}res")
        self.assertEqual(res.text, url)
        self.assertEqual(int(res.get("size")), 44 + 12 * s.BPS)
        self.assertEqual(struct.unpack_from("<I", s.header(12), 40)[0], 3175200)

    def test_range(self):
        self.assertEqual(s.interval("bytes=2-6", 30), (2, 7))
        self.assertEqual(s.interval("bytes=28-", 30), (28, 30))
        for invalid in ("bytes=31-", "bytes=-5", "bytes=3-2", "bytes=0-5,8-"):
            with self.assertRaises(ValueError):
                s.interval(invalid, 30)

    def test_http(self):
        device = SimpleNamespace(ip="127.0.0.1", local="127.0.0.1")
        with s.serve(device, 1, bytes) as srv:
            self.assertFalse(srv.verify_request(None, ("127.0.0.2", 0)))
            def get(path, status, extra=None, method="GET"):
                conn = http.client.HTTPConnection(device.ip, srv.server_port, timeout=3)
                try:
                    conn.request(method, path, headers=extra or {})
                    reply = conn.getresponse()
                    self.assertEqual(reply.status, status)
                    return reply.read()
                finally:
                    conn.close()
            self.assertEqual(get(srv.path, 200, method="HEAD"), b"")
            get("/", 404)
            get(srv.path, 416, {"Range": "bytes=1-"})
            self.assertEqual(get(srv.path, 206, {"Range": "bytes=0-63"}), s.header(1) + bytes(20))

    def test_wrong_host(self):
        for url in ("http://other/file", "http://127.0.0.1@other/a", "file:///a", "http://a@127.0.0.1/a"):
            with self.assertRaises(ValueError):
                upnp.endpoint(url, "127.0.0.1")

    def test_no_settings(self):
        with self.assertRaises(ValueError):
            pioneer.remote("127.0.0.1", "PWR01")
        self.assertNotIn("SetVolume", upnp.ACTIONS["RenderingControl"])
        self.assertNotIn("SetMute", upnp.ACTIONS["RenderingControl"])

    @patch("pioneer.remote", side_effect=["01", "Sxx", "01", "Sxx"])
    def test_busy(self, _):
        p = object.__new__(pioneer.Pioneer)
        p.ip = "127.0.0.1"
        p.source = lambda: "2B"
        p.sources = {"2B": "Network"}
        p.state = lambda: "PLAYING"
        with self.assertRaises(ValueError):
            p.preflight()
        p.state = lambda: "STOPPED"
        p.call = lambda _: {"NrTracks": "1", "CurrentURI": "other"}
        with self.assertRaises(ValueError):
            p.preflight()

    @patch("pioneer.remote", return_value="01")
    def test_handoff(self, remote):
        device = Mock()
        device.call.return_value = {"CurrentURI": "other"}
        self.assertFalse(s.restore(device, "45", ("0", "1"), "mine")["source_retablie"])
        device.call.assert_called_once_with("GetMediaInfo")
        remote.assert_called_once_with(device.ip, "PWRQSTN")
