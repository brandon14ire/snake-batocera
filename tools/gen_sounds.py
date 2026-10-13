"""Synthesise the game's sound effects and music loop with the standard library.

    python tools/gen_sounds.py [--out DIR]

Writes 16-bit mono WAVs to snake/assets/sounds/. The output is committed, so
this only needs running again after changing a sound. It is deterministic:
the same code always produces the same files.

The sounds are deliberately plain to suit the Modernist look: sine and
triangle tones with short envelopes, no effects.
"""

import argparse
import math
import os
import random
import struct
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "snake", "assets", "sounds")
RATE = 22050

A4 = 440.0
NOTE_NAMES = {"C": -9, "D": -7, "E": -5, "F": -4, "G": -2, "A": 0, "B": 2}


def freq(note):
    """'A4', 'C#5', 'Bb3' -> Hz."""
    name, rest = note[0], note[1:]
    shift = 0
    if rest[0] == "#":
        shift, rest = 1, rest[1:]
    elif rest[0] == "b":
        shift, rest = -1, rest[1:]
    semis = NOTE_NAMES[name] + shift + 12 * (int(rest) - 4)
    return A4 * 2 ** (semis / 12.0)


# -- waveforms ---------------------------------------------------------------
def sine(phase):
    return math.sin(2 * math.pi * phase)


def triangle(phase):
    p = phase % 1.0
    return 4 * p - 1 if p < 0.5 else 3 - 4 * p


def soft_square(phase):
    """A square wave with its harshest harmonics removed (first three odd ones)."""
    w = 2 * math.pi * phase
    return (math.sin(w) + math.sin(3 * w) / 3 + math.sin(5 * w) / 5) * 0.8


# -- building blocks -----------------------------------------------------------
def tone(buf, start, dur, f0, f1=None, wave_fn=sine, vol=0.5, attack=0.004, decay=None,
         wrap=False):
    """Add a tone to buf (a list of floats). Frequency glides from f0 to f1.

    The envelope is a short linear attack, then either an exponential decay
    (`decay` = time constant in seconds) or a hold with a short release.
    With wrap=True the tail wraps to the start of buf (seamless loops).
    """
    f1 = f0 if f1 is None else f1
    n = int(dur * RATE)
    s0 = int(start * RATE)
    release = min(0.03, dur / 3)
    phase = 0.0
    size = len(buf)
    for i in range(n):
        t = i / RATE
        f = f0 + (f1 - f0) * (i / n)
        phase += f / RATE
        if t < attack:
            env = t / attack
        elif decay:
            env = math.exp(-(t - attack) / decay)
        else:
            env = 1.0
        if dur - t < release:
            env *= (dur - t) / release
        j = s0 + i
        if wrap:
            j %= size
        elif j >= size:
            break
        buf[j] += vol * env * wave_fn(phase)


def noise_tick(buf, start, dur, vol, rng, wrap=False):
    """A short filtered-noise tick (the music's hi-hat)."""
    n = int(dur * RATE)
    s0 = int(start * RATE)
    prev = 0.0
    for i in range(n):
        white = rng.uniform(-1, 1)
        hp = white - prev  # crude high-pass
        prev = white
        env = math.exp(-i / (RATE * dur / 5))
        j = (s0 + i) % len(buf) if wrap else s0 + i
        if j < len(buf):
            buf[j] += vol * env * hp * 0.5


def silence(seconds):
    return [0.0] * int(seconds * RATE)


def write(path, buf, peak=0.9):
    top = max(1e-9, max(abs(v) for v in buf))
    gain = min(1.0, peak / top)
    frames = b"".join(struct.pack("<h", int(max(-1.0, min(1.0, v * gain)) * 32767))
                      for v in buf)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(frames)
    print("%s  %.2f s" % (path, len(buf) / RATE))


# -- the sounds ----------------------------------------------------------------
def eat():
    buf = silence(0.16)
    tone(buf, 0.0, 0.06, freq("E6"), wave_fn=soft_square, vol=0.35, decay=0.04)
    tone(buf, 0.05, 0.10, freq("B6"), wave_fn=soft_square, vol=0.35, decay=0.05)
    return buf, 0.8


def turn():
    buf = silence(0.04)
    tone(buf, 0.0, 0.035, freq("A5"), freq("E5"), vol=0.5, attack=0.001, decay=0.008)
    return buf, 0.5


def select():
    buf = silence(0.14)
    tone(buf, 0.0, 0.05, freq("G5"), vol=0.4, decay=0.03)
    tone(buf, 0.045, 0.09, freq("D6"), vol=0.4, decay=0.04)
    return buf, 0.7


def gameover():
    buf = silence(1.1)
    notes = [("E4", 0.0), ("C4", 0.16), ("A3", 0.32)]
    for note, start in notes:
        tone(buf, start, 0.16 if note != "A3" else 0.7, freq(note), wave_fn=triangle,
             vol=0.5, decay=0.12 if note != "A3" else 0.3)
    tone(buf, 0.32, 0.7, freq("A2"), wave_fn=sine, vol=0.35, decay=0.3)
    return buf, 0.85


def newbest():
    buf = silence(1.0)
    for i, note in enumerate(("C5", "E5", "G5", "C6")):
        last = i == 3
        tone(buf, i * 0.09, 0.6 if last else 0.12, freq(note), wave_fn=soft_square,
             vol=0.35, decay=0.25 if last else 0.06)
    tone(buf, 0.27, 0.6, freq("G6"), vol=0.15, decay=0.2)
    return buf, 0.85


def music():
    """A calm 16-second loop: 120 bpm, 8 bars of Am - F - C - G (two bars each).

    Every note's tail wraps to the start of the buffer, so the loop is
    seamless when played with loops=-1.
    """
    bpm = 120
    beat = 60.0 / bpm
    bars = 8
    buf = silence(bars * 4 * beat)
    rng = random.Random(7)
    chords = [("A2", ["A3", "C4", "E4", "A4"]), ("F2", ["F3", "A3", "C4", "F4"]),
              ("C3", ["G3", "C4", "E4", "G4"]), ("G2", ["G3", "B3", "D4", "G4"])]
    arp = [0, 1, 2, 3, 2, 1, 2, 3]  # eighth-note pattern over one bar
    for bar in range(bars):
        root, notes = chords[bar // 2]
        t0 = bar * 4 * beat
        # Bass: root on beats 1 and 3, held.
        for b in (0, 2):
            tone(buf, t0 + b * beat, beat * 1.9, freq(root), wave_fn=triangle, vol=0.32,
                 attack=0.01, decay=0.6, wrap=True)
        # Plucked arpeggio in eighth notes.
        for k, idx in enumerate(arp):
            accent = 1.0 if k % 2 == 0 else 0.75
            tone(buf, t0 + k * beat / 2, beat * 0.9, freq(notes[idx]) * 2, vol=0.12 * accent,
                 attack=0.003, decay=0.12, wrap=True)
        # Soft pad: the chord held through the bar.
        for n in notes[1:]:
            tone(buf, t0, 4 * beat, freq(n), wave_fn=sine, vol=0.035, attack=0.4, wrap=True)
        # Off-beat hi-hat ticks.
        for k in range(4):
            noise_tick(buf, t0 + (k + 0.5) * beat, 0.05, 0.10, rng, wrap=True)
    return buf, 0.6


def golden():
    """A quick bright run up for the golden apple: like eat, but more."""
    buf = silence(0.42)
    for i, note in enumerate(("E6", "G#6", "B6", "E7")):
        tone(buf, i * 0.045, 0.16 if i == 3 else 0.07, freq(note), wave_fn=soft_square,
             vol=0.3, decay=0.12 if i == 3 else 0.04)
    tone(buf, 0.135, 0.28, freq("B7"), vol=0.12, decay=0.1)  # a little sparkle on top
    return buf, 0.8


def boost():
    """Speed boost: a quick rising sweep."""
    buf = silence(0.36)
    tone(buf, 0.0, 0.30, freq("A4"), freq("A6"), wave_fn=soft_square, vol=0.35, decay=0.2)
    tone(buf, 0.18, 0.16, freq("E6"), vol=0.15, decay=0.06)
    return buf, 0.8


def slow():
    """Slow down: a soft falling sweep."""
    buf = silence(0.5)
    tone(buf, 0.0, 0.45, freq("E5"), freq("E3"), wave_fn=triangle, vol=0.5, decay=0.3)
    return buf, 0.8


def ghost():
    """Ghost mode: a wobbly, hollow "woo" that rises and falls."""
    buf = silence(0.6)
    n = int(0.55 * RATE)
    phase = 0.0
    for i in range(n):
        t = i / RATE
        f = freq("A4") * (1 + 0.25 * math.sin(math.pi * t / 0.55)) * (1 + 0.03 * math.sin(2 * math.pi * 9 * t))
        phase += f / RATE
        env = min(1.0, t / 0.05) * min(1.0, (0.55 - t) / 0.15)
        buf[i] += 0.4 * env * (0.7 * sine(phase) + 0.3 * sine(phase * 2))
    return buf, 0.8


SOUNDS = {"eat": eat, "turn": turn, "select": select, "gameover": gameover,
          "newbest": newbest, "golden": golden, "boost": boost, "slow": slow, "ghost": ghost,
          "music": music}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=OUT)
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    for name, make in SOUNDS.items():
        buf, peak = make()
        write(os.path.join(args.out, name + ".wav"), buf, peak)


if __name__ == "__main__":
    main()
