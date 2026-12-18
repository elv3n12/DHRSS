"""Install the user's own copy directly from Spotify, outside the app bundle."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import zipfile

from upnp import require

CDN = "https://soloist-builds.spotifycdn.com/"
MAC = "soloist_release_arm64.tar.gz"
WIN = "soloist_release_windows_x86_64.zip"
# Pin the unsigned Linux archive. Windows also checks Spotify's Authenticode signature.
MAC_SHA256 = "b9773191d5ad0755465625076a2627a1914375d26432beebc04fcd127e0baa78"
LIMIT = 100_000_000


def download(target, windows):
    curl = (Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/curl.exe"
            if windows else Path("/usr/bin/curl"))
    try:
        sp.run([str(curl), "-qfsS", "--proto", "=https", "--max-time", "75",
                "--max-filesize", str(LIMIT), "--output", str(target), CDN + target.name],
               timeout=80, check=True, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL,
               creationflags=getattr(sp, "CREATE_NO_WINDOW", 0))
    except (OSError, sp.SubprocessError) as error:
        raise ValueError("Soloist download failed. Check your connection or use Advanced settings to import it.") from error
    require(0 < target.stat().st_size <= LIMIT, "Unexpected Soloist download size.")
    if not windows:
        require(hashlib.sha256(target.read_bytes()).hexdigest() == MAC_SHA256,
                "Spotify's build has changed. Import the official Linux ARM64 archive in Advanced settings.")


def windows_files(source, stage):
    from desktop_audio import validate
    exe = stage / "soloist.exe"
    if source.suffix.lower() == ".zip":
        with zipfile.ZipFile(source) as bundle:
            members = bundle.infolist()
            allowed = {"soloist.exe", "THIRD_PARTY_LICENSES.txt", "CHANGELOG.md"}
            require({m.filename for m in members} == allowed and len(members) == len(allowed)
                    and all(0 < m.file_size <= LIMIT for m in members),
                    "Choose the official Soloist Windows x64 ZIP.")
            for entry in members:
                with bundle.open(entry) as src, (stage / entry.filename).open("xb") as dst:
                    shutil.copyfileobj(src, dst)
    else:
        require(source.name.lower() == "soloist.exe", "Choose soloist.exe or the official Windows ZIP.")
        shutil.copyfile(source, exe)
    validate(exe)
    return exe


def prepare_client(root, windows, events, legacy="", source=None):
    """Reuse a permanent copy, migrate old settings or stage an explicit replacement."""
    folder = root / "Client"
    folder.mkdir(mode=0o700, exist_ok=True)
    require(not folder.is_symlink() and folder.is_dir(), "Invalid Soloist folder.")
    target = folder / ("soloist.exe" if windows else MAC)
    require(not target.is_symlink(), "Invalid Soloist file.")
    if source is None and target.is_file():
        return target
    importing = source is not None
    previous = Path(legacy or "")
    if source is None and previous.is_absolute() and previous.name.lower().endswith(
            "soloist.exe" if windows else ".tar.gz") and previous.is_file():
        source = previous
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp)
        if source is None:
            events.put(("message", "Downloading Soloist from Spotify…"))
            source = stage / (WIN if windows else MAC)
            download(source, windows)
        require(source.is_file() and 0 < source.stat().st_size <= LIMIT, "Invalid Soloist file.")
        if windows:
            candidate = windows_files(source, stage)
            for name in ("THIRD_PARTY_LICENSES.txt", "CHANGELOG.md"):
                if (stage / name).exists():
                    (stage / name).replace(folder / name)
        else:
            from bridge.client_archive import unpack
            candidate = stage / MAC
            if candidate != source:
                shutil.copyfile(source, candidate)
            check = stage / "check"
            check.mkdir()
            require(unpack(candidate, check) == "arm64", "Choose the official Linux ARM64 archive.")
            if importing:
                from mac_engine import prepare
                prepare(candidate, root, events, verify=True)
        candidate.replace(target)
    return target
