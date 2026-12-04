"""Frame features, noise floor and tone frames (TON001)."""
import math

from . import config as C
from .fft import fft, hann

WINDOW = hann(C.N)


def level_db(x):
    """Return the frame level in dBFS. A full-scale sine reads 0 dBFS."""
    s = 0.0
    for v in x:
        s += v * v
    return 10 * math.log10(s / len(x) + 1e-12) + 3.01


def power_spectrum(x):
    """Return P[k] = |X[k]|^2 for k = 0..N/2-1 of the Hann-windowed frame."""
    re = [x[k] * WINDOW[k] for k in range(C.N)]
    im = [0.0] * C.N
    fft(re, im)
    return [re[k] * re[k] + im[k] * im[k] for k in range(C.N // 2)]


def band_stats(p, lo, hi):
    """Return (ratio, concentration) for the bins lo..hi."""
    total = sum(p[1:C.N // 2])
    band = sum(p[lo:hi + 1])
    if band <= 0:
        return 0.0, 0.0
    peak = max(p[k - 1] + p[k] + p[k + 1] for k in range(lo, hi + 1))
    return band / total, peak / band


def features(x, spectrum=None):
    """Return a dict of r_h, c_h, r_l, c_l and level_db for one frame."""
    p = (spectrum or power_spectrum)(x)
    r_h, c_h = band_stats(p, C.H_LO, C.H_HI)
    r_l, c_l = band_stats(p, C.L_LO, C.L_HI)
    return {"r_h": r_h, "c_h": c_h, "r_l": r_l, "c_l": c_l, "level_db": level_db(x)}


def spectral_tone(f):
    """Return True when one band holds a narrow tone."""
    high = f["r_h"] >= C.RATIO_MIN and f["c_h"] >= C.CONC_MIN
    low = f["r_l"] >= C.RATIO_MIN and f["c_l"] >= C.CONC_MIN
    return high or low


def is_tone(f, floor_db):
    """TON001: spectral tone, 10 dB above the floor and not below -55 dBFS."""
    lvl = f["level_db"]
    return spectral_tone(f) and lvl >= floor_db + C.MARGIN_DB and lvl >= C.MIN_DB


def update_floor(floor_db, lvl):
    """Follow a falling level at once; rise by 1 % of the difference per frame."""
    if lvl < floor_db:
        return lvl
    return floor_db + C.FLOOR_RISE * (lvl - floor_db)


class ToneGate:
    """Keep the noise floor and mark each frame as tone or not tone."""

    def __init__(self, spectrum=None):
        self.spectrum = spectrum
        self.floor = None

    def push(self, x):
        lvl = level_db(x)
        if self.floor is None:
            self.floor = lvl
        tone = False
        # Skip the FFT when the level gate already fails.
        if lvl >= C.MIN_DB and lvl >= self.floor + C.MARGIN_DB:
            tone = is_tone(features(x, self.spectrum), self.floor)
        if not tone:
            self.floor = update_floor(self.floor, lvl)
        return tone
