"""Mesures de sortie en mémoire. Aucun échantillon ni identifiant conservé."""
from collections import deque
import math
import struct
import threading
import time

RATE = 44100
BG, INK, SOFT, BLUE = "#17191f", "#f5f7fb", "#b8c2d3", "#69b2ff"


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

        line("DHRSS     /     LIVE MONITOR", 11, BLUE, True)
        self.status = line("Waiting for the player", 20, INK, True)
        line("DLNA output   ·   24-bit WAV   /   44.1 kHz   /   Stereo", 13)
        line("Check the source quality in Spotify.", 11, SOFT)
        self.bars = tk.Canvas(self.window, width=480, height=76, bg=BG, highlightthickness=0)
        self.bars.pack(pady=9, fill="x")
        self.count = line("", 15, BLUE, True)
        self.details = line("", 12, SOFT)
        line("Session log", 13, INK, True)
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
        self.status.configure(text="Streaming to the player" if active else "Waiting for the player")
        self.bars.delete("all")
        for i, peak in enumerate(peaks):
            y = 18 + i * 36
            level = 20 * math.log10(peak / 8388608) if peak else -math.inf
            self.bars.create_text(8, y, text="LR"[i], fill=INK)
            for k in range(40):
                x = 25 + k * 9
                color = (BLUE if k < 37 else "#ffd07a") if level > -60 + k * 1.5 else "#353b49"
                self.bars.create_rectangle(x, y-8, x+7, y+8, width=0, fill=color)
            db = f"{level:.1f}" if peak else "−∞"
            self.bars.create_text(478, y, text=db + " dBFS", anchor="e", fill=SOFT)
        self.count.configure(text=f"{count:,} frames sent")
        self.details.configure(text=f"Buffer  {queued} ms     ·     Silence added  {padding:,} frames")
        self.journal.configure(text="\n".join(f"{t}   {s}" for t, s in self.meter.entries))
        self.timer = self.window.after(160, self.refresh)
