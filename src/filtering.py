"""
Low-pass filtering of keypoint tracks the way gait and cycling labs do it.

A 2nd-order Butterworth filter run forwards and backwards (zero phase lag, 4th order in effect).
The cutoff is not a fixed guess: Winter's residual analysis picks it per clip. For a range of
cutoffs the RMS difference between raw and filtered signal is computed; at high cutoffs that
residual is almost pure noise and falls on a straight line, whose intercept estimates the noise
RMS. The chosen cutoff is where the residual curve meets that noise level, i.e. where removing
more would start to remove signal (Winter DA, Biomechanics and Motor Control of Human Movement,
4th ed. 2009, ch. 2).

Pedalling at 60-110 rpm is 1-1.8 Hz and the joint-angle curves are modelled with four harmonics,
so the cutoff never goes below 1.25 x the 4th harmonic of the clip's pedalling frequency, and never
below MIN_CUTOFF_HZ. On the example clips the residual analysis lands below that floor, so in
practice the floor decides (see scripts/compare_filters.py).
"""
import numpy as np

try:
    from scipy.signal import butter, filtfilt
except Exception:  # scipy is optional; callers fall back to no filtering
    butter = filtfilt = None

ORDER = 2
MIN_CUTOFF_HZ = 6.0
HARMONICS_KEPT = 4
HARMONIC_MARGIN = 1.25
# Running a 2nd-order filter twice lowers its -3 dB point; Winter's correction keeps the
# requested cutoff (C = 0.802 for two passes).
TWO_PASS_CORRECTION = 0.802


def _design(fc, fps):
    wn = min(0.99, (fc / TWO_PASS_CORRECTION) / (fps / 2.0))
    return butter(ORDER, wn)


def _stretches(finite):
    """(start, stop) of each run of True."""
    out, i, n = [], 0, len(finite)
    while i < n:
        if not finite[i]:
            i += 1
            continue
        j = i
        while j < n and finite[j]:
            j += 1
        out.append((i, j))
        i = j
    return out


def lowpass(arr, fps, fc):
    """Zero-phase Butterworth low-pass over each finite stretch of a (n,) or (n, d) array."""
    arr = np.array(arr, float)
    if butter is None or fc is None or fps <= 2 * fc * 1.05:
        return arr
    b, a = _design(fc, fps)
    pad = 3 * max(len(a), len(b))
    finite = np.all(np.isfinite(arr), axis=-1) if arr.ndim > 1 else np.isfinite(arr)
    out = arr.copy()
    for i, j in _stretches(finite):
        if j - i > pad:
            out[i:j] = filtfilt(b, a, arr[i:j], axis=0)
    return out


def residual(signal, fps, fc):
    """RMS difference between a 1-D signal and its low-passed version (finite samples only)."""
    x = np.asarray(signal, float)
    y = lowpass(x, fps, fc)
    ok = np.isfinite(x) & np.isfinite(y)
    return float(np.sqrt(np.mean((x[ok] - y[ok]) ** 2))) if ok.sum() > 10 else np.nan


def residual_cutoff(signal, fps, lo=MIN_CUTOFF_HZ, step=0.5):
    """
    Winter's residual analysis for one signal. Returns the cutoff in Hz, or None if the clip is
    too short or too gappy to decide.
    """
    if butter is None:
        return None
    hi = 0.45 * fps
    if hi <= lo + 2 * step:
        return None
    fcs = np.arange(lo, hi, step)
    res = np.array([residual(signal, fps, f) for f in fcs])
    if not np.isfinite(res).all() or res.max() <= 0:
        return None
    # straight line through the upper half of the curve (noise region)
    upper = fcs >= fcs[0] + 0.5 * (fcs[-1] - fcs[0])
    slope, intercept = np.polyfit(fcs[upper], res[upper], 1)
    below = np.nonzero(res <= intercept)[0]
    return float(fcs[below[0]]) if len(below) else float(fcs[-1])


def pedal_frequency(signal, fps, band=(0.7, 2.5)):
    """Dominant frequency (Hz) of a 1-D signal within the pedalling band, or None."""
    x = np.asarray(signal, float)
    x = x[np.isfinite(x)]
    if len(x) < 4 * fps:
        return None
    x = x - x.mean()
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    freqs = np.fft.rfftfreq(len(x), 1.0 / fps)
    sel = (freqs >= band[0]) & (freqs <= band[1])
    return float(freqs[sel][np.argmax(spec[sel])]) if sel.any() else None


def floor_for(f0):
    """Lowest cutoff that keeps the modelled harmonics of pedalling at f0 Hz."""
    return max(MIN_CUTOFF_HZ, HARMONIC_MARGIN * HARMONICS_KEPT * f0) if f0 else MIN_CUTOFF_HZ


def clip_cutoff(signals, fps, f0=None):
    """
    One cutoff for a clip: the median of the per-signal residual cutoffs, but never below the
    floor that keeps four harmonics of the pedalling frequency f0 (estimated if not given).
    Returns (cutoff_hz, floor_hz), or (None, floor_hz) when it cannot be decided.
    """
    if f0 is None:
        f0s = [f for f in (pedal_frequency(s, fps) for s in signals) if f]
        f0 = float(np.median(f0s)) if f0s else None
    floor = floor_for(f0)
    if floor >= 0.45 * fps:
        return None, floor
    cuts = [c for c in (residual_cutoff(s, fps, lo=floor) for s in signals) if c is not None]
    if not cuts:
        return None, floor
    return max(floor, float(np.median(cuts))), floor
