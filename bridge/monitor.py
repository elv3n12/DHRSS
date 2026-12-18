"""Mesures de sortie en mémoire. Aucun échantillon ni identifiant conservé."""
from collections import deque
import math
import struct
import threading
import time

RATE = 44100
BG, INK, SOFT, BLUE, OFF = "#0d0e11", "#f5f7fb", "#adb0bb", "#85c6ff", "#2c3037"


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
            now = time.monotonic()
            if self.last_write is not None and now - self.last_write >= 1:
                self.left = self.right = 0
            self.last_write = now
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


# Five-column LED digits. The sign and decimal point have narrower cells.
DIGITS = {
    "0": (14, 17, 17, 17, 17, 17, 14),
    "1": (4, 12, 4, 4, 4, 4, 14),
    "2": (14, 17, 1, 2, 4, 8, 31),
    "3": (30, 1, 1, 14, 1, 1, 30),
    "4": (2, 6, 10, 18, 31, 2, 2),
    "5": (31, 16, 16, 30, 1, 1, 30),
    "6": (14, 16, 16, 30, 17, 17, 14),
    "7": (31, 1, 2, 4, 8, 8, 8),
    "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 1, 14),
    "-": (0, 0, 0, 15, 0, 0, 0),
    ".": (0, 0, 0, 0, 0, 0, 1),
    "∞": (0, 0, 54, 73, 54, 0, 0),
}


def peak_label(active, peak):
    """Report the actual sampled PCM24 peak. Distinguish silence from no data."""
    if not active:
        return "-", 0
    if not peak:
        return "-∞", 0
    db = 20 * math.log10(peak / 8388608)
    return f"{round(db, 1) or 0:.1f}", max(0, min(36, round((60 + db) * 36 / 60)))


class Monitor:
    def __init__(self, parent, meter, family):
        import tkinter as tk
        self.window = tk.Toplevel(parent)
        self.window.title("DHRSS   ·   Live Monitor")
        self.window.configure(bg=BG)
        self.window.resizable(False, False)
        self.window.protocol("WM_DELETE_WINDOW", self.hide)
        self.meter = meter
        self.timer = None
        self.last = [None, None]
        self.entries = None
        self.family = family
        self.mono = "Consolas" if self.window.tk.call("tk", "windowingsystem") == "win32" else "Menlo"
        self.scale = max(1, self.window.winfo_fpixels("1i") / 96)
        self.canvas = tk.Canvas(self.window, width=round(568 * self.scale), height=round(544 * self.scale),
                                bg=BG, highlightthickness=0, borderwidth=0)
        self.canvas.pack()
        self.indicator = self.dot(26, 34, 4, SOFT)
        self.status = self.text(40, 34, "", 19, bold=True)
        self.text(546, 34, "DLNA OUTPUT", 11, SOFT, bold=True, anchor="e")
        self.text(22, 61, "24-bit WAV    /    44.1 kHz    /    Stereo", 13)
        self.text(546, 61, "Check source quality in Spotify", 12, SOFT, anchor="e")
        for i, name in enumerate(("Left channel", "Right channel")):
            x = 20 + i * 271
            self.card(x, 86, 257, 192)
            self.text(x + 19, 110, name, 14, bold=True)
            self.text(x + 238, 110, "Peak dBFS", 12, SOFT, anchor="e")
            for column in range(36):
                for row in range(4):
                    self.dot(x + 24 + column * 6, 207 + row * 6, 2, OFF,
                             tags=f"bar{i}_{column}")
            for j, mark in enumerate(("−60", "−30", "0")):
                self.text(x + 20 + j * 108.5, 251, mark, 11, SOFT,
                          anchor=("w", "center", "e")[j], mono=True)
        self.values = []
        for x, name in ((22, "Frames sent"), (240, "Buffer"), (376, "Silent frames added")):
            self.text(x, 306, name, 12, SOFT)
            self.values.append(self.text(x, 330, "", 17, mono=True))
        self.canvas.create_line(*self.xy(22, 357, 546, 357), fill="#2c2d31")
        self.text(22, 382, "Session log", 14, bold=True)
        self.journal = [(self.text(22, y, "", 11, SOFT, mono=True), self.text(104, y, "", 12))
                        for y in range(409, 539, 22)]
        self.show()

    def xy(self, *args):
        return [v * self.scale for v in args]

    def card(self, x, y, w, h):
        # A rounded background with no image assets or additional dependencies.
        r = 19
        coords = (x, y + r, x, y, x + r, y, x + w - r, y, x + w, y, x + w, y + r,
                  x + w, y + h - r, x + w, y + h, x + w - r, y + h,
                  x + r, y + h, x, y + h, x, y + h - r)
        self.canvas.create_polygon(*self.xy(*coords), smooth=True, fill="#191a1e", outline="#24252a")

    def dot(self, x, y, r, color, **opts):
        return self.canvas.create_oval(*self.xy(x - r, y - r, x + r, y + r),
                                       fill=color, width=0, outline="", **opts)

    def text(self, x, y, text, size, color=INK, bold=False, anchor="w", mono=False):
        font = (self.mono if mono else self.family, -round(size * self.scale), "bold" if bold else "normal")
        return self.canvas.create_text(*self.xy(x, y), anchor=anchor, font=font, text=text, fill=color)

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

    def channel(self, index, active, peak):
        label, columns = peak_label(active, peak)
        previous = self.last[index]
        if previous == (label, columns):
            return
        self.last[index] = (label, columns)
        if previous is None or previous[0] != label:
            tag = f"number{index}"
            self.canvas.delete(tag)
            x = 44 + index * 271
            for glyph in label:
                rows = DIGITS[glyph]
                width = 5 if glyph.isdigit() else max(rows).bit_length()
                for row, bits in enumerate(rows):
                    for col in range(width):
                        if bits & (1 << (width - 1 - col)):
                            self.dot(x + col * 7, 139 + row * 7, 3,
                                     INK if active else SOFT, tags=tag)
                x += (width + 1) * 7
        old = previous[1] if previous else 0
        for col in range(min(old, columns), max(old, columns)):
            self.canvas.itemconfigure(f"bar{index}_{col}", fill=BLUE if col < columns else OFF)

    def refresh(self):
        active, count, queued, padding, peaks = self.meter.sample()
        self.canvas.itemconfigure(self.indicator, fill=BLUE if active else SOFT)
        self.canvas.itemconfigure(self.status, text="Streaming to the player" if active else "Waiting for the player")
        for i, peak in enumerate(peaks):
            self.channel(i, active, peak)
        for item, value in zip(self.values, (f"{count:,}", f"{queued:,} ms", f"{padding:,}")):
            self.canvas.itemconfigure(item, text=value)
        entries = tuple(self.meter.entries)
        if self.entries != entries:
            self.entries = entries
            for i, (clock, message) in enumerate(self.journal):
                stamp, text = entries[i] if i < len(entries) else ("", "")
                self.canvas.itemconfigure(clock, text=stamp)
                self.canvas.itemconfigure(message, text=text, fill=INK if i == len(entries) - 1 else SOFT)
                while text and self.canvas.bbox(message)[2] > 548 * self.scale:
                    text = text[:-1]
                    self.canvas.itemconfigure(message, text=text + "…")
        self.timer = self.window.after(160, self.refresh)
