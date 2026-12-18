"""Courte référence stéréo pour le contrôle local du moteur audio."""
import hashlib
import math
import struct

RATE = 44100
FRAMES = RATE // 4


def digest(data):
    return hashlib.sha256(data).hexdigest()


def reference():
    """Deux notes distinctes quantifiées sur la grille PCM 24 bits, transportées en F32."""
    data = bytearray()
    for frame in range(FRAMES):
        for frequency in (997, 1673):
            sample = round(800000 * math.sin(math.tau * frequency * frame / RATE))
            data.extend(struct.pack("<f", sample / 2**23))
    return bytes(data)
