"""Client download, migration and updates never need a real Spotify account."""
import io
from pathlib import Path
import queue
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from client_setup import MAC, WIN, download, prepare_client


class Install(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.events = queue.Queue()

    def archive(self, path, cpu=183):
        with tarfile.open(path, "w:gz") as archive:
            for name in ("soloist", "THIRD_PARTY_LICENSES.txt", "CHANGELOG.md"):
                data = b"\x7fELF\x02\x01" + bytes(12) + cpu.to_bytes(2, "little")
                info = tarfile.TarInfo(name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))

    @unittest.skipIf(sys.platform == "win32", "Mac and Linux archive")
    @patch("client_setup.download")
    def test_auto_install_once_and_keep_last_good_build(self, get):
        get.side_effect = lambda dest, win: self.archive(dest)
        installed = prepare_client(self.root, False, self.events)
        self.assertEqual(installed, self.root / "Client" / MAC)
        original = installed.read_bytes()
        self.assertEqual(prepare_client(self.root, False, self.events), installed)
        get.assert_called_once()
        bad = self.root / "wrong-arch.tar.gz"
        self.archive(bad, 62)
        with self.assertRaises(ValueError):
            prepare_client(self.root, False, self.events, source=bad)
        self.assertEqual(installed.read_bytes(), original)
        self.assertEqual(list(installed.parent.iterdir()), [installed])

    @unittest.skipIf(sys.platform == "win32", "Mac and Linux archive")
    @patch("client_setup.download")
    def test_migrate_old_archive(self, get):
        source = self.root / "previous.tar.gz"
        self.archive(source)
        installed = prepare_client(self.root, False, self.events, str(source))
        self.assertEqual(installed.read_bytes(), source.read_bytes())
        get.assert_not_called()

    @patch("client_setup.sp.run")
    def test_changed_mac_download_fails_closed(self, run):
        path = self.root / MAC
        self.archive(path)
        with self.assertRaisesRegex(ValueError, "changed"):
            download(path, False)
        self.assertIn("https://soloist-builds.spotifycdn.com/" + MAC, run.call_args.args[0])

    @patch("desktop_audio.validate")
    def test_windows_verify_before_replace(self, validate):
        src = self.root / WIN
        with zipfile.ZipFile(src, "w") as archive:
            for file in ("soloist.exe", "CHANGELOG.md", "THIRD_PARTY_LICENSES.txt"):
                archive.writestr(file, b"example")
        dest = prepare_client(self.root, True, self.events, source=src)
        validate.assert_called_once()
        self.assertEqual(dest.name, "soloist.exe")
        validate.side_effect = ValueError("invalid signature")
        bad = self.root / "soloist.exe"
        bad.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "signature"):
            prepare_client(self.root, True, self.events, source=bad)
        self.assertEqual(dest.read_bytes(), b"example")

    @patch("desktop_audio.validate")
    def test_windows_reject_unknown_paths(self, validate):
        src = self.root / WIN
        with zipfile.ZipFile(src, "w") as archive:
            archive.writestr("../soloist.exe", b"example")
        with self.assertRaises(ValueError):
            prepare_client(self.root, True, self.events, source=src)
        validate.assert_not_called()
        self.assertFalse((self.root / "Client" / "soloist.exe").exists())
