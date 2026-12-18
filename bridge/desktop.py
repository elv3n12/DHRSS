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

from tray import Tray, login
from monitor import Meter, Monitor

from desktop_audio import Audio, WINDOWS, home, select_device, validate
import relay
from serveur_musique import reader
from upnp import Renderer, private_ip, require, bridge_name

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
        reader(ip)
        binary = Path(options["client"])
        validate(binary)
        mode = options["mode"]
        if check:
            import sounddevice as sd
            select_device(sd)
            if mode != "catalogue":
                unit = Renderer(ip)
                unit.audio_type()
                unit.check_free()
                if mode in ("pioneer", "continu"):
                    require(unit.model == "N-50AE", "Choisissez le mode UPnP ou manuel pour ce modèle.")
                message = "Client, câble virtuel et transport UPnP disponibles. Test sans lecture."
            else:
                message = "Client et câble virtuel disponibles. Testez la piste sur le lecteur."
            events.put(("message", message))
            return
        (folder / "etat").mkdir(mode=0o700, exist_ok=True)
        client = Audio(binary, folder, events, options["name"])
        if key:
            client.associate(key)
            key = ""
        elif not any((folder / "etat").iterdir()):
            raise ValueError("Saisissez votre clé Soloist pour la première utilisation.")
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
        self.ip = tk.StringVar(value=options.get("ip", ""))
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
        label(2, "01    Adresse IP du lecteur")
        name_label = tk.Label(box, text="Nom du pont", bg=BG, fg=TEXT, font=(FONT, 12, "bold"))
        name_label.grid(row=2, column=1, sticky="w", padx=(8, 0), pady=(8, 3))
        for col, var in enumerate((self.ip, self.name)):
            item = ttk.Entry(box, textvariable=var, width=23)
            item.grid(row=3, column=col, sticky="ew", padx=(8 if col else 0, 0))
            self.controls.append(item)
        combo = ttk.Combobox(box, textvariable=self.profile, values=list(MODES), state="readonly")
        combo.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(7, 0))
        self.controls.append(combo)
        label(5, "02    Programme Soloist")
        link(5, "Télécharger", SITE + "reference/downloads-and-updates")
        field(6, self.file)
        browse = ttk.Button(box, text="Choisir…", command=self.choose)
        browse.grid(row=6, column=1, padx=(8, 0), sticky="e")
        self.controls.append(browse)
        label(7, "Clé personnelle · à la première utilisation")
        link(7, "Obtenir la clé", SITE + "concepts/authentication")
        field(8, self.key, show="•")
        cable = "VB-CABLE" if WINDOWS else "BlackHole 2ch"
        label(9, "03    Sortie audio dédiée  ·  " + cable)
        link(9, "Installer", "https://vb-audio.com/Cable/" if WINDOWS else "https://existential.audio/blackhole/")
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

    def report(self, *args):
        self.tray.update(self.active, self.status.get())
        self.meter.note(self.status.get())

    def help(self, *args):
        name = self.name.get().strip()[:40] or "DHRSS"
        self.hint.set(HELP[MODES[self.profile.get()]].format(name=name))

    def choose(self):
        path = filedialog.askopenfilename(title="Choisir soloist.exe" if WINDOWS else "Choisir soloist")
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
            w.configure(state="disabled" if locked else ("readonly" if isinstance(w, ttk.Combobox) else "normal"))
        self.check.configure(state="disabled" if locked else "normal")
        self.active = locked
        self.tray.update(locked, self.status.get())

    def start(self, check):
        if self.active:
            return
        try:
            ip = private_ip(self.ip.get().strip())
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
        options = dict(ip=ip, name=name, client=self.file.get().strip(), mode=MODES[self.profile.get()])
        key = "" if check else self.key.get().strip()
        if not check:
            self.key.set("")
        threading.Thread(target=perform, args=(options, key, check, self.events, self.stop, self.folder, self.meter)).start()

    def poll(self):
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "action":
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
        import sounddevice
        with tempfile.TemporaryDirectory() as test:
            window = Window(root, Path(test))
            root.update()
            window.name.set("Salon")
            if "Salon" not in window.hint.get():
                raise RuntimeError("Échec du renommage")
            window.start(True)
            if window.active or "IPv4" not in window.status.get():
                raise RuntimeError("Échec du contrôle de l’interface")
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
