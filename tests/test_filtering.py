"""Zero-phase Butterworth filtering with a residual-analysis cutoff (src/filtering.py)."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src import filtering as F  # noqa: E402
from src import kinematics as kin  # noqa: E402

FPS = 30.0


def _pedalling(rpm, seconds=20, noise=3.0, seed=1):
    t = np.arange(0, seconds, 1 / FPS)
    f0 = rpm / 60.0
    true = 50 * np.sin(2 * np.pi * f0 * t) + 12 * np.sin(2 * np.pi * 2 * f0 * t + 0.4) \
        + 4 * np.sin(2 * np.pi * 4 * f0 * t)
    return true, true + np.random.default_rng(seed).normal(0, noise, len(t))


def test_lowpass_removes_noise_without_phase_lag():
    true, noisy = _pedalling(90)
    out = F.lowpass(noisy, FPS, 7.0)
    assert np.sqrt(np.mean((out - true) ** 2)) < 0.75 * np.sqrt(np.mean((noisy - true) ** 2))
    # zero phase: the filtered curve lines up with the true one (cross-correlation peak at lag 0)
    lags = range(-3, 4)
    xc = [np.dot(np.roll(out, k)[10:-10], true[10:-10]) for k in lags]
    assert list(lags)[int(np.argmax(xc))] == 0


def test_lowpass_keeps_gaps_and_skips_short_stretches():
    _, noisy = _pedalling(90, seconds=4)
    x = noisy.copy()
    x[40:45] = np.nan
    x[-6:-4] = np.nan  # leaves a 4-sample stretch at the end, too short to filter
    out = F.lowpass(x, FPS, 7.0)
    assert np.isnan(out[40:45]).all()
    assert np.array_equal(out[-4:], x[-4:])
    assert not np.array_equal(out[:40], x[:40])


@pytest.mark.parametrize('rpm', [70, 90, 110])
def test_pedal_frequency_and_cadence_aware_floor(rpm):
    _, noisy = _pedalling(rpm)
    f0 = F.pedal_frequency(noisy, FPS)
    assert f0 == pytest.approx(rpm / 60, abs=0.06)
    floor = F.floor_for(f0)
    assert floor >= F.HARMONIC_MARGIN * 4 * f0 - 1e-9 and floor >= F.MIN_CUTOFF_HZ
    cutoff, used_floor = F.clip_cutoff([noisy], FPS)
    assert cutoff >= used_floor


def test_too_slow_frame_rate_falls_back_to_savgol():
    # at 12 fps the four harmonics of 110 rpm do not fit below the usable band
    cutoff, floor = F.clip_cutoff([_pedalling(110)[1][::3]], 10.0)
    assert cutoff is None and floor > 0.45 * 10.0


def test_clean_tracks_reports_the_filter(monkeypatch):
    n = int(10 * FPS)
    t = np.arange(n) / FPS
    raw, conf = {}, {}
    for j in kin.SIDE_JOINTS:
        raw[j] = np.column_stack([100 + 20 * np.sin(2 * np.pi * 1.5 * t), 200 + 20 * np.cos(2 * np.pi * 1.5 * t)])
        conf[j] = np.ones(n)
    info = {}
    kin.clean_tracks(raw, conf, FPS, info)
    assert info['method'] == 'butterworth' and info['cutoff_hz'] >= info['floor_hz']
    monkeypatch.setattr(kin, 'SMOOTHING', 'savgol')
    info = {}
    kin.clean_tracks(raw, conf, FPS, info)
    assert info == {'method': 'savgol', 'cutoff_hz': None, 'floor_hz': None}
