"""Debounce tone frames into ON and OFF segments (SEG001)."""
from . import config as C


def make_segment(on, start, frames):
    return {"on": on, "start_s": start * C.HOP_S, "dur_s": frames * C.HOP_S}


class Segmenter:
    """The state flips only after DEBOUNCE frames in a row disagree with it.

    The new segment starts at the first frame that disagreed.
    """

    def __init__(self):
        self.on = False
        self.start = 0
        self.n = 0
        self.odd = 0

    def push(self, tone):
        """Add one frame. Return the segment that closed, or None."""
        i = self.n
        self.n += 1
        if bool(tone) == self.on:
            self.odd = 0
            return None
        self.odd += 1
        if self.odd < C.DEBOUNCE:
            return None
        flip = i - C.DEBOUNCE + 1
        seg = None
        if flip > self.start:
            seg = make_segment(self.on, self.start, flip - self.start)
        self.on = not self.on
        self.start = flip
        self.odd = 0
        return seg

    def current(self):
        """Return the open segment, or None before the first frame."""
        if self.n <= self.start:
            return None
        return make_segment(self.on, self.start, self.n - self.start)

    def finish(self):
        """Close the open segment at the end of the input."""
        seg = self.current()
        self.start = self.n
        return seg


def segment(tones):
    """Return the list of segments for a list of tone flags."""
    s = Segmenter()
    out = []
    for t in tones:
        seg = s.push(t)
        if seg:
            out.append(seg)
    last = s.finish()
    if last:
        out.append(last)
    return out
