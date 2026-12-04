"""Temporal-three (PAT001) and temporal-four (PAT002) group matchers."""
from . import config as C


def _match(segs, pulses, on_lim, off_lim, long_off):
    """Check the last 2*pulses segments: ON, OFF, ..., ON, long OFF."""
    need = 2 * pulses
    if len(segs) < need:
        return False
    s = segs[-need:]
    for k in range(need):
        if s[k]["on"] != (k % 2 == 0):
            return False
        d = s[k]["dur_s"]
        if k == need - 1:
            return d >= long_off
        lim = on_lim if k % 2 == 0 else off_lim
        if d < lim[0] or d > lim[1]:
            return False
    return False


def is_t3(segs):
    return _match(segs, 3, C.T3_ON, C.T3_OFF, C.T3_LONG_OFF)


def is_t4(segs):
    return _match(segs, 4, C.T4_ON, C.T4_OFF, C.T4_LONG_OFF)


KINDS = (("T3", is_t3, 6), ("T4", is_t4, 8))


class PatternMatcher:
    """Find groups while the last OFF is still open (no wait for its end)."""

    def __init__(self):
        self.hist = []
        self.fired = {}

    def update(self, closed, current):
        """Return a list of events: ("group", kind, start_s) or ("break", "T3")."""
        events = []
        if closed is not None:
            self.hist.append(closed)
            if len(self.hist) > 8:
                self.hist.pop(0)
            # An OFF longer than 2.2 s ends the T3 cycle chain.
            if not closed["on"] and closed["dur_s"] > C.T3_CHAIN_OFF:
                events.append(("break", "T3"))
        if current is not None and not current["on"]:
            segs = self.hist + [current]
            for kind, test, n in KINDS:
                if self.fired.get(kind) != current["start_s"] and test(segs):
                    self.fired[kind] = current["start_s"]
                    events.append(("group", kind, segs[-n]["start_s"]))
        return events
