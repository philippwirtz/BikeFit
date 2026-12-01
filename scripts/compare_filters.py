"""
Compare track smoothing methods on real clips: Butterworth with residual-analysis cutoff vs the
fixed Savitzky-Golay window.

Pose detection runs once per clip; the kinematics then run with each method on the same keypoints.
Reported per clip and method: the cutoff, frame scatter around the knee stroke model (lower = less
noise left in the angles), mean 95 % CI half-width over the six readings (lower = more precise) and
the readings themselves (they should agree within a fraction of a degree).

    python scripts/compare_filters.py                       # all example videos
    python scripts/compare_filters.py assets/examples/videos/tes1.mp4 --json out.json
"""
import argparse
import glob
import json
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, ROOT)
from src import engine, kinematics as kin  # noqa: E402

METRICS = ('knee_ext', 'knee_flex', 'hip_closed', 'torso', 'shoulder', 'elbow')
METHODS = ('savgol', 'butterworth')


def capture_inputs(path):
    """Run the full pipeline once and keep what went into kinematics.analyze."""
    seen = {}
    original = kin.analyze

    def spy(*args, **kwargs):
        seen['args'], seen['kwargs'] = args, kwargs
        return original(*args, **kwargs)
    kin.analyze = spy
    try:
        engine.analyze_video(path)
    finally:
        kin.analyze = original
    return seen


def summarise(out):
    det = out.get('detail') or {}
    halves = [(d['ci'][1] - d['ci'][0]) / 2 for k, d in det.items() if k in METRICS and d.get('ci')]
    fq = (out.get('fit_quality') or {}).get('knee') or {}
    return {'cutoff_hz': (out['quality'].get('filter') or {}).get('cutoff_hz'),
            'knee_model_sd': fq.get('resid_sd'), 'mean_ci_half': float(np.mean(halves)) if halves else None,
            'metrics': {k: out['metrics'].get(k) for k in METRICS}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('videos', nargs='*')
    ap.add_argument('--json', help='write the full comparison here')
    args = ap.parse_args(argv)
    videos = args.videos or sorted(glob.glob(os.path.join(ROOT, 'assets', 'examples', 'videos', '*.mp4')))
    rows = {}
    for path in videos:
        name = os.path.basename(path)
        try:
            inputs = capture_inputs(path)
        except Exception as err:  # a clip the pipeline rejects is reported, not fatal
            print(f"{name}: skipped ({err})")
            continue
        rows[name] = {}
        for method in METHODS:
            kin.SMOOTHING = method
            rows[name][method] = summarise(kin.analyze(*inputs['args'], **inputs['kwargs']))
        kin.SMOOTHING = 'butterworth'
        s, b = rows[name]['savgol'], rows[name]['butterworth']
        diffs = [abs(b['metrics'][k] - s['metrics'][k]) for k in METRICS if b['metrics'][k] and s['metrics'][k]]
        cut = f"{b['cutoff_hz']:.1f}" if b['cutoff_hz'] else '-'
        print(f"{name:<16} cutoff {cut:>4} Hz | model SD {s['knee_model_sd']:.2f} -> "
              f"{b['knee_model_sd']:.2f}° | CI ±{s['mean_ci_half']:.2f} -> ±{b['mean_ci_half']:.2f}° | "
              f"max reading change {max(diffs):.2f}°")
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump(rows, f, indent=2)
    return rows


if __name__ == '__main__':
    main()
