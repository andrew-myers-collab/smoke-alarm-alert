import cmath
import math
import random
import unittest

from smokealert import config as C
from smokealert.alert import AlertMachine
from smokealert.features import ToneGate, features, is_tone, level_db, update_floor
from smokealert.fft import fft, hann
from smokealert.pattern import PatternMatcher, is_t3, is_t4
from smokealert.segments import Segmenter, segment


def sine(freq, amp=1.0):
    return [amp * math.sin(2 * math.pi * freq * n / C.FS) for n in range(C.N)]


def square(freq, amp=1.0):
    return [amp if s >= 0 else -amp for s in sine(freq)]


def noise(rng, sd):
    return [rng.gauss(0.0, sd) for _ in range(C.N)]


def segs(durs, first_on=True):
    """Build segments that alternate ON and OFF from a list of durations."""
    out, t, on = [], 0.0, first_on
    for d in durs:
        out.append({"on": on, "start_s": t, "dur_s": d})
        t += d
        on = not on
    return out


T3 = [0.5, 0.5, 0.5, 0.5, 0.5, 1.5]


class FftFeatures(unittest.TestCase):
    def test_impulse(self):
        re, im = [1.0] + [0.0] * 15, [0.0] * 16
        fft(re, im)
        for k in range(16):
            self.assertAlmostEqual(re[k], 1.0)
            self.assertAlmostEqual(im[k], 0.0)

    def test_fft_matches_direct_dft(self):
        rng = random.Random(1)
        x = [rng.uniform(-1, 1) for _ in range(16)]
        re, im = list(x), [0.0] * 16
        fft(re, im)
        for k in range(16):
            ref = sum(x[n] * cmath.exp(-2j * math.pi * k * n / 16) for n in range(16))
            self.assertAlmostEqual(re[k], ref.real, places=9)
            self.assertAlmostEqual(im[k], ref.imag, places=9)

    def test_3100_sine_high_ratio(self):
        self.assertGreater(features(sine(3100))["r_h"], 0.9)

    def test_520_square_low_ratio(self):
        self.assertGreater(features(square(520))["r_l"], 0.6)

    def test_white_noise_low_high_ratio(self):
        self.assertLess(features(noise(random.Random(2), 0.1))["r_h"], 0.3)

    def test_full_scale_sine_is_0_dbfs(self):
        self.assertAlmostEqual(level_db(sine(1000)), 0.0, delta=0.1)

    def test_hann_values(self):
        w = hann(C.N)
        self.assertAlmostEqual(w[0], 0.0)
        self.assertAlmostEqual(w[C.N // 2], 1.0)
        self.assertAlmostEqual(w[C.N // 4], 0.5)
        self.assertAlmostEqual(w[1], w[C.N - 1])

    def test_sine_concentration(self):
        self.assertGreater(features(sine(3100))["c_h"], 0.9)
        self.assertGreater(features(sine(520))["c_l"], 0.9)


class FloorTone(unittest.TestCase):
    def test_floor_follows_falling_level_at_once(self):
        self.assertEqual(update_floor(-30.0, -50.0), -50.0)

    def test_floor_rises_slowly(self):
        self.assertAlmostEqual(update_floor(-50.0, -30.0), -49.8)

    def test_floor_ignores_tone_frames(self):
        g = ToneGate()
        rng = random.Random(3)
        for _ in range(20):
            self.assertFalse(g.push(noise(rng, 0.0005)))
        floor = g.floor
        for _ in range(20):
            self.assertTrue(g.push(sine(3100, 0.25)))
        self.assertEqual(g.floor, floor)

    def test_ton001_10_db_edge(self):
        f = {"r_h": 0.9, "c_h": 0.9, "r_l": 0.0, "c_l": 0.0, "level_db": -30.0}
        self.assertTrue(is_tone(f, -40.0))
        self.assertFalse(is_tone(f, -39.99))

    def test_minus_55_dbfs_gate(self):
        f = {"r_h": 0.9, "c_h": 0.9, "r_l": 0.0, "c_l": 0.0, "level_db": -55.0}
        self.assertTrue(is_tone(f, -100.0))
        f["level_db"] = -55.01
        self.assertFalse(is_tone(f, -100.0))

    def test_noise_only_frames_never_tone(self):
        g = ToneGate()
        rng = random.Random(4)
        for sd in [0.0001] * 30 + [0.01] * 30 + [0.3] * 30:
            self.assertFalse(g.push(noise(rng, sd)))


class Segments(unittest.TestCase):
    def test_debounce_ignores_one_odd_frame(self):
        out = segment([True] * 10 + [False] + [True] * 10)
        self.assertEqual(len(out), 1)  # one ON; the empty leading OFF is dropped
        self.assertTrue(out[0]["on"])
        out = segment([False] * 5 + [True] + [False] * 5)
        self.assertEqual(len(out), 1)
        self.assertFalse(out[0]["on"])

    def test_durations_within_one_frame(self):
        out = segment([False] * 10 + [True] * 31 + [False] * 31 + [True] * 31 + [False] * 5)
        for s, d in zip(out[1:4], (0.496, 0.496, 0.496)):
            self.assertAlmostEqual(s["dur_s"], d, delta=C.HOP_S)

    def test_start_times(self):
        out = segment([False] * 10 + [True] * 20 + [False] * 20)
        self.assertAlmostEqual(out[1]["start_s"], 10 * C.HOP_S)
        self.assertAlmostEqual(out[2]["start_s"], 30 * C.HOP_S)

    def test_empty_input(self):
        self.assertEqual(segment([]), [])

    def test_all_on(self):
        out = segment([True] * 50)
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0]["on"])
        self.assertAlmostEqual(out[0]["start_s"], 0.0)
        self.assertAlmostEqual(out[0]["dur_s"], 50 * C.HOP_S)


class Patterns(unittest.TestCase):
    def limit(self, index, inside, outside, test=is_t3, base=T3):
        d = list(base)
        d[index] = inside
        self.assertTrue(test(segs(d)), inside)
        d[index] = outside
        self.assertFalse(test(segs(d)), outside)

    def test_exact_t3_group(self):
        self.assertTrue(is_t3(segs(T3)))
        self.assertFalse(is_t3(segs(T3[:5])))

    def test_t3_on_min(self):
        self.limit(0, 0.35, 0.349)

    def test_t3_on_max(self):
        self.limit(2, 0.75, 0.751)

    def test_t3_off_min(self):
        self.limit(1, 0.35, 0.349)

    def test_t3_off_max(self):
        self.limit(3, 0.75, 0.751)

    def test_t3_long_off_min(self):
        self.limit(5, 1.2, 1.199)

    def test_t3_long_off_chain_limit(self):
        for dur, breaks in ((2.2, False), (2.201, True)):
            ev = PatternMatcher().update({"on": False, "start_s": 0.0, "dur_s": dur}, None)
            self.assertEqual(("break", "T3") in ev, breaks)
        self.assertTrue(is_t3(segs(T3[:5] + [3.0])))  # a long OFF still counts

    def test_t3_found_at_1_2_s_of_off(self):
        s, pm = Segmenter(), PatternMatcher()
        flags = ([True] * 31 + [False] * 31) * 2 + [True] * 31 + [False] * 200
        found = None
        for i, f in enumerate(flags):
            closed = s.push(f)
            ev = [e for e in pm.update(closed, s.current()) if e[0] == "group"]
            if ev:
                found = (i, ev)
                break
        self.assertIsNotNone(found)
        i, ev = found
        self.assertEqual(ev, [("group", "T3", 0.0)])
        self.assertEqual(i + 1 - 155, 75)  # 75 frames = 1.2 s after the last ON ended

    def test_t4_group(self):
        self.assertTrue(is_t4(segs([0.1] * 7 + [5.0])))
        self.assertFalse(is_t3(segs([0.1] * 7 + [5.0])))

    def test_t4_timing_limits(self):
        base = [0.1] * 7 + [5.0]
        self.limit(0, 0.05, 0.049, is_t4, base)
        self.limit(6, 0.2, 0.201, is_t4, base)
        self.limit(1, 0.05, 0.049, is_t4, base)
        self.limit(5, 0.2, 0.201, is_t4, base)
        self.limit(7, 4.0, 3.999, is_t4, base)


class Alerts(unittest.TestCase):
    def test_alr001_two_t3_groups(self):
        m = AlertMachine()
        self.assertIsNone(m.group("T3", 5.0, 8.7))
        self.assertEqual(m.group("T3", 9.0, 12.7), "ALR001")
        self.assertTrue(m.active)

    def test_one_group_never_alerts(self):
        m = AlertMachine()
        self.assertIsNone(m.group("T3", 5.0, 8.7))
        self.assertIsNone(m.tick(30.0))
        self.assertIsNone(m.group("T3", 15.0, 18.7))  # 10 s apart: no pair
        self.assertFalse(m.active)

    def test_alr002_two_t4_groups(self):
        m = AlertMachine()
        self.assertIsNone(m.group("T4", 5.0, 9.7))
        self.assertEqual(m.group("T4", 10.8, 15.5), "ALR002")

    def test_alr003_needs_60_s(self):
        m = AlertMachine()
        m.group("T3", 5.0, 8.7)
        m.group("T3", 9.0, 12.7)
        self.assertIsNone(m.tick(40.0))  # 27 s quiet but only 27 s long
        self.assertEqual(m.tick(72.7), "ALR003")

    def test_alr003_end_after_15_s_quiet(self):
        m = AlertMachine()
        m.group("T3", 5.0, 8.7)
        for k in range(1, 25):
            m.group("T3", 5.0 + 4 * k, 8.7 + 4 * k)
        last = 8.7 + 4 * 24
        self.assertIsNone(m.tick(last + 14.9))
        self.assertEqual(m.tick(last + 15.0), "ALR003")
        self.assertFalse(m.active)

    def test_alr004_button_mutes_300_s(self):
        m = AlertMachine()
        m.group("T3", 5.0, 8.7)
        m.group("T3", 9.0, 12.7)
        self.assertEqual(m.outputs(13.7), (True, True))
        self.assertEqual(m.press(20.0), "ALR004")
        self.assertEqual(m.outputs(20.7), (False, False))
        m.group("T3", 13.0, 319.0)  # detection keeps running
        self.assertEqual(m.outputs(319.7), (False, False))
        self.assertEqual(m.outputs(320.7), (True, True))


if __name__ == "__main__":
    unittest.main()
