"""DHRSS pour Mac Apple Silicon et PC Windows x64."""
import contextlib
import json
import logging
import os
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk
import webbrowser

from tray import Tray, login, WINDOWS
from monitor import Meter, Monitor

if not WINDOWS and not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import relay
from serveur_musique import reader
from upnp import Renderer, private_ip, require, bridge_name, find_players

SITE = "https://developer.spotify.com/personal/documentation/soloist/"
GUIDE = "https://github.com/elv3n12/DHRSS#readme"
MODES = {"Choisir la piste sur le lecteur": "catalogue",
         "Démarrage automatique UPnP": "upnp",
         "Pioneer N-50AE · pochette et titres": "pioneer",
         "Pioneer N-50AE · flux continu": "continu"}
HELP = {
    "catalogue": "Ouvrez Music Server sur le lecteur, puis « {name} » et la piste en direct.",
    "upnp": "Vérifiez que l’ampli est libre. UPnP peut changer l’entrée d’un ampli en cours d’utilisation.",
    "pioneer": "Sur le Pioneer, choisissez Network et videz la file de lecture.",
    "continu": "Sur Network, la première pochette reste affichée entre les morceaux.",
}
STATUS = {"idle": "Prêt. Choisissez DHRSS dans Spotify.", "playing": "Spotify en lecture",
          "paused": "En pause", "buffering": "Chargement de la musique…"}
BG, TEXT, MUTED, ACCENT = "#f4f4ef", "#172b2b", "#486361", "#006e60"
FONT = "Segoe UI" if WINDOWS else "Helvetica Neue"


def home():
    base = Path(os.environ["LOCALAPPDATA"]) if WINDOWS else Path.home() / "Library/Application Support"
    folder = base / "DHRSS"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not folder.is_symlink() and folder.is_dir(), "Dossier de réglages invalide.")
    if not WINDOWS:
        require(folder.stat().st_uid == os.getuid(), "Vérifier le propriétaire du dossier DHRSS.")
        folder.chmod(0o700)
    return folder


class Report(logging.Handler):
    def __init__(self, events):
        super().__init__()
        self.events = events

    def emit(self, record):
        args = getattr(record, "msg", "")
        if str(args).startswith("Interruption"):
            self.events.put(("message", "Le lecteur a interrompu ou refusé le flux. Vérifiez la source et la file."))
        elif str(args).startswith("Connexion"):
            self.events.put(("message", "Connexion au lecteur…"))
        elif "blocs non nuls" in str(args) and not str(args).startswith("Fin"):
            self.events.put(("message", "Diffusion en cours  ·  WAV stéréo 24 bits / 44,1 kHz"))


def perform(options, key, check, events, stop, folder, meter):
    try:
        ip = private_ip(options["ip"])
        target = reader(ip)
        binary = Path(options["client"])
        mode = options["mode"]
        if WINDOWS:
            from desktop_audio import Audio, select_device, validate
            validate(binary)
            if check:
                import sounddevice as sd
                select_device(sd)
            checked = "Client et VB-CABLE disponibles."
        else:
            from mac_engine import VirtualAudio, prepare
            engine = prepare(binary, folder, events, verify=check)
            checked = "Moteur isolé vérifié en PCM 24 bits."
        if check:
            if mode != "catalogue":
                unit = Renderer(ip)
                unit.audio_type()
                unit.check_free()
                if mode in ("pioneer", "continu"):
                    require(unit.model == "N-50AE", "Choisissez le mode UPnP ou manuel pour ce modèle.")
                checked += " Transport UPnP disponible."
            events.put(("message", checked))
            return
        (folder / "etat").mkdir(mode=0o700, exist_ok=True)
        if not key and not any((folder / "etat").iterdir()):
            raise ValueError("Saisissez votre clé Soloist pour la première utilisation.")
        if WINDOWS:
            client = Audio(binary, folder, events, options["name"])
            if key:
                client.associate(key)
        else:
            client = VirtualAudio(engine, folder, events, options["name"], key, target.local)
        key = ""
        if stop.is_set():
            return
        temporary = folder / "reglages.tmp"
        temporary.write_text(json.dumps(options), encoding="utf-8")
        temporary.replace(folder / "reglages.json")
        handler = Report(events)
        relay.LOG.addHandler(handler)
        relay.LOG.setLevel(logging.INFO)
        try:
            relay.run(ip, "ecoute", "pioneer" if mode == "continu" else mode, 0,
                      mode == "continu", client.engine, stop, options["name"], meter)
        finally:
            relay.LOG.removeHandler(handler)
        events.put(("message", "Pont arrêté."))
    except ValueError as exc:
        events.put(("message", str(exc)))
    except Exception as exc:
        events.put(("message", f"Échec du démarrage ({type(exc).__name__}). Consultez le guide."))
    finally:
        events.put(("done", None))


class Window:
    def __init__(self, root, folder):
        self.root, self.folder = root, folder
        self.events = queue.Queue()
        self.meter = Meter()
        self.monitor = None
        self.stop = threading.Event()
        self.active = self.closing = False
        options = {}
        with contextlib.suppress(ValueError, OSError):
            settings = json.loads((folder / "reglages.json").read_text(encoding="utf-8"))
            if isinstance(settings, dict):
                options = settings
        root.title("DHRSS   ·   DLNA Hi-Res Streaming Server")
        root.configure(background=BG)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", root.withdraw)
        self.tray = Tray(self.events)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 12), foreground=TEXT, background=BG)
        style.configure("TEntry", padding=8, fieldbackground="white", bordercolor="#c5ceca")
        style.configure("TCombobox", padding=7)
        style.configure("TButton", padding=(12, 8), background="#e0e8e4", borderwidth=0)
        style.configure("Play.TButton", background=ACCENT, foreground="white", font=(FONT, 13, "bold"))
        style.map("Play.TButton", background=[("active", "#005249"), ("disabled", MUTED)])
        box = tk.Frame(root, bg=BG, padx=26, pady=22)
        box.grid()
        box.columnconfigure(0, weight=1)
        self.name = tk.StringVar(value=options.get("name", "DHRSS"))
        saved = options.get("ip", "")
        self.players = {}
        self.searching = False
        label = options.get("player", "")
        if label and saved:
            self.players[label] = {"ip": saved, "label": label, "pioneer": False}
        self.ip = tk.StringVar(value=label or saved)
        self.file = tk.StringVar(value=options.get("client", ""))
        self.key = tk.StringVar()
        self.profile = tk.StringVar(value=next((k for k, v in MODES.items()
                                                if v == options.get("mode")), next(iter(MODES))))
        self.hint = tk.StringVar()
        self.status = tk.StringVar(value="Baissez le niveau de l’ampli avant la première écoute.")
        self.controls = []

        def label(row, title, size=12, color=TEXT, bold=True, **kw):
            widget = tk.Label(box, text=title, bg=BG, fg=color, justify="left", anchor="w",
                              font=(FONT, size, "bold" if bold else "normal"), **kw)
            widget.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(8, 3))
            return widget

        def link(row, text, url):
            w = tk.Label(box, text=text + "  ↗", fg=ACCENT, bg=BG, cursor="hand2", font=(FONT, 11))
            w.grid(row=row, column=1, sticky="e", pady=(8, 3))
            w.bind("<Button-1>", lambda event: webbrowser.open(url))

        def field(row, variable, **kw):
            w = ttk.Entry(box, textvariable=variable, width=38, **kw)
            w.grid(row=row, column=0, columnspan=1 if row == 6 else 2, sticky="ew")
            self.controls.append(w)

        label(0, "DHRSS", 26, ACCENT)
        link(0, "Guide", GUIDE)
        label(1, "DLNA Hi-Res Streaming Server", 14)
        label(2, "01    Lecteur réseau ou adresse IP")
        name_label = tk.Label(box, text="Nom du pont", bg=BG, fg=TEXT, font=(FONT, 12, "bold"))
        name_label.grid(row=2, column=1, sticky="w", padx=(8, 0), pady=(8, 3))
        self.picker = ttk.Combobox(box, textvariable=self.ip, width=35, values=list(self.players))
        self.picker.grid(row=3, column=0, sticky="ew")
        self.picker.bind("<<ComboboxSelected>>", self.selected)
        self.controls.append(self.picker)
        name_entry = ttk.Entry(box, textvariable=self.name, width=22)
        name_entry.grid(row=3, column=1, sticky="ew", padx=(8, 0))
        self.controls.append(name_entry)
        self.search = ttk.Button(box, text="Rechercher les lecteurs", command=self.scan)
        self.search.grid(row=4, column=1, padx=(8, 0), pady=(7, 0), sticky="ew")
        self.controls.append(self.search)
        combo = ttk.Combobox(box, textvariable=self.profile, values=list(MODES), state="readonly")
        combo.grid(row=4, column=0, sticky="ew", pady=(7, 0))
        self.controls.append(combo)
        label(5, "02    Programme Soloist" if WINDOWS else "02    Soloist Linux ARM64 (.tar.gz)")
        link(5, "Télécharger", SITE + "reference/downloads-and-updates")
        field(6, self.file)
        browse = ttk.Button(box, text="Choisir…", command=self.choose)
        browse.grid(row=6, column=1, padx=(8, 0), sticky="e")
        self.controls.append(browse)
        label(7, "Clé personnelle · à la première utilisation")
        link(7, "Obtenir la clé", SITE + "concepts/authentication")
        field(8, self.key, show="•")
        if WINDOWS:
            label(9, "03    Sortie audio dédiée  ·  VB-CABLE")
            link(9, "Installer", "https://vb-audio.com/Cable/")
        else:
            label(9, "03    Moteur isolé  ·  Aucun accès au micro du Mac")
        label(10, "", 12, MUTED, False, textvariable=self.hint, wraplength=480, height=2)
        self.profile.trace_add("write", self.help)
        self.name.trace_add("write", self.help)
        self.help()
        self.play = ttk.Button(box, text="Démarrer DHRSS", style="Play.TButton", command=self.toggle)
        self.play.grid(row=11, column=0, sticky="ew", pady=10)
        self.check = ttk.Button(box, text="Vérifier", command=lambda: self.start(True))
        self.check.grid(row=11, column=1, sticky="ew", padx=(8, 0))
        label(12, "", 12, ACCENT, False, textvariable=self.status, wraplength=480, height=3)
        self.status.trace_add("write", self.report)
        self.tray.update(False, self.status.get())
        root.after(100, self.poll)
        if "--background" in sys.argv and options:
            root.withdraw()
            root.after(1500, lambda: self.start(False))

        elif not saved and "--self-test" not in sys.argv:
            root.after(350, self.scan)

    def scan(self):
        if self.active or self.searching:
            return
        self.searching = True
        self.search.configure(text="Recherche…", state="disabled")
        self.status.set("Recherche des lecteurs UPnP sur votre réseau local…")

        def worker():
            try:
                self.events.put(("players", find_players()))
            except OSError:
                self.events.put(("players", None))
        threading.Thread(target=worker, daemon=True).start()

    def selected(self, event=None):
        device = self.players.get(self.ip.get())
        if not device:
            return
        current = MODES[self.profile.get()]
        if device["pioneer"] and current != "continu":
            self.profile.set(next(key for key, mode in MODES.items() if mode == "pioneer"))
        elif not device["pioneer"] and current in ("pioneer", "continu"):
            self.profile.set(next(iter(MODES)))
        self.status.set("Lecteur choisi · " + device["label"])

    def found(self, results):
        self.searching = False
        self.search.configure(text="Rechercher les lecteurs", state="disabled" if self.active else "normal")
        if self.active:
            return
        if not results:
            message = "Aucun lecteur détecté." if results == [] else "Réseau inaccessible."
            self.status.set(message + " Vérifiez le réseau local ou saisissez l’adresse IPv4.")
            return
        current = self.ip.get().strip()
        address = self.players.get(current, {}).get("ip", current)
        choices = {}
        for player in results:
            label = player["label"]
            if sum(p["label"] == label for p in results) > 1:
                label += " · " + player["ip"]
            choices[label] = player
        match = next((title for title, p in choices.items() if p["ip"] == address), None)
        if current in self.players and not match:
            self.ip.set(address)
        self.players = choices
        self.picker.configure(values=list(choices))
        if not current and len(choices) == 1:
            self.ip.set(next(iter(choices)))
            self.selected()
        elif match:
            self.ip.set(match)
            self.status.set("Lecteur retrouvé · " + match)
        else:
            self.status.set(f"Lecteurs trouvés · {len(choices)}. Choisissez le vôtre dans la liste.")

    def report(self, *args):
        self.tray.update(self.active, self.status.get())
        self.meter.note(self.status.get())

    def help(self, *args):
        name = self.name.get().strip()[:40] or "DHRSS"
        self.hint.set(HELP[MODES[self.profile.get()]].format(name=name))

    def choose(self):
        path = filedialog.askopenfilename(title="Choisir soloist.exe" if WINDOWS else "Choisir Soloist Linux ARM64 (.tar.gz)",
                                          filetypes=[("Soloist", "*.exe" if WINDOWS else "*.tar.gz")])
        if path:
            self.file.set(path)

    def toggle(self):
        if self.active:
            self.status.set("Arrêt en cours…")
            self.stop.set()
            self.play.configure(state="disabled")
        else:
            self.start(False)

    def lock(self, locked):
        for w in self.controls:
            w.configure(state="disabled" if locked else ("readonly" if isinstance(w, ttk.Combobox) and w is not self.picker else "normal"))
        self.check.configure(state="disabled" if locked else "normal")
        self.active = locked
        self.tray.update(locked, self.status.get())

    def start(self, check):
        if self.active:
            return
        try:
            selection = self.ip.get().strip()
            device = self.players.get(selection)
            ip = private_ip(device["ip"] if device else selection)
        except ValueError:
            self.status.set("Indiquez l’adresse IPv4 locale du lecteur, par exemple 192.168.10.40.")
            return
        try:
            name = bridge_name(self.name.get())
        except ValueError as error:
            self.status.set(str(error))
            return
        if not check:
            self.meter.reset()
        self.lock(True)
        self.stop.clear()
        self.play.configure(text="Vérification…" if check else "Arrêter DHRSS",
                            state="disabled" if check else "normal")
        self.status.set("Vérification en cours…" if check else "Démarrage en cours…")
        options = dict(ip=ip, player=selection if device else "", name=name, client=self.file.get().strip(), mode=MODES[self.profile.get()])
        key = "" if check else self.key.get().strip()
        if not check:
            self.key.set("")
        threading.Thread(target=perform, args=(options, key, check, self.events, self.stop, self.folder, self.meter)).start()

    def poll(self):
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "players":
                self.found(value)
            elif kind == "action":
                if self.closing:
                    continue
                if value == 1:
                    if not self.active and not (self.folder / "reglages.json").exists():
                        self.show()
                    else:
                        self.toggle()
                elif value == 2:
                    self.show()
                elif value == 3:
                    self.tray.focus()
                    if self.monitor is None:
                        self.monitor = Monitor(self.root, self.meter, FONT)
                    else:
                        self.monitor.show()
                elif value == 4:
                    try:
                        login(not self.tray.auto)
                        self.tray.auto = not self.tray.auto
                        self.tray.update(self.active, self.status.get())
                    except Exception:
                        self.show()
                        self.status.set("Installez l’application dans un dossier permanent et vérifiez les permissions.")
                elif value == 5:
                    webbrowser.open(GUIDE)
                elif value == 6:
                    self.close()
                    if not self.active:
                        return
            elif kind == "done":
                if self.closing:
                    self.tray.close()
                    self.root.destroy()
                    return
                self.lock(False)
                self.play.configure(text="Démarrer DHRSS", state="normal")
            elif kind == "state":
                self.status.set(STATUS.get(value, value).replace("DHRSS", self.name.get()))
            else:
                self.status.set(value)
        self.root.after(120, self.poll)

    def show(self):
        self.root.deiconify()
        self.tray.focus()
        self.root.lift()
        self.root.focus_force()

    def close(self):
        if self.active:
            self.closing = True
            self.stop.set()
            self.status.set("Fermeture de la session…")
        else:
            self.tray.close()
            self.root.destroy()


if __name__ == "__main__":
    os.umask(0o077)
    root = tk.Tk()
    if "--self-test" in sys.argv:
        import tempfile
        if WINDOWS:
            import sounddevice
        else:
            import importlib.util
            import mac_engine
            if getattr(sys, "frozen", False):
                for module in ("desktop_audio", "sounddevice", "_sounddevice"):
                    if importlib.util.find_spec(module):
                        raise RuntimeError("Module de capture audio inattendu.")
                for filename in ("arm64.json", "sink.conf", "guest-init.sh", "guest-dhcp.sh"):
                    if not (mac_engine.TOOLS / filename).is_file():
                        raise RuntimeError("Composant du moteur absent.")
        with tempfile.TemporaryDirectory() as test:
            window = Window(root, Path(test))
            root.update()
            window.name.set("Salon")
            if "Salon" not in window.hint.get():
                raise RuntimeError("Échec du renommage")
            window.start(True)
            if window.active or "IPv4" not in window.status.get():
                raise RuntimeError("Échec du contrôle de l’interface")
            window.found([dict(ip="192.168.10.40", label="Lecteur de test", pioneer=True)])
            if window.ip.get() != "Lecteur de test" or MODES[window.profile.get()] != "pioneer":
                raise RuntimeError("Échec du choix du lecteur")
            window.found([dict(ip="192.168.10.41", label="Salon", pioneer=False),
                          dict(ip="192.168.10.42", label="Salon", pioneer=False)])
            if window.ip.get() != "192.168.10.40" or len(window.players) != 2:
                raise RuntimeError("Échec du choix entre deux lecteurs")
            if not WINDOWS and (window.tray.item.button().title() or not window.tray.item.button().image()):
                raise RuntimeError("Icône de barre des menus incorrecte")
            root.withdraw()
            root.update()
            window.tray.choose(3)
            window.poll()
            root.update()
            if not window.monitor.window.winfo_viewable():
                raise RuntimeError("Échec du moniteur")
            window.monitor.hide()
            window.tray.choose(2)
            window.poll()
            root.update()
            if not root.winfo_viewable():
                raise RuntimeError("Échec du rappel des réglages")
            window.close()
    else:
        Window(root, home())
        root.mainloop()
