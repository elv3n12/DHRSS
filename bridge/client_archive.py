"""Install or update a user-provided Soloist Linux archive."""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

FILES = ("THIRD_PARTY_LICENSES.txt", "CHANGELOG.md", "soloist")
ARCH = {62: "amd64", 183: "arm64"}


def architecture(binary):
    with binary.open("rb") as stream:
        header = stream.read(20)
    if len(header) != 20 or header[:6] != b"\x7fELF\x02\x01":
        raise ValueError("Choose a 64-bit Soloist Linux archive.")
    machine = int.from_bytes(header[18:20], "little")
    if machine not in ARCH:
        raise ValueError("Unsupported processor. Choose x86_64 or arm64.")
    return ARCH[machine]


def unpack(archive, dest):
    """Lire uniquement les fichiers attendus, sans restaurer de lien ou de chemin."""
    seen = set()
    with tarfile.open(archive, "r:gz") as source:
        for index, entry in enumerate(source):
            name = entry.name[2:] if entry.name.startswith("./") else entry.name
            if index >= 32:
                raise ValueError("Unexpected Soloist archive.")
            if name not in FILES:
                raise ValueError("Unknown archive contents. Check your Soloist download.")
            if name in seen or not entry.isfile() or not 0 < entry.size <= 150 * 1024**2:
                raise ValueError("Invalid file in the Soloist archive.")
            seen.add(name)
            with source.extractfile(entry) as src, (dest / name).open("xb") as out:
                while data := src.read(65536):
                    out.write(data)
    if seen != set(FILES):
        raise ValueError("Incomplete Soloist archive.")
    client = dest / "soloist"
    client.chmod(0o700)
    print("Local Soloist SHA-256", hashlib.sha256(client.read_bytes()).hexdigest())
    return architecture(client)


def update(archive):
    from audio_engine import BASE, ENGINE, private_dir, command
    private_dir(BASE)
    with (BASE / "service.lock").open("a") as lock, tempfile.TemporaryDirectory(dir=ENGINE) as tmp:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        staging = Path(tmp)
        if unpack(archive, staging) != architecture(ENGINE / "soloist"):
            raise ValueError("This Soloist version does not match your bridge processor.")
        probe = command("soloist", "--version")
        probe[-2] = str(staging / "soloist")
        subprocess.run(probe, check=True, timeout=8)
        for name in FILES:
            os.replace(staging / name, ENGINE / name)
    print("Soloist updated. Your Spotify Soloist Key and session were preserved.")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Use the regular account that runs the bridge.")
    try:
        update(args.archive)
    except BlockingIOError:
        parser.error("Stop the bridge before updating Soloist.")
    except (ValueError, OSError, tarfile.TarError, subprocess.SubprocessError) as error:
        parser.error(str(error))
