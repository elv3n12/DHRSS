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
from profiles import Choice, Detection, LABELS, probe, restore
from monitor import Meter, Monitor

if not WINDOWS and not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import relay
from serveur_musique import reader
from upnp import Renderer, private_ip, require, bridge_name, find_players

SITE = "https://developer.spotify.com/personal/documentation/soloist/"
GUIDE = "https://github.com/elv3n12/DHRSS#readme"
MODES = {label: mode for mode, label in LABELS.items()}
HELP = {
    "catalogue": "Sur le lecteur, ouvrez Music Server → {name} et choisissez la piste en direct.",
    "upnp": "Ce mode peut changer l’entrée de l’ampli. Vérifiez qu’il est libre avant de lancer Spotify.",
    "pioneer": "L’entrée Network doit être libre. Le changement de pochette peut interrompre brièvement le son.",
    "continu": "L’entrée Network doit être libre. Le flux reste ouvert et la première pochette est conservée.",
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
        if "Le lecteur à cette adresse a changé" in str(args):
            self.events.put(("message", "Le lecteur à cette adresse a changé. Relancez la recherche."))
        elif str(args).startswith("Interruption"):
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
                require(unit.identity == options["identity"], "Le lecteur a changé. Relancez la recherche.")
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
                      mode == "continu", client.engine, stop, options["name"], meter, options["identity"])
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
        style.configure("More.TButton", padding=(0, 4), background=BG, foreground=ACCENT, borderwidth=0,
                        font=(FONT, 12, "bold"))
        style.map("More.TButton", background=[("active", "#e0e8e4")])
        style.configure("TCheckbutton", padding=(0, 2), indicatorcolor="white", background=BG)
        style.map("TCheckbutton", indicatorcolor=[("selected", ACCENT)], foreground=[("disabled", MUTED)])
        style.configure("Play.TButton", background=ACCENT, foreground="white", font=(FONT, 13, "bold"))
        style.map("Play.TButton", background=[("active", "#005249"), ("disabled", MUTED)])
        box = tk.Frame(root, bg=BG, padx=24, pady=13)
        box.grid()
        box.columnconfigure(0, weight=1)
        self.name = tk.StringVar(value=options.get("name", "DHRSS"))
        saved = options.get("ip", "")
        self.players = {}
        self.searching = False
        label = options.get("player", "")
        if label and saved:
            self.players[label] = {"ip": saved, "label": label}
        self.ip = tk.StringVar(value=label or saved)
        self.file = tk.StringVar(value=options.get("client", ""))
        self.key = tk.StringVar()
        self.saved = {saved: options.get("last_profile", options)} if saved else {}
        self.background = "--background" in sys.argv and bool(saved)
        self.detected = self.debounce = None
        self.generation = 0
        self.pending = self.expanded = False
        self.profile = tk.StringVar(value=LABELS["auto"])
        self.autoplay = tk.BooleanVar()
        self.covers = tk.BooleanVar()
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
            w.grid(row=row, column=0, columnspan=1 if row == 8 else 2, sticky="ew")
            self.controls.append(w)

        label(0, "DHRSS", 26, ACCENT)
        link(0, "Guide", GUIDE)
        label(1, "DLNA Hi-Res Streaming Server", 14)
        label(2, "01    Lecteur réseau ou adresse IP")
        name_label = tk.Label(box, text="Nom du pont", bg=BG, fg=TEXT, font=(FONT, 12, "bold"))
        name_label.grid(row=2, column=1, sticky="w", padx=(8, 0), pady=(8, 3))
        self.picker = ttk.Combobox(box, textvariable=self.ip, width=35, values=list(self.players))
        self.picker.grid(row=3, column=0, sticky="ew")
        self.controls.append(self.picker)
        name_entry = ttk.Entry(box, textvariable=self.name, width=22)
        name_entry.grid(row=3, column=1, sticky="ew", padx=(8, 0))
        self.controls.append(name_entry)
        self.search = ttk.Button(box, text="Rechercher les lecteurs", command=self.scan)
        self.search.grid(row=4, column=1, padx=(8, 0), pady=(7, 0), sticky="ew")
        self.controls.append(self.search)
        self.summary = tk.StringVar()
        tk.Label(box, textvariable=self.summary, bg=BG, fg=ACCENT, anchor="w", justify="left",
                 font=(FONT, 12, "bold"), wraplength=310).grid(row=4, column=0, sticky="ew", pady=(7, 0))

        options_box = tk.Frame(box, bg=BG)
        options_box.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        options_box.columnconfigure(1, weight=1)
        self.autoplay_btn = ttk.Checkbutton(options_box, variable=self.autoplay, command=self.changed,
                                             text="Démarrer le lecteur automatiquement depuis Spotify")
        self.autoplay_btn.grid(row=0, column=0, columnspan=2, sticky="w", pady=2)
        self.covers_btn = ttk.Checkbutton(options_box, variable=self.covers, command=self.changed,
                                          text="Actualiser la pochette et les titres à chaque morceau")
        self.covers_btn.grid(row=1, column=0, columnspan=2, sticky="w", pady=2)
        self.controls.extend((self.autoplay_btn, self.covers_btn))
        tk.Label(options_box, textvariable=self.hint, bg=BG, fg=MUTED, anchor="w", justify="left",
                 font=(FONT, 12), wraplength=510).grid(row=2, column=0, columnspan=2, sticky="ew", pady=(3, 5))
        self.advanced = ttk.Button(options_box, command=self.toggle_advanced, style="More.TButton")
        self.advanced.grid(row=3, column=0, sticky="w")
        self.combo = ttk.Combobox(options_box, textvariable=self.profile, width=34, state="readonly")
        self.combo.grid(row=3, column=1, sticky="ew", padx=(8, 0))
        self.combo.bind("<<ComboboxSelected>>", self.changed)
        self.controls.append(self.combo)
        ttk.Separator(box).grid(row=6, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        label(7, "02    Programme Soloist" if WINDOWS else "02    Soloist Linux ARM64 (.tar.gz)")
        link(7, "Télécharger", SITE + "reference/downloads-and-updates")
        field(8, self.file)
        browse = ttk.Button(box, text="Choisir…", command=self.choose)
        browse.grid(row=8, column=1, padx=(8, 0), sticky="e")
        self.controls.append(browse)
        label(9, "Clé personnelle · à la première utilisation")
        link(9, "Obtenir la clé", SITE + "concepts/authentication")
        field(10, self.key, show="•")
        if WINDOWS:
            label(11, "Sortie audio dédiée  ·  VB-CABLE", 11, MUTED, False)
            link(11, "Installer", "https://vb-audio.com/Cable/")
        else:
            label(11, "Moteur isolé  ·  Aucun accès au micro du Mac", 11, MUTED, False)
        self.play = ttk.Button(box, text="Démarrer DHRSS", style="Play.TButton", command=self.toggle)
        self.play.grid(row=12, column=0, sticky="ew", pady=10)
        self.check = ttk.Button(box, text="Vérifier", command=lambda: self.start(True))
        self.check.grid(row=12, column=1, sticky="ew", padx=(8, 0))
        label(13, "", 12, ACCENT, False, textvariable=self.status, wraplength=495, height=2)
        self.status.trace_add("write", self.report)
        self.tray.update(False, self.status.get())
        self.name.trace_add("write", self.help)
        self.ip.trace_add("write", self.selected)
        root.after(100, self.poll)
        if self.background:
            root.withdraw()
        self.selected()
        if not saved and "--self-test" not in sys.argv:
            root.after(350, self.scan)

    def toggle_advanced(self):
        self.expanded = not self.expanded
        self.help()

    def address(self):
        selection = self.ip.get().strip()
        return private_ip(self.players.get(selection, {}).get("ip", selection))

    def choice(self):
        return Choice(MODES[self.profile.get()], self.autoplay.get(), self.covers.get())

    def changed(self, event=None):
        if self.detected:
            self.saved[self.address()] = self.choice().settings(self.detected)
        self.help()

    def selected(self, *args):
        self.generation += 1
        self.detected = None
        self.expanded = False
        if self.debounce:
            self.root.after_cancel(self.debounce)
            self.debounce = None
        try:
            ip = self.address()
        except ValueError:
            self.pending = False
            self.help()
            self.buttons()
            return
        self.pending = True
        self.help()
        self.buttons()
        self.debounce = self.root.after(350, self.inspect, self.generation, ip)

    def inspect(self, generation, ip):
        self.debounce = None

        def worker():
            try:
                result = probe(ip)
            except Exception:
                result = Detection(reason="Identification du lecteur impossible")
            self.events.put(("detected", (generation, ip, result)))
        threading.Thread(target=worker, daemon=True).start()

    def detected_player(self, generation, ip, result):
        if generation != self.generation or self.active:
            return
        self.pending = False
        self.detected = result
        previous = self.saved.get(ip, {})
        settings = restore(result, previous)
        self.combo.configure(values=[LABELS[k] for k in result.allowed])
        self.profile.set(LABELS[settings.profile])
        self.autoplay.set(settings.autoplay)
        self.covers.set(settings.covers)
        self.buttons()
        self.help()
        if previous.get("identity") and result.identity and previous["identity"] != result.identity:
            self.status.set("Le lecteur à cette adresse a changé. Vérifiez votre sélection.")
            self.background = False
            self.show()
        elif self.background:
            self.background = False
            self.start(False)
        elif result.reason:
            self.status.set(result.reason + ". Essayez Music Server ou relancez la recherche.")
        else:
            self.status.set("Lecteur reconnu. Les réglages s’appliqueront au démarrage du pont.")

    def buttons(self):
        if self.active:
            return
        state = "disabled" if self.pending or self.searching else "normal"
        self.play.configure(state=state)
        self.check.configure(state=state)

    def scan(self):
        if self.active or self.searching:
            return
        self.searching = True
        self.buttons()
        self.search.configure(text="Recherche…", state="disabled")
        self.status.set("Recherche des lecteurs UPnP sur votre réseau local…")

        def worker():
            try:
                self.events.put(("players", find_players()))
            except OSError:
                self.events.put(("players", None))
        threading.Thread(target=worker, daemon=True).start()

    def found(self, results):
        self.searching = False
        self.buttons()
        self.search.configure(text="Rechercher les lecteurs", state="disabled" if self.active else "normal")
        if self.active:
            return
        if not results:
            if self.ip.get():
                self.selected()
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
        elif match:
            self.ip.set(match)
            self.status.set("Lecteur retrouvé · " + match)
        else:
            self.status.set(f"Lecteurs trouvés · {len(choices)}. Choisissez le vôtre dans la liste.")

    def report(self, *args):
        self.tray.update(self.active, self.status.get())
        self.meter.note(self.status.get())

    def help(self, *args):
        for widget in (self.autoplay_btn, self.covers_btn, self.advanced, self.combo):
            widget.grid_remove()
        if self.detected is None:
            if self.pending:
                self.summary.set("Vérification du lecteur…")
                self.hint.set("DHRSS vérifie les fonctions disponibles sans lancer de musique.")
                return
            self.summary.set("Détection automatique")
            self.hint.set("Sélectionnez un lecteur ou saisissez son adresse IP locale.")
            return
        family = self.detected.family
        choice = self.choice()
        mode = choice.mode(self.detected)
        auto = choice.profile == "auto"
        if family != "catalogue":
            self.advanced.grid()
            self.advanced.configure(text=("▾  " if self.expanded else "▸  ") + "Réglages avancés")
            if self.expanded:
                self.combo.grid()
            if auto:
                self.autoplay_btn.grid()
                if family == "pioneer" and choice.autoplay:
                    self.covers_btn.grid()
        if auto:
            label = {"catalogue": "Music Server", "upnp": "UPnP standard", "pioneer": "Pioneer N-50AE"}[family]
            self.summary.set("Profil automatique  ·  " + label)
        else:
            self.summary.set("Profil manuel  ·  " + {"catalogue": "Music Server", "upnp": "UPnP standard",
                                                   "pioneer": "Pioneer avec pochette", "continu": "Pioneer en continu"}[mode])
        name = self.name.get().strip()[:40] or "DHRSS"
        hint = HELP[mode].format(name=name)
        if auto and family == "upnp" and not choice.autoplay:
            hint += " Le démarrage depuis Spotify peut changer l’entrée de l’ampli."
        self.hint.set(hint)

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
        if self.active or self.pending or self.searching:
            return
        try:
            selection = self.ip.get().strip()
            device = self.players.get(selection)
            ip = self.address()
        except ValueError:
            self.status.set("Indiquez l’adresse IPv4 locale du lecteur, par exemple 192.168.10.40.")
            return
        try:
            name = bridge_name(self.name.get())
            require(self.detected is not None, "Vérifiez le lecteur avant de démarrer.")
            settings = self.choice().settings(self.detected)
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
        options = dict(ip=ip, player=selection if device else "", name=name,
                       client=self.file.get().strip(), **settings)
        old = self.saved.get(ip, {})
        if self.detected.reason and old.get("mode") in ("pioneer", "continu", "upnp"):
            # Une panne temporaire ne doit pas écraser le dernier profil utilisé.
            options["last_profile"] = {k: old[k] for k in ("identity", "profile", "autoplay", "covers", "mode") if k in old}
        key = "" if check else self.key.get().strip()
        if not check:
            self.key.set("")
        threading.Thread(target=perform, args=(options, key, check, self.events, self.stop, self.folder, self.meter)).start()

    def poll(self):
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "players":
                self.found(value)
            elif kind == "detected":
                self.detected_player(*value)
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
                if value == "idle" and self.detected and self.choice().mode(self.detected) == "catalogue":
                    self.status.set("Ouvrez la piste dans Music Server avant de lancer Spotify.")
                else:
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
            def simulate(family):
                root.after_cancel(window.debounce)
                window.debounce = None
                window.detected_player(window.generation, window.address(), Detection(family, family))
                root.update()

            def expect(mode, automatic, artwork):
                root.update_idletasks()
                visible = (bool(window.autoplay_btn.winfo_ismapped()), bool(window.covers_btn.winfo_ismapped()))
                if window.choice().mode(window.detected) != mode or visible != (automatic, artwork):
                    raise RuntimeError(f"Options incorrectes pour {mode}, obtenu {window.choice()} {visible}")

            window.start(True)
            if window.active or "IPv4" not in window.status.get():
                raise RuntimeError("Échec du contrôle de l’interface")
            window.found([dict(ip="192.168.10.40", label="Lecteur de test", pioneer=True)])
            simulate("pioneer")
            expect("pioneer", True, True)
            if window.combo.winfo_ismapped():
                raise RuntimeError("Le choix avancé doit être replié")
            window.covers_btn.invoke()
            expect("continu", True, True)
            window.autoplay_btn.invoke()
            root.update()
            expect("catalogue", True, False)
            window.name.set("Salon")
            if "Salon" not in window.hint.get():
                raise RuntimeError("Échec du renommage")
            window.autoplay_btn.invoke()
            window.advanced.invoke()
            root.update()
            if not window.combo.winfo_ismapped():
                raise RuntimeError("Sélecteur inaccessible")
            window.combo.set(LABELS["pioneer"])
            window.combo.event_generate("<<ComboboxSelected>>")
            root.update()
            expect("pioneer", False, False)
            window.found([dict(ip="192.168.10.41", label="Salon", pioneer=False),
                          dict(ip="192.168.10.42", label="Salon", pioneer=False)])
            if window.ip.get() != "192.168.10.40" or len(window.players) != 2:
                raise RuntimeError("Échec du choix entre deux lecteurs")
            before = window.generation
            window.ip.set(next(iter(window.players)))
            window.detected_player(before, "192.168.10.40", Detection("pioneer"))
            if not window.pending:
                raise RuntimeError("Résultat périmé accepté")
            simulate("upnp")
            expect("catalogue", True, False)
            window.autoplay_btn.invoke()
            expect("upnp", True, False)
            if LABELS["pioneer"] in window.combo["values"]:
                raise RuntimeError("Profil Pioneer incompatible proposé")
            window.ip.set("192.168.10.50")
            simulate("catalogue")
            expect("catalogue", False, False)
            if window.advanced.winfo_ismapped():
                raise RuntimeError("Réglages sans objet")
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
