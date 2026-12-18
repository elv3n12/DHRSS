"""Moteur de bureau pour une sortie virtuelle dédiée à DHRSS."""
import contextlib
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import threading

from playback_state import parse
from upnp import require

WINDOWS = sys.platform == "win32"
FLAGS = getattr(sp, "CREATE_NO_WINDOW", 0)
SYSTEM = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
POWERSHELL = SYSTEM / "WindowsPowerShell/v1.0/powershell.exe"
BLACKHOLE = "BlackHole 2ch"


def home():
    base = Path(os.environ["LOCALAPPDATA"]) if WINDOWS else Path.home() / "Library/Application Support"
    folder = base / "DHRSS"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not folder.is_symlink() and folder.is_dir(), "Dossier de réglages invalide.")
    if not WINDOWS:
        require(folder.stat().st_uid == os.getuid(), "Vérifier le propriétaire du dossier DHRSS.")
        folder.chmod(0o700)
    return folder


def powershell(script, **env):
    return sp.run([str(POWERSHELL), "-NoProfile", "-NonInteractive", "-Command", script],
                  env={**os.environ, **env}, timeout=18, text=True, errors="replace",
                  stdout=sp.PIPE, stderr=sp.DEVNULL, creationflags=FLAGS, check=True).stdout.strip()


def validate(binary):
    require(binary.is_file() and binary.name.lower() == ("soloist.exe" if WINDOWS else "soloist"),
            "Sélectionnez le programme Soloist extrait de l’archive officielle.")
    if WINDOWS:
        valid = powershell(
            "$s = Get-AuthenticodeSignature -LiteralPath $env:DHRSS_BINARY; "
            "if (($s.Status -eq 'Valid') -and ($s.SignerCertificate.Subject -match "
            "'(^|, )CN=Spotify AB(,|$)')) { 'OK' }", DHRSS_BINARY=str(binary)) == "OK"
    else:
        requirement = ('identifier "com.spotify.soloist" and anchor apple generic '
                       'and certificate leaf[subject.OU] = "2FNC3A47ZF"')
        valid = sp.run(["/usr/bin/codesign", "--verify", "--strict", "-R=" + requirement, str(binary)],
                       timeout=15, stdout=sp.DEVNULL, stderr=sp.DEVNULL).returncode == 0
    require(valid, "Signature Spotify non reconnue. Téléchargez le client officiel adapté à votre système.")
    info = sp.run([str(binary), "--help"], timeout=8, stdout=sp.PIPE, stderr=sp.STDOUT,
                  creationflags=FLAGS, check=True)
    require(b"--audio-device" in info.stdout and b"setup-api-key" in info.stdout,
            "Cette version de Soloist ne fournit pas les commandes audio nécessaires.")


def select_device(sd):
    """Refuser toute autre entrée, y compris le microphone par défaut."""
    api = "Windows WASAPI" if WINDOWS else "Core Audio"
    hosts = sd.query_hostapis()
    devices = [(i, dev) for i, dev in enumerate(sd.query_devices())
               if hosts[dev["hostapi"]]["name"] == api]
    if WINDOWS:
        inputs = [(i, d) for i, d in devices if d["name"].startswith("CABLE Output (VB-Audio")]
        outputs = [(i, d) for i, d in devices if d["name"].startswith("CABLE Input (VB-Audio")]
        driver = "VB-CABLE"
    else:
        inputs = outputs = [(i, d) for i, d in devices if d["name"] == BLACKHOLE]
        driver = BLACKHOLE
    require(len(inputs) == len(outputs) == 1 and inputs[0][1]["max_input_channels"] >= 2
            and outputs[0][1]["max_output_channels"] >= 2,
            f"Vérifiez l’installation de {driver}, puis relancez DHRSS.")
    index, device = inputs[0]
    out, speaker = outputs[0]
    require(hosts[speaker["hostapi"]]["default_output_device"] != out,
            "Gardez vos haut-parleurs comme sortie système pour isoler la musique.")
    require(all(int(d["default_samplerate"]) == 44100 for d in (device, speaker)),
            f"Réglez {driver} sur 44 100 Hz, puis relancez DHRSS.")
    if WINDOWS:
        ids = powershell(
            "Get-PnpDevice -Class AudioEndpoint -PresentOnly | "
            "Where-Object { $_.FriendlyName -like 'CABLE Input (VB-Audio*' -and $_.Status -eq 'OK' } | "
            "ForEach-Object { $_.InstanceId.Split('\\')[-1] }").splitlines()
        require(len(ids) == 1 and re.fullmatch(r"\{0\.0\.0\.00000000\}\.\{[0-9A-Fa-f-]{36}\}", ids[0]),
                "La sortie de lecture VB-CABLE est introuvable.")
        uid = ids[0]
    else:
        uid = "BlackHole2ch_UID"
    return index, uid


class Audio:
    def __init__(self, binary, root, events, name="DHRSS"):
        self.name = name
        self.binary, self.root, self.events = binary, root, events
        self.state = str(root / "etat")
        self.item = {}
        self.output = None
        self.failure = threading.Event()
        self.previous = None

    def associate(self, key):
        require(key and not any(c.isspace() for c in key), "Vérifiez votre clé Soloist.")
        result = sp.run([str(self.binary), "setup-api-key", "-D", self.state],
                        input=(key + "\n").encode(), stdout=sp.DEVNULL, stderr=sp.DEVNULL,
                        creationflags=FLAGS, timeout=15)
        require(not result.returncode, "Soloist n’a pas pu enregistrer la clé.")

    def receive(self, data, frames, timing, status):
        target = self.output
        if target is not None:
            if status.input_overflow or len(data) != frames * 6:
                self.failure.set()
            else:
                target.feed(bytes(data))

    def route(self):
        return self.stream.active and not self.failure.is_set()

    def now(self):
        require(self.route(), "L’entrée audio virtuelle s’est interrompue.")
        code = self.client.poll()
        require(code != 10, "Soloist a expiré. Sélectionnez une nouvelle version.")
        require(code is None, f"Soloist s’est arrêté (code {code}). Vérifiez la clé et la sortie audio.")
        result = sp.run([str(self.binary), "ctl", "now", "--json", "-D", self.state],
                        stdout=sp.PIPE, stderr=sp.DEVNULL, timeout=4, creationflags=FLAGS)
        if result.returncode:
            return None
        status, position = parse(self, result.stdout)
        if self.previous != status:
            self.previous = status
            self.events.put(("state", status))
        return status, position

    @contextlib.contextmanager
    def engine(self):
        import sounddevice as sd
        index, uid = select_device(sd)
        try:
            stream = sd.RawInputStream(device=index, samplerate=44100, channels=2, dtype="int24",
                                       callback=self.receive, dither_off=True)
        except sd.PortAudioError as error:
            raise ValueError("Vérifiez les permissions audio et le format du câble virtuel.") from error
        with stream as self.stream:
            cmd = [str(self.binary), "-D", self.state, "-C", str(self.root / "cache"), "-z", "100",
                   "-n", self.name, "--audio-device", uid, "--ws", "127.0.0.1:0", "--initial-volume", "10"]
            with sp.Popen(cmd, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL,
                          cwd=self.root, creationflags=FLAGS) as self.client:
                try:
                    yield self
                finally:
                    if self.client.poll() is None:
                        self.client.terminate()
                        try:
                            self.client.wait(timeout=4)
                        except sp.TimeoutExpired:
                            self.client.kill()
