import ast
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
import wave

from smokealert.cli import analyze_file, check, latency_s, main
from smokealert.expected import EXPECTED, LATENCY_GOAL_S
from smokealert.synth import generate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = ("fft.py", "features.py", "segments.py", "pattern.py", "alert.py", "config.py")
CLAIMS = ("ul listed", "is listed", "is certified", "certified to", "complies with", "compliant",
          "meets ul", "meets nfpa", "meets iso", "approved", "guaranteed", "fail-safe")
WARNING = ("> **WARNING:** This is a supplement for listed smoke alarms. It is not a smoke alarm. It does "
           "not detect smoke. It can miss an alarm or give a false alert. Keep listed, working smoke alarms "
           "on every level and in every sleeping area. Test them monthly. This design is not tested, listed, "
           "or certified to any standard.")
TMP = None
RESULTS = {}


def setUpModule():
    global TMP
    TMP = tempfile.mkdtemp()
    for path in generate(os.path.join(TMP, "set"), 7):
        RESULTS[os.path.basename(path)] = analyze_file(path)


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def run(argv):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return main(argv)


def wav(name, rate=16000, channels=1):
    path = os.path.join(TMP, name)
    with wave.open(path, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * channels * rate)
    return path


def repo_files(ext):
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in (".git", "demo-out", "__pycache__", "tests")]
        for f in files:
            if f.endswith(ext):
                yield os.path.join(d, f)


class SamplesCli(unittest.TestCase):
    def test_expected_table(self):
        self.assertEqual(set(RESULTS), set(EXPECTED))
        for name, r in RESULTS.items():
            got, exp, ok = check(name, r)
            self.assertTrue(ok, "%s: got %s, expected %s" % (name, got, exp))

    def test_latency_on_clean_file(self):
        lat = latency_s(RESULTS["t3_3100_clean.wav"])
        self.assertLessEqual(lat, LATENCY_GOAL_S)
        self.assertAlmostEqual(RESULTS["t3_3100_clean.wav"]["alert_time_s"], 12.7, delta=0.1)

    def test_exit_codes(self):
        self.assertEqual(run(["analyze", wav("silence.wav")]), 0)
        clean = os.path.join(TMP, "set", "t3_3100_clean.wav")
        self.assertEqual(run(["analyze", wav("silence.wav"), clean]), 1)
        self.assertEqual(run(["analyze", os.path.join(TMP, "missing.wav")]), 2)
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(io.StringIO()):
            main(["analyze"])
        self.assertEqual(cm.exception.code, 2)

    def test_wrong_format_gives_2(self):
        self.assertEqual(run(["analyze", wav("rate8k.wav", rate=8000)]), 2)
        self.assertEqual(run(["analyze", wav("stereo.wav", channels=2)]), 2)

    def test_json_has_every_key(self):
        out = os.path.join(TMP, "r.json")
        clean = os.path.join(TMP, "set", "t3_3100_clean.wav")
        self.assertEqual(run(["analyze", clean, "--format", "json", "-o", out]), 1)
        with open(out, encoding="utf-8") as f:
            f0 = json.load(f)["files"][0]
        for key in ("file", "alert", "kind", "alert_time_s", "groups", "segments"):
            self.assertIn(key, f0)
        self.assertEqual(f0["kind"], "T3")
        self.assertEqual(set(f0["groups"][0]), {"kind", "start_s"})
        self.assertEqual(set(f0["segments"][0]), {"on", "start_s", "dur_s"})

    def test_same_seed_same_files(self):
        names = ["t3_3400_noisy.wav", "music_like.wav"]
        a = generate(os.path.join(TMP, "a"), 7, names)
        b = generate(os.path.join(TMP, "b"), 8, names)
        for p, q in zip(a, b):
            with open(p, "rb") as f1, open(os.path.join(TMP, "set", os.path.basename(p)), "rb") as f2:
                self.assertEqual(f1.read(), f2.read())
            with open(p, "rb") as f1, open(q, "rb") as f2:
                self.assertNotEqual(f1.read(), f2.read())


class PortabilityDocs(unittest.TestCase):
    def test_core_imports_only_math(self):
        for name in CORE:
            with open(os.path.join(ROOT, "smokealert", name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    self.assertEqual([a.name for a in node.names], ["math"], name)
                if isinstance(node, ast.ImportFrom):
                    self.assertGreaterEqual(node.level, 1, name)  # only the package itself
                self.assertNotIsInstance(node, ast.JoinedStr, name)
                if isinstance(node, ast.Name):
                    self.assertNotIn(node.id, ("dataclass", "Enum", "typing"), name)

    def test_firmware_compiles(self):
        with open(os.path.join(ROOT, "firmware", "code.py"), encoding="utf-8") as f:
            compile(f.read(), "code.py", "exec")

    def test_readme_starts_with_warning(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            self.assertEqual(f.readline().rstrip("\n"), WARNING)

    def test_no_claim_phrase(self):
        for path in repo_files(".md"):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    if line.startswith("> **WARNING:**"):
                        continue
                    for phrase in CLAIMS:
                        self.assertNotIn(phrase, line.lower(), path)

    def test_no_mains_wiring(self):
        for ext in (".md", ".py", ".yml"):
            for path in repo_files(ext):
                with open(path, encoding="utf-8") as f:
                    text = f.read().lower()
                for word in ("mains", "120 v", "230 v", "ac adapter", "relay"):
                    self.assertNotIn(word, text, path)


if __name__ == "__main__":
    unittest.main()
