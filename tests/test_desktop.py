"""Réglages et audio de bureau, sans pilote, clé ni périphérique physique."""
import json
from pathlib import Path
import plistlib
import queue
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import desktop_audio as desktop
import tray
from playback_state import parse


def devices(windows=False, rate=44100):
    sd = Mock()
    api = "Windows WASAPI" if windows else "Core Audio"
    sd.query_hostapis.return_value = [dict(name=api, default_output_device=0)]
    props = dict(max_input_channels=2, max_output_channels=2, hostapi=0, default_samplerate=rate)
    names = (["CABLE Output (VB-Audio Virtual Cable)", "CABLE Input (VB-Audio Virtual Cable)"]
             if windows else ["BlackHole 2ch"])
    sd.query_devices.return_value = [dict(name=n, **props) for n in ["Default microphone"] + names]
    return sd


class Desktop(unittest.TestCase):
    @patch("desktop_audio.WINDOWS", False)
    def test_no_capture_outside_windows(self):
        sd = devices()
        with self.assertRaises(ValueError):
            desktop.select_device(sd)
        sd.query_devices.assert_not_called()

    @patch("desktop_audio.WINDOWS", True)
    def test_invalid_virtual_input(self):
        sd = devices(True)
        sd.query_devices.return_value.pop()
        with self.assertRaises(ValueError):
            desktop.select_device(sd)
        with self.assertRaises(ValueError):
            desktop.select_device(devices(True, rate=48000))
        sd = devices(True)
        sd.query_hostapis.return_value[0]["default_output_device"] = 2
        with self.assertRaises(ValueError):
            desktop.select_device(sd)

    @patch("desktop_audio.WINDOWS", True)
    @patch("desktop_audio.powershell")
    def test_windows_endpoint(self, shell):
        shell.return_value = "{0.0.0.00000000}.{11111111-2222-3333-4444-555555555555}"
        self.assertEqual(desktop.select_device(devices(True)), (1, shell.return_value))
        shell.return_value = ""
        with self.assertRaises(ValueError):
            desktop.select_device(devices(True))

    def test_pcm(self):
        a = desktop.Audio(Path("soloist"), Path("."), queue.Queue())
        a.output = Mock()
        a.receive(bytes(24), 4, None, SimpleNamespace(input_overflow=False))
        a.output.feed.assert_called_once_with(bytes(24))
        a.receive(bytes(23), 4, None, SimpleNamespace(input_overflow=False))
        self.assertTrue(a.failure.is_set())
        self.assertEqual(a.output.feed.call_count, 1)
        self.assertEqual(parse(a, json.dumps({"is_active": False})), ("idle", 0))

    def test_menu(self):
        messages = queue.Queue()
        main = tray.Menu(messages)
        main.choose(1)
        self.assertEqual(messages.get_nowait(), ("action", 1))
        version = (Path(__file__).resolve().parents[1] / "VERSION").read_text().strip()
        self.assertIn(version.replace("-beta.", " beta "), main.labels()[5])
        self.assertEqual("Activate Service  ·  OFF", main.labels()[1])
        main.active = True
        self.assertEqual("Activate Service  ·  ON", main.labels()[1])

    @patch("tray.WINDOWS", False)
    @patch("tray.sys.frozen", True, create=True)
    def test_login_opt_in_and_removal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.plist"
            with patch.object(tray, "startup_file", return_value=path):
                self.assertFalse(path.exists())
                tray.login(True)
                opts = plistlib.loads(path.read_bytes())
                self.assertTrue(opts["RunAtLoad"])
                self.assertEqual(opts["ProgramArguments"][-1], "--background")
                tray.login(False)
                self.assertFalse(path.exists())

    def test_meter_after_http_write(self):
        from monitor import Meter
        meter = Meter()
        block = bytes.fromhex("000080ffff7f") * 1024
        meter.observe(block, SimpleNamespace(pending=bytes(26460), padded=42))
        self.assertEqual(meter.sample(), (True, 1024, 100, 42, (8388608, 8388607)))
        self.assertEqual(meter.sample()[-1], (0, 0))
        meter.reset()
        self.assertEqual(meter.sample()[1], 0)
        for index in range(10):
            meter.note(str(index))
        self.assertEqual(len(meter.entries), 6)

    def test_dot_meter_scale(self):
        from monitor import peak_label
        self.assertEqual(peak_label(False, 0), ("-", 0))
        self.assertEqual(peak_label(True, 0), ("-∞", 0))
        self.assertEqual(peak_label(True, 1), ("-138.5", 0))
        self.assertEqual(peak_label(True, 1 << 22), ("-6.0", 32))
        for value in (8388607, 8388608):
            self.assertEqual(peak_label(True, value), ("0.0", 36))

    @patch("monitor.time.monotonic", side_effect=[1.0, 3.0, 3.1])
    def test_meter_discards_peaks_before_a_gap(self, clock):
        from monitor import Meter
        meter = Meter()
        meter.observe(bytes.fromhex("000080ffff7f"), None)
        meter.observe(bytes.fromhex("000000010000"), None)
        self.assertEqual(meter.sample()[-1], (0, 1))

    def test_custom_name(self):
        from upnp import bridge_name
        from serveur_musique import description, browse
        import xml.etree.ElementTree as ET
        name = bridge_name("  Séjour & Hi-Fi  ")
        self.assertEqual(ET.fromstring(description("uuid:test", name)).findtext(".//{*}friendlyName"),
                         "Séjour & Hi-Fi")
        track = browse(dict(BrowseFlag="BrowseDirectChildren", ObjectID="0"), "http://127.0.0.1/a",
                       None, label=name)
        self.assertEqual(ET.fromstring(track["Result"]).findtext(".//{*}title"), name+" - Live 24-bit")
        for invalid in ("", "a"*41, "é"*35, "a\nb", "-n"):
            with self.assertRaises(ValueError):
                bridge_name(invalid)
