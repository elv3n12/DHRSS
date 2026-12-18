"""Mesures de sortie en mémoire. Aucun échantillon ni identifiant conservé."""
from collections import deque
import math
import struct
import threading
import time

RATE = 44100
BG, INK, SOFT, MINT = "#092f32", "#effaf4", "#b2ccc7", "#73f2bc"


class Meter:
    def __init__(self):
        self.lock = threading.Lock()
        self.entries = deque(maxlen=6)
        self.reset()

    def reset(self):
        with self.lock:
            self.frames = self.left = self.right = self.queued = self.padding = 0
            self.last_write = None

    def note(self, message):
        text = message.replace("\n", " ")[:64]
        if not self.entries or self.entries[-1][1] != text:
            self.entries.append((time.strftime("%H:%M:%S"), text))

    def observe(self, block, stream):
        # Appelé uniquement après une écriture HTTP réussie, jamais depuis le fil audio.
        left = right = 0
        for l, r in struct.iter_unpack("<3s3s", block):
            left = max(left, abs(int.from_bytes(l, "little", signed=True)))
            right = max(right, abs(int.from_bytes(r, "little", signed=True)))
        with self.lock:
            self.frames += len(block) // 6
            self.last_write = time.monotonic()
            self.left, self.right = max(left, self.left), max(right, self.right)
            self.queued = round(len(stream.pending) * 1000 / (6 * RATE)) if stream else 0
            self.padding = stream.padded if stream else 0

    def sample(self):
        with self.lock:
            live = self.last_write is not None and time.monotonic() - self.last_write < 1
            result = (live, self.frames, self.queued if live else 0, self.padding,
                      (self.left, self.right) if live else (0, 0))
            self.left = self.right = 0
            return result


class Monitor:
    def __init__(self, parent, meter, family):
        import tkinter as tk
        self.window = tk.Toplevel(parent)
        self.window.title("DHRSS   ·   Live Monitor")
        self.window.configure(bg=BG, padx=24, pady=20)
        self.window.resizable(False, False)
        self.window.protocol("WM_DELETE_WINDOW", self.hide)
        self.meter = meter
        self.timer = None

        def line(text, size=12, color=INK, bold=False):
            label = tk.Label(self.window, bg=BG, fg=color, justify="left", anchor="w", text=text,
                             font=(family, size, "bold" if bold else "normal"))
            label.pack(fill="x", pady=3)
            return label

        line("DHRSS     /     LIVE MONITOR", 11, MINT, True)
        self.status = line("En attente du lecteur", 20, INK, True)
        line("Sortie DLNA   ·   WAV 24 bits   /   44,1 kHz   /   stéréo", 13)
        line("Qualité de la source à vérifier dans Spotify", 11, SOFT)
        self.bars = tk.Canvas(self.window, width=480, height=76, bg=BG, highlightthickness=0)
        self.bars.pack(pady=9, fill="x")
        self.count = line("", 15, MINT, True)
        self.details = line("", 12, SOFT)
        line("Journal de la session", 13, INK, True)
        self.journal = line("", 11, SOFT)
        self.journal.configure(width=66, height=6, anchor="nw")
        self.show()

    def show(self):
        self.window.deiconify()
        self.window.lift()
        if self.timer is None:
            self.refresh()

    def hide(self):
        self.window.withdraw()
        if self.timer is not None:
            self.window.after_cancel(self.timer)
            self.timer = None

    def refresh(self):
        active, count, queued, padding, peaks = self.meter.sample()
        self.status.configure(text="Flux transmis" if active else "En attente du lecteur")
        self.bars.delete("all")
        for i, peak in enumerate(peaks):
            y = 18 + i * 36
            level = 20 * math.log10(peak / 8388608) if peak else -math.inf
            self.bars.create_text(8, y, text="GD"[i], fill=INK)
            for k in range(40):
                x = 25 + k * 9
                color = (MINT if k < 37 else "#ffd07a") if level > -60 + k * 1.5 else "#215053"
                self.bars.create_rectangle(x, y-8, x+7, y+8, width=0, fill=color)
            db = f"{level:.1f}" if peak else "−∞"
            self.bars.create_text(478, y, text=db + " dBFS", anchor="e", fill=SOFT)
        self.count.configure(text=f"{count:,} trames envoyées".replace(",", " "))
        self.details.configure(text=f"Tampon  {queued} ms     ·     Silence ajouté  {padding} trames")
        self.journal.configure(text="\n".join(f"{t}   {s}" for t, s in self.meter.entries))
        self.timer = self.window.after(160, self.refresh)
