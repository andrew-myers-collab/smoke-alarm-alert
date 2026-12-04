"""Alert state machine (ALR001 to ALR004) and the full detector chain."""
from . import config as C
from .features import ToneGate
from .pattern import PatternMatcher
from .segments import Segmenter

GAPS = {"T3": C.T3_GAP, "T4": C.T4_GAP}
START_CODES = {"T3": "ALR001", "T4": "ALR002"}


class AlertMachine:
    def __init__(self):
        self.last = {"T3": None, "T4": None}
        self.active = False
        self.kind = None
        self.since = 0.0
        self.last_group = 0.0
        self.mute_until = None

    def group(self, kind, start_s, t):
        """Record a group found at time t. Return ALR001/ALR002 or None."""
        prev = self.last[kind]
        self.last[kind] = start_s
        if self.active:
            self.last_group = t
            return None
        lo, hi = GAPS[kind]
        if prev is not None and lo <= start_s - prev <= hi:
            self.active = True
            self.kind = kind
            self.since = t
            self.last_group = t
            return START_CODES[kind]
        return None

    def chain_break(self, kind):
        self.last[kind] = None

    def tick(self, t):
        """ALR003: stop after 15 s with no group, if the alert lasted 60 s."""
        if self.active and t - self.last_group >= C.END_QUIET_S and t - self.since >= C.END_MIN_S:
            self.active = False
            return "ALR003"
        return None

    def press(self, t):
        """ALR004: stop the outputs for 300 s. Detection continues."""
        self.mute_until = t + C.MUTE_S
        return "ALR004"

    def outputs(self, t):
        """Return (light_on, shaker_on) at time t."""
        if not self.active or (self.mute_until is not None and t < self.mute_until):
            return False, False
        hz = C.LIGHT_HZ_T3 if self.kind == "T3" else C.LIGHT_HZ_T4
        x = t - self.since
        return (x % (1.0 / hz)) < C.LIGHT_ON_S, (x % (2 * C.SHAKE_HALF_S)) < C.SHAKE_HALF_S


class Detector:
    """Frames -> tone frames -> segments -> groups -> alert.

    Set keep=False on a board so the segment and group lists do not grow.
    """

    def __init__(self, spectrum=None, keep=True):
        self.gate = ToneGate(spectrum)
        self.seg = Segmenter()
        self.pat = PatternMatcher()
        self.alarm = AlertMachine()
        self.keep = keep
        self.frames = 0
        self.tone_frames = 0
        self.segments = []
        self.groups = []
        self.alerts = []

    def time_s(self):
        return self.frames * C.HOP_S

    def push(self, frame):
        """Process one frame of N samples. Return the list of rule codes that fired."""
        tone = self.gate.push(frame)
        self.frames += 1
        t = self.time_s()
        if tone:
            self.tone_frames += 1
        closed = self.seg.push(tone)
        if closed and self.keep:
            self.segments.append(closed)
        codes = []
        for ev in self.pat.update(closed, self.seg.current()):
            if ev[0] == "break":
                self.alarm.chain_break(ev[1])
                continue
            if self.keep:
                self.groups.append({"kind": ev[1], "start_s": ev[2]})
            code = self.alarm.group(ev[1], ev[2], t)
            if code:
                codes.append(code)
                if self.keep:
                    self.alerts.append({"code": code, "kind": ev[1], "time_s": t})
        end = self.alarm.tick(t)
        if end:
            codes.append(end)
        return codes

    def finish(self):
        last = self.seg.finish()
        if last and self.keep:
            self.segments.append(last)
