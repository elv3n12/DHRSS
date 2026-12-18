"""Tampon PCM stéréo partagé par les trois plateformes."""
import struct
import threading

from reference import reference
from wav_stream import BPS, FRAME, require

BUFFER_BYTES = BPS * 8


def expected():
    return b"".join(round(v * 2**23).to_bytes(3, "little", signed=True)
                    for v, in struct.iter_unpack("<f", reference()))


def low_level(pcm):
    """Essai de liaison. Atténuation numérique et plafond absolu de deux unités PCM24."""
    out = bytearray()
    for i in range(0, len(pcm), 3):
        x = int.from_bytes(pcm[i:i+3], "little", signed=True)
        sample = max(-2, min(2, round(x / 16384)))
        out.extend(sample.to_bytes(3, "little", signed=True))
    return bytes(out)


class Stream:
    """Le tampon de lecture en RAM absorbe le délai de démarrage du lecteur."""
    def __init__(self, mode="silence"):
        require(mode in ("silence", "ecoute", "niveau-test"), "Unknown mode.")
        self.mode = mode
        self.lock = threading.Lock()
        self.pending = bytearray()
        self.real = self.padded = self.nonzero = self.output_nonzero = 0
        self.primed = False
        self.overflow = False

    def feed(self, block):
        with self.lock:
            if len(self.pending) + len(block) > BUFFER_BYTES:
                # Interrompre la session plutôt que sauter des échantillons.
                self.overflow = True
                return
            self.pending.extend(block)

    def __call__(self, size):
        require(size % FRAME == 0, "Incomplete audio frame.")
        with self.lock:
            require(not self.overflow, "The audio buffer is full.")
            if not self.primed and len(self.pending) < BPS // 4:
                self.padded += size // FRAME
                return bytes(size)
            self.primed = True
            n = min(size, len(self.pending) // FRAME * FRAME)
            pcm = bytes(self.pending[:n])
            del self.pending[:n]
            if any(pcm):
                self.nonzero += 1
            self.real += n // FRAME
            self.padded += (size - n) // FRAME
            if n < size:
                self.primed = False
            if self.mode == "silence":
                return bytes(size)
            if self.mode == "niveau-test":
                pcm = low_level(pcm)
            if any(pcm):
                self.output_nonzero += 1
            return pcm + bytes(size - n)
