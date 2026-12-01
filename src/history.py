"""
Measurement history: every fit of a rider on a bike over time, and repeatability studies.

Fits are stored as one result.json per session (output/sessions/<id>/). This module reads them
into a light index instead of keeping a second database, so a fit deleted from disk is gone from
the history too. Riders are grouped by name (case-insensitive), bikes by the bike name given
when the fit was started.

A repeatability study is a set of fits of the same rider on the same bike, filmed without
changing anything in between. Their scatter is the measurement noise (SEM); MDC95 is the
smallest change between two fits that is unlikely to be noise. A saved study belongs to that rider
(output/studies/<rider>.json): it widens the uncertainty intervals of their fits and drives their
comparisons, and leaves every other rider untouched.
"""
import json
import os
from datetime import datetime, timezone

from src import evidence, validation

UNNAMED = ''


def key(name):
    return ' '.join((name or '').split()).casefold()


def _entry(data):
    """The fields of one stored fit that the history needs."""
    rider = data.get('rider') or {}
    detail = data.get('metric_detail') or {}
    vmetrics = (validation.load_for(rider.get('name')) or {}).get('metrics') or {}
    intervals = {}
    for k, v in (data.get('metrics') or {}).items():
        iv = evidence.interval(v, detail.get(k), (vmetrics.get(k) or {}).get('sem'))
        if iv:
            intervals[k] = [iv[0], iv[1]]
    return {
        'id': data.get('id'), 'created': data.get('created'), 'mode': data.get('mode'),
        'profile': data.get('profile'), 'score': data.get('score'),
        'rider': (rider.get('name') or '').strip(), 'rider_key': key(rider.get('name')),
        'bike': (rider.get('bike') or '').strip(), 'bike_key': key(rider.get('bike')),
        'metrics': {k: v for k, v in (data.get('metrics') or {}).items() if v},
        'intervals': intervals, 'ranges': data.get('ranges') or {},
        'quality': (data.get('quality') or {}).get('grade'), 'backend': data.get('backend'),
        'parent': data.get('parent'), 'side': (data.get('extra') or {}).get('side'),
    }


def load_all(sessions_dir):
    """Every side-view fit on disk, oldest first."""
    out = []
    if not os.path.isdir(sessions_dir):
        return out
    for sid in os.listdir(sessions_dir):
        path = os.path.join(sessions_dir, sid, 'result.json')
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if data.get('mode') in ('video', 'image'):
            out.append(_entry(data))
    out.sort(key=lambda e: e['created'] or '')
    return out


def riders(entries):
    """[{name, key, count, last, bikes: [{name, key, count, last}]}], most recent rider first."""
    groups = {}
    for e in entries:
        r = groups.setdefault(e['rider_key'], {'name': e['rider'], 'key': e['rider_key'], 'count': 0,
                                                'last': None, 'bikes': {}})
        r['count'] += 1
        r['last'] = max(r['last'] or '', e['created'] or '')
        b = r['bikes'].setdefault(e['bike_key'], {'name': e['bike'], 'key': e['bike_key'], 'count': 0, 'last': None})
        b['count'] += 1
        b['last'] = max(b['last'] or '', e['created'] or '')
    out = []
    for r in groups.values():
        r['bikes'] = sorted(r['bikes'].values(), key=lambda b: b['last'] or '', reverse=True)
        out.append(r)
    return sorted(out, key=lambda r: r['last'] or '', reverse=True)


def timeline(entries, rider_key, bike_key=None):
    """Fits of one rider (optionally one bike), oldest first."""
    return [e for e in entries if e['rider_key'] == rider_key and (bike_key is None or e['bike_key'] == bike_key)]


def study(fits):
    """
    Repeatability of each metric over fits filmed without changes.
    Returns {'metrics': {k: {sem, mdc95, repeats, ...}}, 'warnings': [codes]}.
    """
    warnings = []
    if len(fits) < 2:
        return {'metrics': {}, 'warnings': ['too_few']}
    if len({f['rider_key'] for f in fits}) > 1:
        warnings.append('several_riders')
    if len({f['bike_key'] for f in fits}) > 1:
        warnings.append('several_bikes')
    if len({f['backend'] for f in fits if f.get('backend')}) > 1:
        warnings.append('several_engines')
    if len(fits) < 3:
        warnings.append('few_repeats')
    metrics = {}
    for k in validation.METRIC_KEYS:
        groups = {}
        for f in fits:
            groups.setdefault(f['rider_key'], []).append(f['metrics'].get(k))
        r = validation.repeatability(groups)
        if r:
            metrics[k] = r
    return {'metrics': metrics, 'warnings': warnings}


def save_study(result, fits, root=None):
    """Write a one-rider study to output/studies/<rider>.json; it then applies to that rider's fits."""
    riders = {f['rider_key'] for f in fits}
    if len(riders) != 1:
        raise ValueError('A study belongs to one rider.')
    path = validation.study_path(fits[0]['rider'], root)
    out = {
        'created': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'source': 'app',
        'rider': fits[0]['rider'],
        'bikes': sorted({f['bike'] for f in fits if f.get('bike')}),
        'engines': sorted({f['backend'] for f in fits if f.get('backend')}),
        'fits': [f['id'] for f in fits],
        'metrics': result['metrics'],
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=2)
    os.replace(tmp, path)
    return out
