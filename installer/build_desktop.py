"""Créer et contrôler une distribution de bureau sans aucun client Spotify."""
import importlib.metadata
from pathlib import Path
import platform
import shutil
import subprocess as sp
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
MAC = sys.platform == "darwin"


def run(*args, **kwargs):
    sp.run(list(map(str, args)), cwd=kwargs.pop("cwd_override", ROOT), check=True, **kwargs)


def main():
    if (sys.platform, platform.machine().lower()) not in {("darwin", "arm64"), ("win32", "amd64")}:
        sys.exit("Construire sur Mac Apple Silicon ou Windows x64.")
    if OUT.exists():
        sys.exit("Utiliser une copie de travail sans ancien dossier dist.")
    from PIL import Image, ImageDraw, ImageOps
    icon = ROOT / "build" / ("DHRSS.icns" if MAC else "DHRSS.ico")
    icon.parent.mkdir(exist_ok=True)
    mask = Image.new("L", (1024, 1024))
    ImageDraw.Draw(mask).rounded_rectangle((56, 56, 968, 968), radius=206, fill=255)
    ramp = Image.linear_gradient("L").resize(mask.size)
    canvas = ImageOps.colorize(ramp, "#54bdff", "#0640c7", mid="#087af9")
    canvas.putalpha(mask)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((62, 62, 962, 962), radius=201, outline="#78bfff", width=5)
    for i, h in enumerate((82, 162, 256, 124, 294, 196, 84)):
        x = 512 + (i - 3) * 106
        draw.rounded_rectangle((x - 34, 512 - h, x + 34, 512 + h), radius=34, fill="white")
    canvas.save(icon)
    command = [sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", "--windowed",
               "--onedir", "--paths", ROOT / "bridge", "--name", "DHRSS", "--specpath", "build", "--icon", icon,
               "--exclude-module", "audio_engine", "--exclude-module", "numpy"]
    command.extend(["--add-data", f"{ROOT / 'VERSION'}:."])
    if MAC:
        command.extend(["--osx-bundle-identifier", "io.github.elv3n12.dhrss", "--paths", ROOT,
                        "--exclude-module", "sounddevice", "--exclude-module", "desktop_audio"])
        for name in ("arm64.json", "sink.conf", "guest-init.sh", "guest-dhcp.sh"):
            command.extend(["--add-data", f"{ROOT / 'installer' / name}:installer"])
    else:
        command.extend(["--exclude-module", "mac_engine", "--copy-metadata", "sounddevice",
                        "--copy-metadata", "cffi"])
    run(*command, ROOT / "bridge/desktop.py")
    app = OUT / ("DHRSS.app" if MAC else "DHRSS")
    if MAC:
        version = (ROOT / "VERSION").read_text(encoding="ascii").strip()
        release, _, beta = version.partition("-beta.")
        plist = app / "Contents/Info.plist"
        run("/usr/bin/plutil", "-replace", "CFBundleShortVersionString", "-string", release, plist)
        run("/usr/bin/plutil", "-insert", "CFBundleVersion", "-string", beta or release, plist)
        for key, reason in {
            "NSLocalNetworkUsageDescription": "DHRSS discovers music players and sends music to your selected player on your local network.",
        }.items():
            run("/usr/bin/plutil", "-insert", key, "-string", reason, app / "Contents/Info.plist")
        run("/usr/bin/plutil", "-insert", "LSUIElement", "-bool", "true", app / "Contents/Info.plist")
        run("/usr/bin/codesign", "--force", "--sign", "-", app)
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)
    exe = app / ("Contents/MacOS/DHRSS" if MAC else "DHRSS.exe")
    run(exe, "--self-test", timeout=40)
    # Inclure les notices au même niveau que l’application.
    notices = OUT / "Notices"
    notices.mkdir()
    components = ["pyobjc-core", "pyobjc-framework-Cocoa"] if MAC else ["pywin32", "sounddevice", "cffi", "pycparser"]
    for package in components:
        dist = importlib.metadata.distribution(package)
        for file in dist.files or []:
            if "license" in file.name.lower() and file.name.lower().startswith("license"):
                shutil.copyfile(dist.locate_file(file), notices / (package + "-" + file.name))
    python_license = Path(sys.base_prefix) / ("lib/python3.12/LICENSE.txt" if MAC else "LICENSE.txt")
    if python_license.is_file():
        shutil.copyfile(python_license, notices / "Python.txt")
    shutil.copyfile(ROOT / "LICENSE", notices / "DHRSS.txt")
    if not MAC:
        shutil.copyfile(ROOT / "docs/PORTAUDIO.txt", notices / "PortAudio.txt")
    shutil.copyfile(ROOT / "docs/DEMARRAGE.txt", OUT / "START_HERE.txt")
    shutil.copyfile(ROOT / "VERSION", OUT / "VERSION")
    if MAC:
        target = OUT / "DHRSS-macOS-Apple-Silicon.zip"
        run("/usr/bin/ditto", "-c", "-k", "--keepParent", app, target)
        run("/usr/bin/zip", "-q", "-r", target.name, "Notices", "START_HERE.txt", "VERSION", cwd_override=OUT)
    else:
        target = OUT / "DHRSS-Windows-x64.zip"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for folder in (app, notices):
                for path in folder.rglob("*"):
                    if path.is_file():
                        archive.write(path, path.relative_to(OUT))
            archive.write(OUT / "START_HERE.txt", "START_HERE.txt")
            archive.write(OUT / "VERSION", "VERSION")
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() or any(Path(k).name.lower() in ("soloist", "soloist.exe") for k in archive.namelist()):
            sys.exit("Distribution inattendue.")
    print("Archive vérifiée", target.name)


if __name__ == "__main__":
    main()
