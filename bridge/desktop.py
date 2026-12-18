"""DHRSS for Apple silicon and Windows x64."""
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
from profiles import Choice, Detection, LABELS, detect_for_start, restore
from monitor import Meter, Monitor
from client_setup import prepare_client

if not WINDOWS and not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import relay
from serveur_musique import reader
from upnp import Renderer, private_ip, require, bridge_name, find_players

SITE = "https://developer.spotify.com/personal/documentation/soloist/"
GUIDE = "https://github.com/elv3n12/DHRSS#readme"
MODES = {label: mode for mode, label in LABELS.items()}
HELP = {
    "catalogue": "On your player, open Music Server → {name} and select the live track.",
    "upnp": "Starting playback may switch your receiver’s input.",
    "pioneer": "Leave Network idle. New artwork can briefly pause audio.",
    "continu": "Leave Network free. The first track’s artwork stays on screen.",
}
STATUS = {"idle": "Ready. Select DHRSS in Spotify.", "playing": "Playing from Spotify",
          "paused": "Paused", "buffering": "Buffering…"}
BG, TEXT, MUTED, ACCENT = "#f2f3f6", "#18191c", "#535861", "#0064dc"
FONT = "Segoe UI" if WINDOWS else "Helvetica Neue"
if not WINDOWS:
    BG, TEXT, MUTED, ACCENT = ("systemWindowBackgroundColor", "systemLabelColor",
                                "systemSecondaryLabelColor", "systemLinkColor")


def home():
    base = Path(os.environ["LOCALAPPDATA"]) if WINDOWS else Path.home() / "Library/Application Support"
    folder = base / "DHRSS"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not folder.is_symlink() and folder.is_dir(), "Invalid settings folder.")
    if not WINDOWS:
        require(folder.stat().st_uid == os.getuid(), "Check ownership of the DHRSS folder.")
        folder.chmod(0o700)
    return folder


class Report(logging.Handler):
    def __init__(self, events):
        super().__init__()
        self.events = events

    def emit(self, record):
        args = getattr(record, "msg", "")
        if "The player at this address has changed" in str(args):
            self.events.put(("message", "The player at this address has changed. Scan again."))
        elif str(args).startswith("Interrupted"):
            self.events.put(("message", "Playback interrupted. Check the player input and queue."))
        elif str(args).startswith("Connecting"):
            self.events.put(("message", "Connecting to your player…"))
        elif "nonzero blocks" in str(args) and not str(args).startswith("End"):
            self.events.put(("message", "Streaming  ·  Stereo WAV, 24-bit / 44.1 kHz"))


def perform(options, key, check, events, stop, folder, meter, legacy=""):
    try:
        ip = private_ip(options["ip"])
        target = reader(ip)
        state = folder / "etat"
        if not check and not key and not (state.is_dir() and any(state.iterdir())):
            raise ValueError("Enter your Spotify Soloist Key to activate the service.")
        binary = prepare_client(folder, WINDOWS, events, legacy)
        if stop.is_set():
            return
        mode = options["mode"]
        if WINDOWS:
            from desktop_audio import Audio, select_device, validate
            validate(binary)
            if check:
                import sounddevice as sd
                select_device(sd)
            checked = "Soloist and VB-CABLE are ready."
        else:
            from mac_engine import VirtualAudio, prepare
            engine = prepare(binary, folder, events, verify=check)
            checked = "24-bit PCM output verified."
        if check:
            if mode != "catalogue":
                unit = Renderer(ip)
                require(unit.identity == options["identity"], "Player changed. Scan again.")
                unit.audio_type()
                unit.check_free()
                if mode in ("pioneer", "continu"):
                    require(unit.model == "N-50AE", "Choose UPnP or Music Server for this player.")
                checked += " UPnP control is available."
            events.put(("message", checked))
            return
        state.mkdir(mode=0o700, exist_ok=True)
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
        events.put(("message", "Service off."))
    except ValueError as exc:
        events.put(("message", str(exc)))
    except Exception as exc:
        events.put(("message", f"Could not start ({type(exc).__name__}). See the setup guide."))
    finally:
        events.put(("done", None))


class Window:
    def __init__(self, root, folder, run_service=perform):
        self.root, self.folder = root, folder
        self.run_service = run_service
        self.native = None
        if not WINDOWS and "--self-test" not in sys.argv:
            root.withdraw()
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
        root.title("DHRSS   ·   Preferences")
        root.configure(background=BG)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", root.withdraw)
        self.tray = Tray(self.events)
        style = ttk.Style(root)
        style.theme_use("clam" if WINDOWS else "aqua")
        if WINDOWS:
            style.configure(".", font=(FONT, 12), foreground=TEXT, background=BG)
            style.configure("TEntry", padding=8, fieldbackground="white", bordercolor="#c9ced6")
            style.configure("TCombobox", padding=7, bordercolor="#c9ced6", fieldbackground="white")
            style.map("TCombobox", fieldbackground=[("disabled", "#eaedf2"), ("readonly", "white")])
            style.map("TEntry", foreground=[("disabled", MUTED)], fieldbackground=[("disabled", "#eaedf2")])
            style.configure("TButton", padding=(12, 8), background="#dfe4ec", borderwidth=0)
            style.configure("More.TButton", padding=(0, 4), background=BG, foreground=ACCENT, borderwidth=0,
                            font=(FONT, 12, "bold"))
            style.map("More.TButton", background=[("active", "#dfe4ec")])
            style.configure("TCheckbutton", padding=(0, 2), indicatorcolor="white", background=BG)
            style.map("TCheckbutton", indicatorcolor=[("selected", "#b9d9ff")], foreground=[("disabled", MUTED)])
        else:
            style.configure("TButton", font="TkDefaultFont")
            style.configure("More.TButton", font="TkDefaultFont", foreground=ACCENT)
            style.configure("TCombobox", padding=4)
            style.configure("TEntry", padding=5)
        header = tk.Frame(root, bg=BG, padx=24, pady=12)
        header.grid(row=0, sticky="ew")
        title = tk.Label(header, text="DHRSS", font=(FONT, 18, "bold"), fg=TEXT, bg=BG)
        title.pack(side="left")
        guide = ttk.Button(header, text="Setup guide ↗", command=lambda: webbrowser.open(GUIDE),
                           style="More.TButton")
        guide.pack(side="right")
        ttk.Separator(root).grid(row=1, sticky="ew")
        box = tk.Frame(root, bg=BG, padx=24, pady=9)
        box.grid(row=2)
        box.columnconfigure(0, weight=1, minsize=302)
        self.name = tk.StringVar(value=options.get("name", "DHRSS"))
        saved = options.get("ip", "")
        self.players = {}
        self.searching = False
        label = options.get("player", "")
        if label and saved:
            self.players[label] = {"ip": saved, "label": label}
        self.ip = tk.StringVar(value=label or saved)
        self.legacy = options.get("client", "")
        self.first = not (saved and (folder / "etat").is_dir() and any((folder / "etat").iterdir()))
        self.intro = "First start downloads Soloist directly from Spotify." if self.first else ""
        self.key = tk.StringVar()
        self.saved = {saved: options.get("last_profile", options)} if saved else {}
        self.background = "--background" in sys.argv and not self.first
        self.detected = self.debounce = None
        self.generation = 0
        self.pending = self.expanded = False
        self.profile = tk.StringVar(value=LABELS["auto"])
        self.autoplay = tk.BooleanVar()
        self.covers = tk.BooleanVar()
        self.hint = tk.StringVar()
        self.status = tk.StringVar(value=self.intro)
        self.controls = []

        def label(row, title, size=11, color=TEXT, bold=True, **kw):
            widget = tk.Label(box, text=title, bg=BG, fg=color, justify="left", anchor="w",
                              font=(FONT, size, "bold" if bold else "normal"), **kw)
            widget.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(8, 3))
            return widget

        def link(row, text, url):
            w = tk.Label(box, text=text + "  ↗", fg=ACCENT, bg=BG, cursor="hand2", font=(FONT, 11))
            w.grid(row=row, column=1, sticky="e", pady=(8, 3))
            w.bind("<Button-1>", lambda event: webbrowser.open(url))
            return w

        def field(row, variable, **kw):
            w = ttk.Entry(box, textvariable=variable, width=38, **kw)
            w.grid(row=row, column=0, columnspan=2, sticky="ew")
            self.controls.append(w)
            return w

        label(1, "Network player")
        self.picker = ttk.Combobox(box, textvariable=self.ip, width=26, values=list(self.players))
        self.picker.grid(row=2, column=0, sticky="ew")
        self.search = ttk.Button(box, text="Scan again", width=9, command=self.scan)
        self.search.grid(row=2, column=1, padx=(8, 0), sticky="ew")
        self.controls.extend((self.picker, self.search))
        label(3, "Device name in Spotify")
        field(4, self.name)
        self.key_label = label(5, "Spotify Soloist Key")
        self.key_link = link(5, "Get key", "https://developer.spotify.com/dashboard/soloist")
        self.key_entry = field(6, self.key, show="•")
        self.change_key = ttk.Button(box, text="Change key", command=self.edit_key, style="More.TButton")
        self.change_key.grid(row=5, column=1, sticky="e", pady=(8, 3))
        self.controls.append(self.change_key)
        self.change_key.grid_remove()
        if not self.first:
            self.saved_label()
        if WINDOWS:
            label(7, "VB-CABLE required for Windows", 11, MUTED, False)
            link(7, "Get VB-CABLE", "https://vb-audio.com/Cable/")

        group = tk.Frame(box, bg=BG)
        group.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        self.autoplay_btn = ttk.Checkbutton(group, variable=self.autoplay, command=self.changed,
                                             text="Start playback from Spotify")
        self.autoplay_btn.grid(row=0, column=0, sticky="w")
        self.covers_btn = ttk.Checkbutton(group, variable=self.covers, command=self.changed,
                                          text="Update cover art and track info")
        self.covers_btn.grid(row=1, column=0, sticky="w")
        self.controls.extend((self.autoplay_btn, self.covers_btn))
        tk.Label(group, textvariable=self.hint, bg=BG, fg=MUTED, anchor="w", justify="left",
                 font=(FONT, 11), wraplength=418).grid(row=2, column=0, sticky="ew", pady=(4, 5))
        self.advanced = ttk.Button(box, command=self.toggle_advanced, style="More.TButton")
        self.advanced.grid(row=9, column=0, sticky="w", pady=(6, 0))
        self.extra = tk.Frame(box, bg=BG)
        self.extra.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(3, 5))
        self.extra.columnconfigure(1, weight=1)
        self.summary = tk.StringVar()
        self.profile_label = tk.Label(self.extra, textvariable=self.summary, bg=BG, fg=TEXT,
                                      font=(FONT, 12, "bold"), anchor="w")
        self.profile_label.grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.combo = ttk.Combobox(self.extra, textvariable=self.profile, width=25, state="readonly")
        self.combo.grid(row=0, column=1, columnspan=2, sticky="ew")
        self.combo.bind("<<ComboboxSelected>>", self.changed)
        self.check = ttk.Button(self.extra, text="Check setup", command=lambda: self.start(True))
        self.check.grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.importer = ttk.Button(self.extra, text="Import Soloist…", command=self.choose)
        self.importer.grid(row=1, column=1, sticky="w", padx=8, pady=(6, 0))
        official = ttk.Button(self.extra, text="Get Soloist ↗", style="More.TButton",
                              command=lambda: webbrowser.open(SITE + "reference/downloads-and-updates"))
        official.grid(row=1, column=2, sticky="e", pady=(6, 0))
        self.controls.extend((self.combo, self.check, self.importer))
        self.service_on = False
        self.switch_value = tk.BooleanVar(value=False)
        self.service_label = tk.StringVar(value="OFF")
        service = tk.Frame(box, bg=BG)
        service.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(3, 5))
        service.columnconfigure(0, weight=1)
        self.play = ttk.Checkbutton(service, variable=self.switch_value, command=self.toggle,
                                    text="Activate Service", cursor="hand2")
        self.play.grid(row=0, column=0, sticky="ew")
        self.indicator = tk.Label(service, textvariable=self.service_label, bg=BG,
                                  fg=MUTED, font=(FONT, 10, "bold"), width=4)
        self.indicator.grid(row=0, column=1, padx=(4, 0), sticky="e")
        label(12, "", 11, MUTED, False, textvariable=self.status, wraplength=408)
        self.status.trace_add("write", self.report)
        self.tray.update(False, self.status.get())
        self.name.trace_add("write", self.help)
        self.ip.trace_add("write", self.selected)
        root.after(100, self.poll)
        if self.background:
            root.withdraw()
        self.selected()
        if WINDOWS:
            from windows_style import apply
            apply(self)
        elif "--self-test" not in sys.argv:
            from mac_preferences import Preferences
            self.native = Preferences(self)
            if not self.background:
                self.native.show()
        if not saved and "--self-test" not in sys.argv:
            root.after(350, self.scan)

    def saved_label(self):
        self.key_label.configure(text="Spotify Soloist Key   ·   Saved")
        self.key_link.grid_remove()
        self.key_entry.grid_remove()
        self.change_key.grid()

    def edit_key(self):
        self.change_key.grid_remove()
        self.key_label.configure(text="Spotify Soloist Key   ·   Optional")
        self.key_link.grid()
        self.key_entry.grid()
        self.key_entry.focus_set()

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
        previous = self.saved.get(ip, {})

        def worker():
            try:
                result = detect_for_start(ip, previous)
            except Exception:
                result = Detection(reason="Could not identify your player")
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
            self.status.set("The player at this address has changed. Check your selection.")
            self.background = False
            self.show()
        elif self.background:
            self.background = False
            if previous.get("mode") in ("pioneer", "continu", "upnp") and previous["mode"] not in result.allowed:
                self.status.set("Could not confirm auto-start. Check local network access and scan again.")
                self.show()
            else:
                self.start(False)
        elif result.reason:
            self.status.set(result.reason + ". Try Music Server or scan again.")
        else:
            self.status.set(self.intro)

    def buttons(self):
        if self.active:
            return
        state = "disabled" if self.pending or self.searching else "normal"
        self.play.configure(state=state)
        self.check.configure(state=state)
        self.importer.configure(state=state)

    def scan(self):
        if self.active or self.searching:
            return
        self.searching = True
        self.buttons()
        self.search.configure(text="Scanning…", state="disabled")
        self.status.set("Looking for players on your network…")

        def worker():
            try:
                self.events.put(("players", find_players()))
            except OSError:
                self.events.put(("players", None))
        threading.Thread(target=worker, daemon=True).start()

    def found(self, results):
        self.searching = False
        self.buttons()
        self.search.configure(text="Scan again", state="disabled" if self.active else "normal")
        if self.active:
            return
        if not results:
            if self.ip.get():
                self.selected()
            message = "No players found." if results == [] else "Network unavailable."
            self.status.set(message + " Check the network or enter a local IPv4 address.")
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
            self.status.set(self.intro)
        else:
            self.status.set(f"Select one of the {len(choices)} players found.")

    def report(self, *args):
        self.tray.update(self.service_on, self.status.get())
        self.meter.note(self.status.get())

    def help(self, *args):
        for widget in (self.autoplay_btn, self.covers_btn, self.profile_label, self.combo, self.extra):
            widget.grid_remove()
        self.advanced.configure(text=("▾  " if self.expanded else "▸  ") + "Advanced settings")
        if self.expanded:
            self.extra.grid()
        if self.detected is None:
            self.hint.set("Checking your player…" if self.pending else "Choose a player or enter its local IP address.")
            return
        family = self.detected.family
        choice = self.choice()
        mode = choice.mode(self.detected)
        if family != "catalogue":
            if self.expanded:
                self.summary.set("Player profile")
                self.profile_label.grid()
                self.combo.grid()
            if choice.profile == "auto":
                self.autoplay_btn.grid()
                if family == "pioneer" and choice.autoplay:
                    self.covers_btn.grid()
        name = self.name.get().strip()[:40] or "DHRSS"
        hint = HELP[mode].format(name=name)
        if choice.profile == "auto" and family == "upnp" and not choice.autoplay:
            hint += " Auto-start may switch inputs."
        self.hint.set(hint)

    def choose(self):
        if self.active or self.pending or self.searching:
            return
        title = "Import Soloist for Windows x64" if WINDOWS else "Import Soloist for Linux ARM64"
        path = filedialog.askopenfilename(parent=self.root, title=title,
                                          filetypes=[("Soloist", ("*.zip", "*.exe") if WINDOWS else "*.tar.gz")])
        if path:
            self.import_file(path)

    def import_file(self, path):
        if self.active or self.pending or self.searching:
            return
        self.lock(True)
        self.play.configure(state="disabled")
        self.status.set("Checking Soloist…")

        def worker():
            try:
                prepare_client(self.folder, WINDOWS, self.events, source=Path(path))
                self.events.put(("message", "Soloist installed. Turn on the service when ready."))
            except ValueError as error:
                self.events.put(("message", str(error)))
            except Exception:
                self.events.put(("message", "Soloist setup failed. Check your connection and the official download."))
            finally:
                self.events.put(("done", None))

        threading.Thread(target=worker).start()

    def set_service(self, enabled):
        # A diagnostic or an import locks the form without activating playback.
        self.service_on = enabled
        self.switch_value.set(enabled)
        self.service_label.set("ON" if enabled else "OFF")
        self.indicator.configure(fg=ACCENT if enabled else MUTED)
        self.tray.update(enabled, self.status.get())

    def toggle(self):
        if self.active:
            if self.play.instate(["disabled"]):
                return
            self.set_service(False)
            self.status.set("Stopping…")
            self.stop.set()
            self.play.configure(state="disabled")
        else:
            self.start(False)
        self.switch_value.set(self.service_on)

    def lock(self, locked, service=False):
        for w in self.controls:
            w.configure(state="disabled" if locked else ("readonly" if isinstance(w, ttk.Combobox) and w is not self.picker else "normal"))
        self.check.configure(state="disabled" if locked else "normal")
        self.active = locked
        self.set_service(locked and service)

    def start(self, check):
        if self.active or self.pending or self.searching:
            return
        try:
            selection = self.ip.get().strip()
            device = self.players.get(selection)
            ip = self.address()
        except ValueError:
            self.status.set("Select a player or enter its local IPv4 address.")
            return
        try:
            name = bridge_name(self.name.get())
            require(self.detected is not None, "Check your player before starting.")
            settings = self.choice().settings(self.detected)
        except ValueError as error:
            self.status.set(str(error))
            return
        if not check:
            self.meter.reset()
        self.lock(True, service=not check)
        self.stop.clear()
        self.play.configure(state="disabled" if check else "normal")
        self.status.set("Checking your setup…" if check else "Starting the service…")
        options = dict(ip=ip, player=selection if device else "", name=name, **settings)
        old = self.saved.get(ip, {})
        if old.get("mode") in ("pioneer", "continu", "upnp") and old["mode"] not in self.detected.allowed:
            # Keep the last working profile through temporary network failures.
            options["last_profile"] = {k: old[k] for k in ("identity", "profile", "autoplay", "covers", "mode") if k in old}
        key = "" if check else self.key.get().strip()
        if not check:
            self.key.set("")
        threading.Thread(target=self.run_service, args=(
            options, key, check, self.events, self.stop, self.folder, self.meter, self.legacy)).start()

    def poll(self):
        # A failed command must not detach the service and menu event pump.
        running = True
        try:
            running = self.process_events()
        finally:
            if running:
                visible = self.native and self.native.window.isVisible()
                self.root.after(40 if visible else 120, self.poll)

    def process_events(self):
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "players":
                self.found(value)
            elif kind == "detected":
                self.detected_player(*value)
            elif kind == "preferences":
                if self.native and not self.closing:
                    try:
                        value()
                    except Exception:
                        # Keep processing, including pending stop and close requests.
                        self.status.set("Could not apply that change. Check your settings and try again.")
            elif kind == "action":
                if self.closing:
                    continue
                if value == 1:
                    if not self.active and not (self.folder / "reglages.json").exists():
                        self.show()
                    else:
                        if self.native:
                            self.native.toggle()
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
                        self.tray.update(self.service_on, self.status.get())
                    except Exception:
                        self.show()
                        self.status.set("Install DHRSS in a permanent folder and check permissions.")
                elif value == 5:
                    webbrowser.open(GUIDE)
                elif value == 6:
                    self.close()
                    if not self.active:
                        return False
            elif kind == "done":
                if self.closing:
                    self.tray.close()
                    self.root.destroy()
                    return False
                self.lock(False)
                self.buttons()
            elif kind == "state":
                if value in ("idle", "playing", "paused", "buffering"):
                    self.first = False
                    self.intro = ""
                    self.saved_label()
                if value == "idle" and self.detected and self.choice().mode(self.detected) == "catalogue":
                    self.status.set("Open the live track in Music Server, then start Spotify.")
                else:
                    self.status.set(STATUS.get(value, value).replace("DHRSS", self.name.get()))
            else:
                self.status.set(value)
        if self.native and self.native.window.isVisible():
            self.native.refresh()
        return True

    def show(self):
        if self.native:
            self.native.show()
            return
        self.root.deiconify()
        self.tray.focus()
        self.root.lift()
        self.root.focus_force()

    def close(self):
        if self.active:
            self.set_service(False)
            self.closing = True
            self.stop.set()
            self.status.set("Closing session…")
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
                        raise RuntimeError("Unexpected audio capture module.")
                for filename in ("arm64.json", "sink.conf", "guest-init.sh", "guest-dhcp.sh"):
                    if not (mac_engine.TOOLS / filename).is_file():
                        raise RuntimeError("Missing engine component.")
        with tempfile.TemporaryDirectory() as test:
            launches = queue.Queue()

            def fake_service(options, *_):
                launches.put(options["name"])

            window = Window(root, Path(test), run_service=fake_service)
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
                    raise RuntimeError(f"Unexpected options for {mode}, got {window.choice()} {visible}")

            if window.importer.winfo_ismapped() or hasattr(window, "file") or not window.key_entry.cget("show"):
                raise RuntimeError("Unexpected client path, import button or unmasked key")
            window.saved_label()
            root.update()
            if window.key_entry.winfo_ismapped() or not window.change_key.winfo_ismapped():
                raise RuntimeError("Existing session should hide the key field")
            window.change_key.invoke()
            root.update()
            if not window.key_entry.winfo_ismapped():
                raise RuntimeError("Key field missing")
            window.play.invoke()
            if window.switch_value.get() or window.service_on or window.tray.active:
                raise RuntimeError("Invalid activation should leave the service off")
            window.lock(True)
            if window.service_on or window.tray.active:
                raise RuntimeError("Maintenance cannot switch the service on")
            window.lock(True, service=True)
            if not window.service_on or not window.switch_value.get() or not window.tray.active:
                raise RuntimeError("Inconsistent service state")
            window.play.invoke()
            if window.service_on or not window.stop.is_set() or window.tray.active:
                raise RuntimeError("Service stop failed")
            window.events.put(("done", None))
            window.process_events()
            if window.switch_value.get() or window.play.instate(["disabled"]):
                raise RuntimeError("Service control did not reset")
            window.start(True)
            if window.active or "IPv4" not in window.status.get():
                raise RuntimeError("UI check failed")
            window.found([dict(ip="192.168.10.40", label="Test player", pioneer=True)])
            simulate("pioneer")
            expect("pioneer", True, True)
            if window.combo.winfo_ismapped():
                raise RuntimeError("Advanced options must start collapsed")
            window.covers_btn.invoke()
            expect("continu", True, True)
            window.autoplay_btn.invoke()
            root.update()
            expect("catalogue", True, False)
            window.name.set("Living Room")
            if "Living Room" not in window.hint.get():
                raise RuntimeError("Rename failed")
            window.autoplay_btn.invoke()
            window.advanced.invoke()
            root.update()
            if not window.combo.winfo_ismapped():
                raise RuntimeError("Profile list unavailable")
            window.combo.set(LABELS["pioneer"])
            window.combo.event_generate("<<ComboboxSelected>>")
            root.update()
            expect("pioneer", False, False)
            window.found([dict(ip="192.168.10.41", label="Living Room", pioneer=False),
                          dict(ip="192.168.10.42", label="Living Room", pioneer=False)])
            if window.ip.get() != "192.168.10.40" or len(window.players) != 2:
                raise RuntimeError("Player selection failed")
            before = window.generation
            window.ip.set(next(iter(window.players)))
            window.detected_player(before, "192.168.10.40", Detection("pioneer"))
            if not window.pending:
                raise RuntimeError("Stale result accepted")
            simulate("upnp")
            expect("catalogue", True, False)
            window.autoplay_btn.invoke()
            expect("upnp", True, False)
            if LABELS["pioneer"] in window.combo["values"]:
                raise RuntimeError("Incompatible Pioneer profile offered")
            window.ip.set("192.168.10.50")
            simulate("catalogue")
            expect("catalogue", False, False)
            window.advanced.invoke()
            root.update()
            if window.combo.winfo_ismapped():
                raise RuntimeError("Unexpected profile list")
            if not WINDOWS and (window.tray.item.button().title() or not window.tray.item.button().image()):
                raise RuntimeError("Invalid menu bar icon")
            root.withdraw()
            root.update()
            window.tray.choose(3)
            window.process_events()
            root.update()
            if not window.monitor.window.winfo_viewable():
                raise RuntimeError("Monitor failed")
            window.monitor.hide()
            window.tray.choose(2)
            window.process_events()
            root.update()
            if not root.winfo_viewable():
                raise RuntimeError("Preferences failed to open")
            if not WINDOWS:
                from mac_preferences import Preferences
                root.withdraw()
                window.ip.set("192.168.10.55")
                simulate("pioneer")
                native = window.native = Preferences(window)
                window.show()
                root.update()
                if not native.window.isVisible() or native.covers.isHidden() or not native.profile.isHidden():
                    raise RuntimeError("Unexpected native controls")
                # Exercise the actual AppKit field editor during the Tk event
                # loop. Calling StringVar.set directly bypasses the deadlock.
                import AppKit
                native.name.selectText_(None)

                def type_and_start(timer):
                    editor = native.name.currentEditor()
                    for character in "Séjour 2":
                        editor.insertText_replacementRange_(character, editor.selectedRange())
                    native.play.performClick_(None)

                timer = AppKit.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(
                    0.05, False, type_and_start)
                root.after(600, root.quit)
                root.mainloop()
                timer.invalidate()
                window.process_events()
                if (window.name.get() != "Séjour 2" or launches.get(timeout=2) != "Séjour 2"
                        or not launches.empty()):
                    raise RuntimeError("The edited device name did not reach service startup")
                if not native.play.state() or native.service_text.stringValue() != "ON":
                    raise RuntimeError("Service switch not synchronized")
                native.play.performClick_(None)
                window.process_events()
                root.update()
                if window.service_on or native.play.state() or native.service_text.stringValue() != "OFF":
                    raise RuntimeError("Native service stop failed")
                window.events.put(("done", None))
                window.process_events()
                def failed_action():
                    raise ValueError("Simulated unavailable control")

                native.post(failed_action)
                native.autoplay.performClick_(None)
                window.process_events()
                if not native.covers.isHidden() or "Could not apply" not in window.status.get():
                    raise RuntimeError("Native controls did not recover from a failed action")
                native.advanced.performClick_(None)
                window.process_events()
                if native.profile.isHidden() or len(native.profile.itemTitles()) != 5:
                    raise RuntimeError("Missing Mac profiles")
                native.profile.selectItemWithTitle_(LABELS["continu"])
                native.target.perform_(native.profile)
                window.process_events()
                if window.choice().mode(window.detected) != "continu":
                    raise RuntimeError("Mac profile did not propagate")
                native.key.setStringValue_("temporary")
                window.key.set("temporary")
                native.window.performClose_(None)
                root.update()
                window.process_events()
                if native.key.stringValue() or window.key.get():
                    raise RuntimeError("Key was not cleared on close")
                window.tray.choose(2)
                window.process_events()
                if not native.window.isVisible():
                    raise RuntimeError("Native preferences did not reopen")
                native.window.close()
            window.close()
    else:
        Window(root, home())
        root.mainloop()
