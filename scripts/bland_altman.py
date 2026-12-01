"""
Agreement between the video angles and a reference method (marker video, goniometer, motion capture).

CSV with one row per comparison (see docs/validation-template.csv and docs/VALIDATION.md):

    rider,condition,metric,fit,reference
    R01,preferred,knee_ext,20261201-101500-a1b2c3,147.0

'video' (a number) can replace 'fit' (a session id whose metric is read from the stored fit).
'rider' is optional; with several rows per rider the limits follow Bland & Altman (2007), so
repeated conditions of one rider do not make the limits look narrower than they are.

    python scripts/bland_altman.py measurements.csv [--plot out_dir] [--json out.json]

Prints bias with its 95 % CI, 95 % limits of agreement with approximate CIs and the proportional
bias slope per metric. A constant bias with narrow limits can be corrected; wide limits cannot.
Static goniometer readings differ systematically from dynamic video angles (Fonda et al. 2014), so
compare like with like (see docs/VALIDATION.md).
"""
import json
import argparse
import csv
import os
import sys
from collections import defaultdict

import numpy as np

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src import validation  # noqa: E402
from scripts.repeatability import load_result  # noqa: E402


def read_rows(path):
    """{metric: (video values, reference values, riders)}; riders are None when the column is absent."""
    pairs = defaultdict(lambda: ([], [], []))
    cache = {}
    with open(path, newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if not (row.get('metric') or '').strip() or not (row.get('reference') or '').strip():
                continue
            k = row['metric'].strip()
            if row.get('video'):
                v = float(row['video'])
            else:
                fit = row['fit'].strip()
                cache.setdefault(fit, load_result(fit))
                v = cache[fit]['metrics'].get(k) or None  # 0 means not measured
            pairs[k][0].append(v)
            pairs[k][1].append(float(row['reference']))
            pairs[k][2].append((row.get('rider') or '').strip() or None)
    return pairs


def plot(metric, r, out_dir):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 4), dpi=150)
    ax.scatter(r['mean'], r['diff'], s=18, color='#3D63E6')
    for y, ls in ((r['bias'], '-'), (r['loa'][0], '--'), (r['loa'][1], '--')):
        ax.axhline(y, color='#444', linestyle=ls, linewidth=1)
    ax.set_xlabel('Mean of video and reference (°)')
    ax.set_ylabel('Video − reference (°)')
    if r.get('slope') is not None:
        x = np.linspace(min(r['mean']), max(r['mean']), 2)
        ax.plot(x, r['bias'] + r['slope'] * (x - np.mean(r['mean'])), color='#B4500F', linewidth=1)
    riders = f", {r['riders']} riders" if r.get('riders') else ''
    ax.set_title(f"{metric}: bias {r['bias']:+.1f}°, LoA {r['loa'][0]:+.1f} to {r['loa'][1]:+.1f}° (n={r['n']}{riders})")
    fig.tight_layout()
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f'bland_altman_{metric}.png')
    fig.savefig(path)
    plt.close(fig)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('csv')
    ap.add_argument('--plot', metavar='DIR', help='write Bland-Altman plots here')
    ap.add_argument('--json', metavar='FILE', help='write all results as JSON')
    args = ap.parse_args(argv)
    results = {}
    print(f"{'Metric':<12}{'n':>4}{'riders':>7}{'Bias [95% CI]':>22}{'LoA low':>10}{'LoA high':>10}{'Slope':>8}")
    for k, (video, ref, riders) in read_rows(args.csv).items():
        r = validation.bland_altman(video, ref, riders if any(riders) else None)
        if not r:
            print(f"{k:<12} fewer than 3 pairs, skipped")
            continue
        results[k] = r
        ci = r.get('bias_ci') or [float('nan')] * 2
        slope = f"{r['slope']:+.2f}" if r.get('slope') is not None else '–'
        print(f"{k:<12}{r['n']:>4}{r.get('riders') or '–':>7}{r['bias']:>+7.1f}° [{ci[0]:+.1f}, {ci[1]:+.1f}]"
              f"{r['loa'][0]:>+9.1f}°{r['loa'][1]:>+9.1f}°{slope:>8}")
        if args.plot:
            print('  ', plot(k, r, args.plot))
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump({k: {x: v for x, v in r.items() if x not in ('mean', 'diff')} for k, r in results.items()}, f, indent=2)
    return results


if __name__ == '__main__':
    main()
