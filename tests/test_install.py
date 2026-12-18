from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import install
from bridge import client_archive
import service
import relay


def archive(path, machine=183, prefix=""):
    binary = b"\x7fELF\x02\x01" + bytes(12) + machine.to_bytes(2, "little")
    with tarfile.open(path, "w:gz") as tar:
        for name in client_archive.FILES:
            data = binary if name == "soloist" else b"text"
            info = tarfile.TarInfo(prefix + name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dest = self.root / "kit"
        self.path = self.root / "archive.tar.gz"

    @patch("install.prepare")
    def test_build(self, prepare):
        with redirect_stdout(io.StringIO()):
            install.install(archive(self.path), "192.168.10.40", self.dest, self.root)
        self.assertEqual(prepare.call_args.args[1], "arm64")
        self.assertEqual((self.dest / "nom").read_text().strip(), "DHRSS")
        self.assertEqual((self.dest / "mode").read_text().strip(), "catalogue")
        self.assertEqual((self.dest / "etat").stat().st_mode & 0o777, 0o700)
        self.assertFalse(any((self.dest / "etat").iterdir()))
        self.assertEqual({p.stem for p in self.dest.glob("*.py")}, set(install.MODULES))
        with self.assertRaises(ValueError):
            install.install(self.path, "192.168.10.40", self.dest, self.root)

    def test_bad_tar_and_arch(self):
        with self.assertRaises(ValueError):
            client_archive.unpack(archive(self.path, prefix="../"), self.root)
        self.assertFalse((self.root / "soloist").exists())
        with self.assertRaises(ValueError), redirect_stdout(io.StringIO()):
            client_archive.unpack(archive(self.path, machine=40), self.root)

    def test_refuse_checkout_and_public_address(self):
        with self.assertRaises(ValueError):
            install.install(self.path, "192.168.10.40", install.ROOT / "kit", self.root)
        with self.assertRaises(ValueError):
            install.install(self.path, "203.0.113.1", self.dest, self.root)
        self.assertFalse(self.dest.exists())

    def test_dependencies(self):
        for arch in install.TRIPLE:
            lock = json.loads((install.TOOLS / (arch + ".json")).read_text())
            self.assertIn("pipewire-bin", lock)
            for path, digest in lock.values():
                self.assertTrue(path.startswith("pool/main/") and path.endswith(("_all.deb", "_" + arch + ".deb")))
                self.assertRegex(digest, r"^[a-f0-9]{64}$")
        (self.root / "wrong.deb").write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            install.download(self.root, "wrong", ["unused", "0"*64])

    @patch("service.running", return_value=None)
    @patch("service.sys.stdin.isatty", return_value=True)
    @patch("service.getpass.getpass", return_value="placeholder-only")
    @patch("service.sp.run")
    def test_prompt(self, run, prompt, tty, running):
        run.return_value.returncode = 0
        with redirect_stdout(io.StringIO()) as capture:
            service.associate()
        self.assertIn("Spotify Soloist Key", prompt.call_args.args[0])
        self.assertNotIn(prompt.return_value, capture.getvalue())
        self.assertNotIn(prompt.return_value, repr(run.call_args.args))
        self.assertEqual(run.call_args.kwargs["input"], b"placeholder-only\n")
        self.assertEqual(run.call_args.kwargs["stderr"], service.sp.DEVNULL)
        tty.return_value = False
        with self.assertRaises(SystemExit):
            service.associate()
        self.assertEqual(prompt.call_count, 1)

    def test_service_aliases(self):
        aliases = {"pair": "associer", "check": "verifier", "start": "demarrer", "stop": "arreter",
                   "status": "etat", "logs": "suivre", "rename": "renommer", "continuous": "continu",
                   "catalogue": "catalogue", "upnp": "upnp", "pioneer": "pioneer"}
        for alias, original in aliases.items():
            args = ["Living Room"] if alias == "rename" else []
            for command in (alias, original):
                with self.subTest(command=command):
                    _, cmd, name = service.parse_args([command, *args])
                    self.assertEqual(cmd, original)
                    self.assertEqual(name, args[0] if args else None)
        for invalid in (["rename"], ["renommer"], ["start", "Room"], ["unknown"]):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                service.parse_args(invalid)

    def test_relay_aliases(self):
        self.assertEqual(relay.parse_args(["--listen", "--seconds", "0", "--continuous", "--log"]),
                         relay.parse_args(["--ecouter", "--secondes", "0", "--continu", "--journal"]))
        self.assertEqual(relay.parse_args(["--test-level"]), relay.parse_args(["--niveau-test"]))
        for invalid in (["--listen", "--niveau-test"], ["--test-level", "--seconds", "541"]):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                relay.parse_args(invalid)

    def test_continuous_install_mode(self):
        for mode in ("continuous", "continu"):
            _, options = install.parse_args(["--player", "192.168.10.40", "--soloist", "archive.tar.gz",
                                              "--mode", mode])
            self.assertEqual(options.mode, "continu")
