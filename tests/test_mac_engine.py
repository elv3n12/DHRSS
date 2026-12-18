"""Le moteur et les échanges privés sont simulés. Aucune licence ou session requise."""
import base64
import contextlib
from pathlib import Path
import queue
import sys
import tempfile
import unittest
from unittest.mock import patch

import mac_pairing
if sys.platform != "win32":
    import mac_engine


class Pairing(unittest.TestCase):
    def test_virtual_network(self):
        interfaces = ("en0: flags\n\tinet 192.168.10.1 netmask 0xffffff00\n"
                      "bridge100: flags\n\tinet 192.168.64.1 netmask 0xffffff00\n"
                      "\tmember: vmenet0 flags\n")
        self.assertEqual(mac_pairing.endpoint("192.168.64.2/24", "C000", interfaces), ("192.168.64.2", 49152))
        for address, port in (("192.168.10.2/24", "C000"), ("192.168.64.2/24", "0050"),
                              ("192.168.64.1/24", "C000"), ("127.0.0.1/24", "C000"),
                              ("192.168.64.2/16", "C000")):
            with self.assertRaises(ValueError):
                mac_pairing.endpoint(address, port, interfaces)

    @patch("mac_pairing.sp.Popen")
    @patch("mac_pairing.sp.check_output")
    @patch("mac_pairing.private_ip", side_effect=lambda ip: ip)
    def test_local_announcement_lifetime(self, allow_loopback, interfaces, run):
        interfaces.return_value = ("bridge100: flags\n\tinet 192.168.64.1 netmask 0xffffff00\n"
                                   "\tmember: vmenet0 flags\n")
        with mac_pairing.publish("127.0.0.1", "Salon", "192.168.64.2/24", "C000") as registration:
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[1:5], ["-R", "Salon", "_spotify-connect._tcp", "local."])
            self.assertTrue(0 < int(cmd[5]) < 65536)
        registration.terminate.assert_called_once()

    @patch("socketserver.TCPServer.__init__", return_value=None)
    def test_filter(self, init):
        srv = mac_pairing.Pairing("192.168.10.3", ("192.168.64.2", 49152))
        self.assertTrue(srv.verify_request(None, ("192.168.10.99", 3000)))
        self.assertFalse(srv.verify_request(None, ("192.168.11.99", 3000)))


@unittest.skipIf(sys.platform == "win32", "Moteur Apple Silicon")
class Engine(unittest.TestCase):
    @patch("mac_engine.os.write")
    def test_serial(self, write):
        audio = mac_engine.VirtualAudio(Path(), Path(), queue.Queue(), "Salon", "sample", "192.168.10.10")
        audio.serial = 9
        audio.event(b"DHRSS READY")
        write.assert_called_once_with(9, b"Salon\nsample\n")
        self.assertEqual(audio.key, "")
        audio.event(b"DHRSS ROUTED")
        self.assertTrue(audio.route())
        audio.event(b"DHRSS STATUS")
        audio.event(base64.b64encode(b'{"is_active":true,"status":"playing"}'))
        audio.event(b"DHRSS DONE")
        self.assertEqual(audio.now(), ("playing", 0))
        audio.event(b"DHRSS WAIT")
        audio.event(b"DHRSS IDLE")
        self.assertFalse(audio.route())
        self.assertEqual(audio.now(), ("idle", 0))
        audio.event(b"DHRSS END state")
        self.assertRaises(ValueError, audio.now)

    def test_no_audio_device_and_no_credentials_in_command(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            folder = Path(tmp)
            stack.enter_context(patch.object(mac_engine, "digest",
                                            side_effect=[mac_engine.VFKIT_HASH, mac_engine.KERNEL_HASH]))
            run = stack.enter_context(patch.object(mac_engine.sp, "Popen"))
            with mac_engine.machine(folder, folder):
                cmd = run.call_args.args[0]
                self.assertEqual([x.split(",")[0] for x in cmd if x.startswith("virtio-")],
                                 ["virtio-serial", "virtio-serial", "virtio-rng", "virtio-net", "virtio-fs"])
                self.assertNotIn("setup-api-key", " ".join(cmd))
                self.assertNotIn("microphone", " ".join(cmd))

    @patch("mac_engine.check")
    @patch("mac_engine.build")
    def test_staged_engine_survives_failure_and_reuses_valid_version(self, build, check):
        def fake(archive, dest, cache):
            for name in ("Image", "vfkit", "ramdisk"):
                (dest / name).write_bytes(archive.read_bytes())
        build.side_effect = fake
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "test.tar.gz"
            archive.write_bytes(b"working")
            engine = mac_engine.prepare(archive, root, queue.Queue())
            version = (engine / "version").read_text()
            archive.write_bytes(b"broken")
            check.side_effect = ValueError("PCM")
            with self.assertRaises(ValueError):
                mac_engine.prepare(archive, root, queue.Queue())
            self.assertEqual((engine / "ramdisk").read_bytes(), b"working")
            self.assertEqual((engine / "version").read_text(), version)
            archive.write_bytes(b"working")
            mac_engine.prepare(archive, root, queue.Queue())
            self.assertEqual(build.call_count, 2)

    def test_invalid_key(self):
        with self.assertRaises(ValueError):
            mac_engine.VirtualAudio(Path(), Path(), queue.Queue(), "Salon", "a\nb", "192.168.10.10")
