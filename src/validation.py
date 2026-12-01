"""
Measurement-quality statistics: repeatability (ICC, SEM, MDC) and agreement (Bland-Altman).

* Repeatability: film the same rider several times without changing the bike. The spread between
  those repeats is the measurement noise. SEM = within-rider SD; MDC95 = 1.96 * sqrt(2) * SEM is the
  smallest change between two fits that is unlikely to be noise (Weir 2005).
  With several riders, ICC(2,1) (two-way random, absolute agreement; Shrout & Fleiss 1979) says how
  well the method separates riders.
* Agreement: compare the video angle with a reference (goniometer, marker video, motion capture) on
  the same pedal strokes. Bias = mean difference, limits of agreement = bias +/- 1.96 SD (Bland &
  Altman 1986). With several pairs per rider the SD includes the between-rider part of the
  differences (Bland & Altman 2007), otherwise the limits come out too narrow. Proportional bias is
  the slope of the differences on the means.

Where results live and whom they apply to:

* assets/validation.json: a study over several riders (scripts/repeatability.py --write). It describes
  the method and applies to every fit.
* output/studies/<rider>.json: a study one rider ran in the app's history view. It applies only to
  that rider's fits, because one person's re-filming scatter says nothing about anyone else's.

Without either file the app is complete: each fit's own 95 % interval (stroke bootstrap) is the
uncertainty, and no correction is applied to any reading.
"""
import json
import math
import os

import numpy as np

from src import config

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
VALIDATION_PATH = os.path.join(ROOT, 'assets', 'validation.json')
STUDIES_DIR = os.path.join(config.data_dir(), 'studies')
METRIC_KEYS = ('knee_ext', 'knee_flex', 'hip_closed', 'torso', 'shoulder', 'elbow')


def _read(path):
    if not os.path.isfile(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def load(path=VALIDATION_PATH):
    """The method-wide study (several riders), or None. Single-rider studies saved by older versions
    of the app into this file are ignored: they describe one person, not the method."""
    data = _read(path)
    if not data or data.get('source') == 'app':
        return None
    return dict(data, scope='method')


def rider_key(name):
    return ' '.join((name or '').split()).casefold()


def study_path(name, root=None):
    key = rider_key(name)
    slug = ''.join(c if c.isalnum() else '-' for c in key).strip('-') or 'unnamed'
    return os.path.join(root or STUDIES_DIR, f'{slug}.json')


def load_rider(name, root=None):
    """A rider's own repeatability study, or None."""
    data = _read(study_path(name, root))
    if not data or rider_key(data.get('rider')) != rider_key(name):
        return None
    return dict(data, scope='rider')


def load_for(name, root=None):
    """The study that applies to a rider's fits: their own if they ran one, else the method-wide one."""
    return load_rider(name, root) or load()


def icc_2_1(table):
    """
    ICC(2,1) for an n_subjects x k_repeats table (no missing values).
    Returns None with fewer than 2 subjects or 2 repeats.
    """
    x = np.asarray(table, float)
    if x.ndim != 2 or x.shape[0] < 2 or x.shape[1] < 2 or not np.isfinite(x).all():
        return None
    n, k = x.shape
    grand = x.mean()
    ssr = k * np.sum((x.mean(axis=1) - grand) ** 2)
    ssc = n * np.sum((x.mean(axis=0) - grand) ** 2)
    sst = np.sum((x - grand) ** 2)
    sse = sst - ssr - ssc
    msr, msc, mse = ssr / (n - 1), ssc / (k - 1), sse / ((n - 1) * (k - 1))
    den = msr + (k - 1) * mse + k * (msc - mse) / n
    return float((msr - mse) / den) if den > 0 else None


def repeatability(groups):
    """
    groups: {subject: [value, value, ...]} repeated measurements of one metric per rider.
    Returns SEM (pooled within-rider SD), MDC95, the number of repeats and, with 2+ riders, ICC(2,1).
    """
    groups = {s: [float(v) for v in vs if v is not None and math.isfinite(float(v))] for s, vs in groups.items()}
    groups = {s: vs for s, vs in groups.items() if len(vs) >= 2}
    if not groups:
        return None
    ss = sum(np.sum((np.array(v) - np.mean(v)) ** 2) for v in groups.values())
    dof = sum(len(v) - 1 for v in groups.values())
    sem = math.sqrt(ss / dof) if dof else None
    out = {'sem': sem, 'mdc95': 1.96 * math.sqrt(2) * sem if sem is not None else None,
           'riders': len(groups), 'repeats': sum(len(v) for v in groups.values())}
    k = min(len(v) for v in groups.values())
    if len(groups) >= 2:
        out['icc'] = icc_2_1([v[:k] for v in groups.values()])
    return out


def _repeated_sd(d, subjects):
    """
    SD of single differences when riders contribute several pairs and the true value may change
    between them (Bland & Altman 2007, J Biopharm Stat 17:571-582): one-way ANOVA of the
    differences by rider, within variance MS_res plus between component (MS_subj - MS_res) / m0,
    m0 = (sum m_i - sum m_i^2 / sum m_i) / (n - 1).
    """
    groups = {}
    for v, sub in zip(d, subjects):
        groups.setdefault(sub, []).append(v)
    n, total = len(groups), len(d)
    if n < 2 or total <= n:
        return None
    grand = float(np.mean(d))
    ss_subj = sum(len(g) * (np.mean(g) - grand) ** 2 for g in groups.values())
    ss_res = sum(np.sum((np.asarray(g) - np.mean(g)) ** 2) for g in groups.values())
    ms_subj, ms_res = ss_subj / (n - 1), ss_res / (total - n)
    m = np.array([len(g) for g in groups.values()], float)
    m0 = (m.sum() - (m ** 2).sum() / m.sum()) / (n - 1)
    between = max(0.0, (ms_subj - ms_res) / m0)
    return math.sqrt(ms_res + between), n


def bland_altman(video, reference, subjects=None):
    """
    Bias and 95 % limits of agreement of video minus reference.
    subjects (optional, same length): rider of each pair; with repeated riders the SD follows
    Bland & Altman (2007). Also returns approximate 95 % CIs of the limits (Bland & Altman 1999,
    SE = SD * sqrt(3 / n), n = pairs or riders) and the proportional-bias slope with its 95 % CI.
    """
    a, b = np.asarray(video, float), np.asarray(reference, float)
    ok = np.isfinite(a) & np.isfinite(b)
    d = a[ok] - b[ok]
    if len(d) < 3:
        return None
    bias, sd = float(d.mean()), float(d.std(ddof=1))
    n_eff = len(d)
    method = 'independent'
    if subjects is not None:
        subs = [s for s, keep in zip(subjects, ok) if keep]
        rep = _repeated_sd(d, subs)
        if rep:
            sd, n_eff = rep
            method = 'repeated'
    loa = [bias - 1.96 * sd, bias + 1.96 * sd]
    out = {'n': int(len(d)), 'riders': n_eff if method == 'repeated' else None, 'method': method,
           'bias': bias, 'sd': sd, 'loa': loa,
           'mean': ((a[ok] + b[ok]) / 2).tolist(), 'diff': d.tolist()}
    if n_eff >= 3:
        from scipy import stats
        t = float(stats.t.ppf(0.975, n_eff - 1))
        se_bias, se_loa = sd / math.sqrt(n_eff), sd * math.sqrt(3.0 / n_eff)
        out['bias_ci'] = [bias - t * se_bias, bias + t * se_bias]
        out['loa_ci'] = [[loa[0] - t * se_loa, loa[0] + t * se_loa], [loa[1] - t * se_loa, loa[1] + t * se_loa]]
        mean = (a[ok] + b[ok]) / 2
        if np.ptp(mean) > 0:
            reg = stats.linregress(mean, d)
            tt = float(stats.t.ppf(0.975, len(d) - 2))
            out['slope'] = float(reg.slope)
            out['slope_ci'] = [float(reg.slope - tt * reg.stderr), float(reg.slope + tt * reg.stderr)]
    return out
