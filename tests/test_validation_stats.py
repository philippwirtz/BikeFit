"""Agreement statistics for the validation study (src/validation.py, scripts/bland_altman.py)."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src import validation  # noqa: E402


def test_independent_pairs_give_classic_limits_with_cis():
    rng = np.random.default_rng(0)
    ref = rng.uniform(140, 155, 40)
    video = ref + 1.0 + rng.normal(0, 1.5, 40)
    r = validation.bland_altman(video, ref)
    d = video - ref
    assert r['method'] == 'independent'
    assert r['bias'] == pytest.approx(d.mean())
    assert r['loa'][1] - r['loa'][0] == pytest.approx(2 * 1.96 * d.std(ddof=1))
    assert r['bias_ci'][0] < r['bias'] < r['bias_ci'][1]
    assert r['loa_ci'][0][0] < r['loa'][0] < r['loa_ci'][0][1]
    assert r['slope_ci'][0] < 0.0 < r['slope_ci'][1]  # no proportional bias simulated


def test_repeated_pairs_per_rider_widen_the_limits():
    """Riders with their own offset: treating 30 pairs as independent would understate the limits."""
    rng = np.random.default_rng(3)
    riders, video, ref = [], [], []
    for i in range(10):
        offset = rng.normal(0, 2.0)  # rider-specific disagreement (e.g. marker placement)
        for _ in range(3):
            truth = rng.uniform(140, 155)
            riders.append(f'R{i}')
            ref.append(truth)
            video.append(truth + offset + rng.normal(0, 0.5))
    naive = validation.bland_altman(video, ref)
    rep = validation.bland_altman(video, ref, riders)
    assert rep['method'] == 'repeated' and rep['riders'] == 10 and rep['n'] == 30
    assert rep['sd'] >= naive['sd'] * 0.98
    # with equal replicates m0 equals the replicate count
    d = np.array(video) - np.array(ref)
    sd, n = validation._repeated_sd(d, riders)
    groups = d.reshape(10, 3)
    ms_res = ((groups - groups.mean(1, keepdims=True)) ** 2).sum() / 20
    ms_subj = 3 * ((groups.mean(1) - d.mean()) ** 2).sum() / 9
    assert sd == pytest.approx(np.sqrt(ms_res + (ms_subj - ms_res) / 3))


def test_proportional_bias_is_detected():
    ref = np.linspace(135, 160, 30)
    video = ref + 0.3 * (ref - 147) + np.random.default_rng(1).normal(0, 0.3, 30)
    r = validation.bland_altman(video, ref)
    assert r['slope_ci'][0] > 0


def test_csv_with_rider_column(tmp_path):
    from scripts import bland_altman
    rows = ['rider,condition,metric,video,reference']
    rng = np.random.default_rng(5)
    for i in range(6):
        for c in ('low', 'preferred', 'high'):
            t = rng.uniform(140, 155)
            rows.append(f'R{i},{c},knee_ext,{t + 1 + rng.normal(0, 1):.2f},{t:.2f}')
    rows.append(',,,,')  # blank template line is ignored
    path = tmp_path / 'm.csv'
    path.write_text('\n'.join(rows) + '\n', encoding='utf-8')
    out = bland_altman.main([str(path), '--json', str(tmp_path / 'r.json')])
    assert out['knee_ext']['method'] == 'repeated' and out['knee_ext']['riders'] == 6
    assert (tmp_path / 'r.json').exists()
