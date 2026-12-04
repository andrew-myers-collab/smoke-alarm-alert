"""Command line: analyze, generate, demo."""
import argparse
import json
import os
import sys

from .alert import Detector
from .config import N
from .expected import EXPECTED, LATENCY_GOAL_S
from .synth import WavError, generate, read_wav


def analyze_samples(samples):
    """Run the full chain on a list of samples. Return the result dict."""
    det = Detector()
    for i in range(0, len(samples) - N + 1, N):
        det.push(samples[i:i + N])
    det.finish()
    first = det.alerts[0] if det.alerts else None
    return {
        "alert": first is not None,
        "kind": first["kind"] if first else None,
        "alert_time_s": round(first["time_s"], 3) if first else None,
        "groups": [{"kind": g["kind"], "start_s": round(g["start_s"], 3)} for g in det.groups],
        "segments": [{"on": s["on"], "start_s": round(s["start_s"], 3), "dur_s": round(s["dur_s"], 3)}
                     for s in det.segments],
        "tone_frames": det.tone_frames,
    }


def analyze_file(path):
    r = analyze_samples(read_wav(path))
    out = {"file": path}
    out.update(r)
    return out


def latency_s(r):
    """Return alert time minus the start of the first ON segment, or None."""
    ons = [s["start_s"] for s in r["segments"] if s["on"]]
    return round(r["alert_time_s"] - ons[0], 3) if r["alert"] and ons else None


def format_text(r):
    head = "ALERT %s at %.2f s" % (r["kind"], r["alert_time_s"]) if r["alert"] else "no alert"
    lines = ["%s: %s" % (r["file"], head)]
    lines += ["  group %s start=%.2f s" % (g["kind"], g["start_s"]) for g in r["groups"]]
    lines.append("  segments: %d, tone frames: %d" % (len(r["segments"]), r["tone_frames"]))
    return "\n".join(lines)


def cmd_analyze(args):
    results = []
    for path in args.wav:
        try:
            results.append(analyze_file(path))
        except (OSError, WavError) as e:
            print("error: %s: %s" % (path, e), file=sys.stderr)
            return 2
    if args.format == "json":
        text = json.dumps({"files": results}, indent=2)
    else:
        text = "\n".join(format_text(r) for r in results)
    if args.o:
        with open(args.o, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    return 1 if any(r["alert"] for r in results) else 0


def check(name, r):
    """Return (got, expected, ok) as text for one demo file."""
    got = "ALERT %s at %.1f s" % (r["kind"], r["alert_time_s"]) if r["alert"] else "no alert"
    exp = EXPECTED[name]
    return got, ("ALERT " + exp) if exp else "no alert", r["kind"] == exp


def run_demo(out_dir="demo-out", seed=7):
    generate(out_dir, seed)
    bad = 0
    for name in EXPECTED:
        r = analyze_file(os.path.join(out_dir, name))
        got, exp, ok = check(name, r)
        bad += not ok
        print("%-22s %-20s expected %-10s %s" % (name, got, exp, "OK" if ok else "MISMATCH"))
        if name == "t3_3100_clean.wav":
            lat = latency_s(r)
    lat_ok = lat is not None and lat <= LATENCY_GOAL_S
    print("latency on t3_3100_clean.wav: %s s (goal <= %.0f s)" % (lat, LATENCY_GOAL_S))
    print("%d file(s): %d OK, %d mismatch" % (len(EXPECTED), len(EXPECTED) - bad, bad))
    return 0 if bad == 0 and lat_ok else 1


def main(argv=None):
    p = argparse.ArgumentParser(prog="smokealert", description="Find the T3 smoke alarm pattern in WAV files.")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze", help="run the detector on WAV files")
    a.add_argument("wav", nargs="+")
    a.add_argument("--format", choices=("text", "json"), default="text")
    a.add_argument("-o", metavar="OUT", help="write the report to OUT")
    g = sub.add_parser("generate", help="write the synthetic WAV set")
    g.add_argument("dir")
    g.add_argument("--seed", type=int, default=7)
    sub.add_parser("demo", help="generate, analyze and score the synthetic set")
    args = p.parse_args(argv)
    if args.cmd == "analyze":
        return cmd_analyze(args)
    if args.cmd == "generate":
        for path in generate(args.dir, args.seed):
            print(path)
        return 0
    return run_demo()
