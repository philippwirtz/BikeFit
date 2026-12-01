"""
Training data next to the video: power, cadence, heart rate and speed from a FIT file
(smart trainer, bike computer, watch), cut to the seconds of the clip.

Synchronising the clock of the camera with the clock of the FIT file:

1. A start time for the clip: the container's creation time (most phones write it, in UTC), else
   the file's modification time minus the clip length (sent by the browser at upload).
2. If the cadence varies enough, the per-second video cadence (from the crank angle) is slid along
   the FIT cadence within +/-90 s of that start, and the best match is taken when it is clearly
   better than the metadata guess.
3. Otherwise, or when both fail, the rider sets the start by hand (shift in seconds or a clock time).

The FIT records are UTC; all times here are timezone-aware UTC datetimes.
"""
import math
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone

import numpy as np

FIELDS = ('power', 'cadence', 'heart_rate', 'speed')
SEARCH_S = 90          # cadence search window around the metadata start
MIN_CADENCE_SD = 2.0   # rpm: below this the cadence is too steady to locate the clip
MIN_CORR = 0.6         # correlation needed to trust a cadence match


class TrainingError(ValueError):
    """The file is not a usable FIT file or does not cover the clip."""


def parse_fit(path):
    """Records [{time, power, cadence, heart_rate, speed}] (speed in km/h) and a little session info."""
    try:
        import fitdecode
    except ImportError:  # pragma: no cover - listed in requirements
        raise TrainingError("Reading FIT files needs the fitdecode package (pip install fitdecode).")
    records, info = [], {}
    try:
        with fitdecode.FitReader(path, check_crc=fitdecode.CrcCheck.WARN) as fit:
            for frame in fit:
                if frame.frame_type != fitdecode.FIT_FRAME_DATA:
                    continue
                if frame.name == 'record' and frame.has_field('timestamp'):
                    ts = frame.get_value('timestamp')
                    if not isinstance(ts, datetime):
                        continue
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                    rec = {'time': ts}
                    for name, key in (('power', 'power'), ('cadence', 'cadence'), ('heart_rate', 'heart_rate')):
                        v = frame.get_value(name, fallback=None)
                        rec[key] = float(v) if isinstance(v, (int, float)) else None
                    sp = frame.get_value('enhanced_speed', fallback=None)
                    if sp is None:
                        sp = frame.get_value('speed', fallback=None)
                    rec['speed'] = float(sp) * 3.6 if isinstance(sp, (int, float)) else None
                    records.append(rec)
                elif frame.name == 'session':
                    info['sport'] = str(frame.get_value('sport', fallback='') or '')
                    info['sub_sport'] = str(frame.get_value('sub_sport', fallback='') or '')
                elif frame.name == 'file_id':
                    info['manufacturer'] = str(frame.get_value('manufacturer', fallback='') or '')
    except TrainingError:
        raise
    except Exception:
        raise TrainingError("This is not a readable FIT file.")
    if not records:
        raise TrainingError("The FIT file has no data records.")
    records.sort(key=lambda r: r['time'])
    info.update(start=records[0]['time'].isoformat(), end=records[-1]['time'].isoformat(), records=len(records))
    return records, info


def video_start(path, duration_s, mtime_ms=None):
    """
    (start UTC datetime, method) for a clip, or (None, None).
    method: 'metadata' (container creation time) or 'file_time' (modification time - duration).
    """
    created = _creation_time(path) if path and os.path.isfile(path) else None
    if created:
        return created, 'metadata'
    if mtime_ms:
        try:
            end = datetime.fromtimestamp(float(mtime_ms) / 1000.0, tz=timezone.utc)
            return end - timedelta(seconds=float(duration_s or 0)), 'file_time'
        except (OverflowError, OSError, ValueError):
            pass
    return None, None


def _creation_time(path):
    try:
        import imageio_ffmpeg
        out = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-i', path],
                             capture_output=True, text=True, timeout=20).stderr
    except Exception:
        return None
    m = re.search(r'creation_time\s*:\s*(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?)(Z|[+-]\d\d:?\d\d)?', out)
    if not m:
        return None
    try:
        ts = datetime.fromisoformat(m.group(1).split('.')[0])
    except ValueError:
        return None
    tz = m.group(2)
    if tz and tz != 'Z':
        sign = 1 if tz[0] == '+' else -1
        hh, mm = int(tz[1:3]), int(tz[-2:])
        ts = ts - sign * timedelta(hours=hh, minutes=mm)
    if ts.year < 2005:  # cameras without a clock write 1904/1970
        return None
    return ts.replace(tzinfo=timezone.utc)


def video_cadence(track, duration_s):
    """Per-second cadence (rpm) of the clip from the unwrapped crank angle, or None."""
    t = np.asarray((track or {}).get('t') or [], float)
    th = np.asarray([v if v is not None else np.nan for v in (track or {}).get('theta') or []], float)
    if len(t) < 10 or len(t) != len(th):
        return None
    ok = np.isfinite(th)
    if ok.sum() < 10:
        return None
    unwrapped = np.degrees(np.unwrap(np.radians(th[ok])))
    if unwrapped[-1] < unwrapped[0]:
        unwrapped = -unwrapped
    tt = t[ok]
    secs = np.arange(0, int(math.floor(min(duration_s or tt[-1], tt[-1]))))
    rpm = []
    for s in secs:
        m = (tt >= s) & (tt < s + 1.5)
        if m.sum() >= 4:
            slope = np.polyfit(tt[m], unwrapped[m], 1)[0]
            rpm.append(slope / 6.0)
        else:
            rpm.append(np.nan)
    rpm = np.array(rpm)
    return rpm if np.isfinite(rpm).sum() >= 5 else None


def _per_second(records, start, seconds, field):
    """FIT values for start..start+seconds, one per second (nearest record within 1.5 s)."""
    times = np.array([(r['time'] - start).total_seconds() for r in records])
    vals = np.array([r[field] if r[field] is not None else np.nan for r in records], float)
    out = np.full(seconds, np.nan)
    for s in range(seconds):
        i = int(np.argmin(np.abs(times - s)))
        if abs(times[i] - s) <= 1.5:
            out[s] = vals[i]
    return out


def _corr(a, b):
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 5 or np.std(a[ok]) < 1e-6 or np.std(b[ok]) < 1e-6:
        return None
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def locate(records, start_guess, duration_s, vid_rpm=None):
    """
    Final clip start and the method used. Tries a cadence match around start_guess (or over the
    whole file without a guess) when the video cadence varies enough.
    """
    seconds = max(1, int(round(duration_s)))
    if vid_rpm is not None and np.nanstd(vid_rpm) >= MIN_CADENCE_SD:
        first, last = records[0]['time'], records[-1]['time']
        if start_guess is not None:
            lo, hi = start_guess - timedelta(seconds=SEARCH_S), start_guess + timedelta(seconds=SEARCH_S)
        else:
            lo, hi = first, last - timedelta(seconds=seconds)
        lo, hi = max(lo, first), min(hi, last - timedelta(seconds=seconds))
        best, best_r = None, None
        n = int((hi - lo).total_seconds())
        for k in range(0, max(0, n) + 1):
            cand = lo + timedelta(seconds=k)
            r = _corr(vid_rpm, _per_second(records, cand, len(vid_rpm), 'cadence'))
            if r is not None and (best_r is None or r > best_r):
                best, best_r = cand, r
        if best is not None and best_r >= MIN_CORR:
            return best, 'cadence', best_r
    return start_guess, None, None


def window(records, start, duration_s, vid_rpm=None, method='manual', corr=None):
    """The clip's training data: per-second samples (t from clip start), summary and cadence check."""
    if start is None:
        raise TrainingError("No start time for the clip. Set it by hand.")
    end = start + timedelta(seconds=duration_s)
    if end < records[0]['time'] or start > records[-1]['time']:
        raise TrainingError("The FIT file does not cover the time of the clip. Check the file or set the start by hand.")
    seconds = max(1, int(round(duration_s)))
    samples = {f: _per_second(records, start, seconds, f) for f in FIELDS}
    covered = int(np.isfinite(np.vstack(list(samples.values()))).any(axis=0).sum())
    if covered < max(3, seconds // 3):
        raise TrainingError("The FIT file has almost no data during the clip.")

    def stat(a, fn):
        a = a[np.isfinite(a)]
        return float(fn(a)) if len(a) else None
    summary = {
        'power_avg': stat(samples['power'], np.mean), 'power_max': stat(samples['power'], np.max),
        'cadence_avg': stat(samples['cadence'], np.mean), 'heart_rate_avg': stat(samples['heart_rate'], np.mean),
        'heart_rate_max': stat(samples['heart_rate'], np.max), 'speed_avg': stat(samples['speed'], np.mean),
        'seconds': covered,
    }
    check = None
    if vid_rpm is not None and summary['cadence_avg']:
        v = float(np.nanmean(vid_rpm))
        check = {'video_rpm': v, 'fit_rpm': summary['cadence_avg'], 'diff': v - summary['cadence_avg'],
                 'ok': abs(v - summary['cadence_avg']) <= 3.0}
    return {
        'start': start.isoformat(), 'method': method, 'corr': corr,
        'samples': [{'t': s, **{f: (None if not math.isfinite(samples[f][s]) else round(float(samples[f][s]), 1))
                                for f in FIELDS}} for s in range(seconds)],
        'summary': summary, 'cadence_check': check,
    }


def build(fit_path, video_path, duration_s, track, mtime_ms=None, start_override=None, shift_s=0.0, windows=None):
    """
    Everything the studio stores for a clip's training data. start_override: ISO UTC string.
    windows: [(label, from_s, to_s)] seconds of the file to summarise as well (fatigue comparison).
    """
    records, info = parse_fit(fit_path)
    vid_rpm = video_cadence(track, duration_s)
    if start_override:
        start = datetime.fromisoformat(start_override)
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        method, corr = 'manual', None
    else:
        guess, guess_method = video_start(video_path, duration_s, mtime_ms)
        start, method, corr = locate(records, guess, duration_s, vid_rpm)
        if method is None:
            method = guess_method
    if start is not None and shift_s:
        start = start + timedelta(seconds=float(shift_s))
        method = 'manual'
    out = window(records, start, duration_s, vid_rpm, method or 'manual', corr)
    out['file'] = info
    if windows:
        out['windows'] = {}
        for label, lo, hi in windows:
            try:
                out['windows'][label] = window(records, start + timedelta(seconds=lo), hi - lo)['summary']
            except TrainingError:
                out['windows'][label] = None
    return out
