"""Package the terminal-based Synology and Linux setup kit in an output directory."""
import argparse
import hashlib
from pathlib import Path
import re
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "DHRSS-Synology-Linux"
# Pin every input. Never walk the working tree or collect an installed bridge.
FILES = (
    "LICENSE", "VERSION", "README.md", "docs/START_NAS.txt", "docs/LINUX.md",
    "docs/COMPATIBILITE.md", "docs/DEVELOPPEMENT.md", "install.py",
    "installer/amd64.json", "installer/arm64.json", "installer/sink.conf",
    "installer/dhrss.service", "bridge/__init__.py",
    "bridge/audio_engine.py", "bridge/client_archive.py", "bridge/demarrage_nas.py",
    "bridge/infos_piste.py", "bridge/pcm_direct.py", "bridge/pioneer.py",
    "bridge/playback_state.py", "bridge/reference.py", "bridge/relay.py",
    "bridge/service.py", "bridge/serveur_musique.py", "bridge/upnp.py",
    "bridge/wav_stream.py",
)


def source(name):
    path = ROOT / name
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f"Expected a regular file at {name}")
    text = path.read_text(encoding="utf-8")
    if not text or re.search(r"\x00|spak_[A-Za-z0-9_-]{12,}|-----BEGIN [\w ]*PRIVATE KEY-----", text):
        raise ValueError(f"Inspect release input {name}")
    if name == "README.md":
        # Desktop screenshots are optional and stay outside this text-only kit.
        text = re.sub(r"<p>\s*<img src=\"docs/images/.*?</p>", "", text, flags=re.S)
        text = "For Synology or Linux, start with [START_HERE.txt](START_HERE.txt).\n\n" + text
    return text.encode("utf-8")


def package(output):
    output.mkdir(parents=True, exist_ok=True)
    target = output / (NAME + ".zip")
    entries = {}
    for name in FILES:
        path = "START_HERE.txt" if name == "docs/START_NAS.txt" else name
        entries[f"{NAME}/{path}"] = source(name)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        archive = Path(temp) / target.name
        with zipfile.ZipFile(archive, "x") as bundle:
            for path, data in entries.items():
                # Fixed metadata keeps rebuilds independent of file dates and ownership.
                entry = zipfile.ZipInfo(path)
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                bundle.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(archive) as check:
            if check.namelist() != list(entries) or any(check.read(k) != v for k, v in entries.items()):
                raise ValueError("Unexpected kit contents.")
        archive.replace(target)
    print(f"{target.name} contains {len(entries)} text files.")
    print("SHA-256", hashlib.sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Directory for the ZIP file")
    package(parser.parse_args().output)
