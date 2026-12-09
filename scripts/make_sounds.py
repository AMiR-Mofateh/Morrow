"""Generate Morrow's notification sounds (soft bell tones) as small WAV files.

Run:  .venv\\Scripts\\python.exe scripts\\make_sounds.py
"""
import math
import struct
import wave
from pathlib import Path

RATE = 44100
OUT = Path(__file__).resolve().parents[1] / "morrow" / "assets" / "sounds"


def bell(freq: float, start: float, length: float, gain: float):
    partials = [(1.0, 1.0), (2.0, 0.32), (3.01, 0.12), (4.2, 0.05)]
    for i in range(int(length * RATE)):
        t = i / RATE
        env = math.exp(-t * 4.2) * min(1.0, t / 0.006)
        v = sum(a * math.sin(2 * math.pi * freq * k * t) * math.exp(-t * (k - 1) * 2.5) for k, a in partials)
        yield int((start + t) * RATE), v * env * gain


def render(notes, total: float) -> list[float]:
    buf = [0.0] * int(total * RATE)
    for freq, start, length, gain in notes:
        for idx, v in bell(freq, start, length, gain):
            if idx < len(buf):
                buf[idx] += v
    peak = max(abs(x) for x in buf) or 1.0
    fade = int(0.08 * RATE)
    for i in range(fade):
        buf[-1 - i] *= i / fade
    return [x / peak * 0.55 for x in buf]


def write(name: str, samples: list[float]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT / name), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s)) * 32767)) for s in samples))


if __name__ == "__main__":
    # Focus complete: a rising fifth (E5 -> B5), calm and clear.
    write("focus-complete.wav", render([(659.25, 0.0, 1.3, 1.0), (987.77, 0.16, 1.2, 0.85)], 1.45))
    # Break over: a single gentle A5.
    write("break-complete.wav", render([(880.0, 0.0, 1.0, 1.0)], 1.1))
    print("Sounds written to", OUT)
