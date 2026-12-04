"""WAV input and output, and the synthetic test set (spec section 7)."""
import array
import math
import os
import random
import sys
import wave

from .config import FS

DUR_S = 30.0
START_S = 5.0
LEVEL_DB = -12.0
RAMP_S = 0.005
T3_CYCLE = [(0.5, 0.5), (0.5, 0.5), (0.5, 1.5)]
T4_CYCLE = [(0.1, 0.1), (0.1, 0.1), (0.1, 0.1), (0.1, 5.1)]


class WavError(Exception):
    pass


def read_wav(path):
    """Return the samples of a mono 16-bit PCM 16000 Hz WAV, scaled to [-1, 1)."""
    try:
        with wave.open(path, "rb") as w:
            ok = (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getcomptype())
            if ok != (1, 2, FS, "NONE"):
                raise WavError("not mono 16-bit PCM at 16000 Hz")
            data = w.readframes(w.getnframes())
    except (wave.Error, EOFError) as e:
        raise WavError("not a readable WAV file (%s)" % e)
    a = array.array("h")
    a.frombytes(data)
    if sys.byteorder == "big":
        a.byteswap()
    return [v / 32768.0 for v in a]


def write_wav(path, samples):
    a = array.array("h", (int(round(max(-1.0, min(32767 / 32768, v)) * 32768)) for v in samples))
    if sys.byteorder == "big":
        a.byteswap()
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(FS)
        w.writeframes(a.tobytes())


def rms_for(db):
    """Return the RMS value that reads db dBFS (full-scale sine = 0 dBFS)."""
    return 10 ** ((db - 3.01) / 20)


def add_pulse(buf, start, dur, freq, db=LEVEL_DB, square=False):
    """Add one tone pulse with 5 ms linear ramps at both ends."""
    rms = rms_for(db)
    amp = rms if square else rms * math.sqrt(2)
    i0 = int(round(start * FS))
    n = int(round(dur * FS))
    ramp = int(RAMP_S * FS)
    w = 2 * math.pi * freq / FS
    for i in range(min(n, len(buf) - i0)):
        g = min(1.0, (i + 1) / ramp, (n - i) / ramp)
        s = math.sin(w * i)
        if square:
            s = 1.0 if s >= 0 else -1.0
        buf[i0 + i] += amp * g * s


def add_noise(buf, db, rng):
    sd = rms_for(db)
    for i in range(len(buf)):
        buf[i] += rng.gauss(0.0, sd)


def pulses(cycle, start=START_S, cycles=None, rng=None):
    """Return (start, dur) for each ON of a repeated on/off cycle."""
    out = []
    t = start
    c = 0
    while t < DUR_S and (cycles is None or c < cycles):
        for on, off in cycle:
            if rng:
                on *= rng.uniform(0.85, 1.15)
                off *= rng.uniform(0.85, 1.15)
            out.append((t, on))
            t += on + off
        c += 1
    return out


def biquad(xs, f0, kind):
    """Filter xs with a 2nd-order low-pass ("lp") or high-pass ("hp"), Q = 0.707."""
    w = 2 * math.pi * f0 / FS
    cw = math.cos(w)
    alpha = math.sin(w) / (2 * 0.707)
    b0 = (1 - cw) / 2 if kind == "lp" else (1 + cw) / 2
    b1 = 1 - cw if kind == "lp" else -(1 + cw)
    a0, a1, a2 = 1 + alpha, -2 * cw, 1 - alpha
    out = []
    x1 = x2 = y1 = y2 = 0.0
    for x in xs:
        y = (b0 * x + b1 * x1 + b0 * x2 - a1 * y1 - a2 * y2) / a0
        out.append(y)
        x2, x1, y2, y1 = x1, x, y1, y
    return out


def _tone_file(freq, db=LEVEL_DB, square=False, cycle=T3_CYCLE, cycles=None, jitter=False, drop=None):
    def make(rng, buf):
        for i, (t, d) in enumerate(pulses(cycle, cycles=cycles, rng=rng if jitter else None)):
            if i != drop:
                add_pulse(buf, t, d, freq, db, square)
    return make


def _noisy(rng, buf):
    add_noise(buf, LEVEL_DB - 10, rng)
    _tone_file(3400)(rng, buf)


def _far(rng, buf):
    add_noise(buf, -60, rng)
    _tone_file(3100, db=-40)(rng, buf)


def _continuous(rng, buf):
    add_pulse(buf, START_S, 20.0, 3100)


def _beeps(rng, buf):
    for k in range(3):
        add_pulse(buf, START_S + 0.5 * k, 0.25, 3000)


def _music(rng, buf):
    add_noise(buf, -60, rng)
    t = 0.5
    while t < DUR_S - 0.5:
        d = rng.uniform(0.1, 1.0)
        for _ in range(2):
            add_pulse(buf, t, d, rng.uniform(200, 4000), rng.uniform(-20, -14))
        t += d + rng.uniform(0.0, 0.2)


def _speech(rng, buf):
    add_noise(buf, -60, rng)
    t = 0.5
    while t < DUR_S - 2.0:
        for _ in range(rng.randint(2, 5)):
            n = int(0.2 * FS)
            x = [rng.gauss(0.0, 1.0) for _ in range(n)]
            for f0, kind in ((300, "hp"), (300, "hp"), (3000, "lp"), (3000, "lp")):
                x = biquad(x, f0, kind)
            gain = rms_for(rng.uniform(-24, -12)) / math.sqrt(sum(v * v for v in x) / n)
            i0 = int(t * FS)
            for i in range(n):
                g = min(1.0, (i + 1) / 80, (n - i) / 80)
                buf[i0 + i] += gain * g * x[i]
            t += 0.2 + rng.uniform(0.03, 0.1)
        t += rng.uniform(0.3, 0.8)


FILES = {
    "t3_3100_clean.wav": _tone_file(3100),
    "t3_3400_noisy.wav": _noisy,
    "t3_520_square.wav": _tone_file(520, square=True),
    "t3_jitter.wav": _tone_file(3100, jitter=True),
    "t3_far.wav": _far,
    "t3_dropout.wav": _tone_file(3100, drop=4),
    "t4_co.wav": _tone_file(3100, cycle=T4_CYCLE),
    "continuous_tone.wav": _continuous,
    "appliance_beeps.wav": _beeps,
    "t3_single_group.wav": _tone_file(3100, cycles=1),
    "music_like.wav": _music,
    "speech_like.wav": _speech,
}


def generate(out_dir, seed=7, names=None):
    """Write the synthetic WAV files to out_dir. Return their paths."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for name in names or FILES:
        buf = [0.0] * int(DUR_S * FS)
        FILES[name](random.Random(seed), buf)
        path = os.path.join(out_dir, name)
        write_wav(path, buf)
        paths.append(path)
    return paths
