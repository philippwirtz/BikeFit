"""
Setup log per rider and bike: what the bike looked like on which day, and what each change did.

Each entry is the complete setup from its date on (saddle height, setback, tilt, stem, spacers,
crank, cleats, a note). Changes are the differences to the entry before. A change is linked to the
last measurement before it and the first one after it, so its effect on the angles can be read off
and checked against measurement noise (the rider's repeatability study, else both fits' intervals).

Files: output/setups/<rider>/<bike>.json. Nothing here is needed for a measurement; the log only
adds context to the history.
"""
import json
import math
import os
import uuid
from datetime import date

from src import config, validation
from src.i18n import t

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SETUPS_DIR = os.path.join(config.data_dir(), 'setups')

# field: (low, high, unit, English label); values outside the limits are rejected
FIELDS = {
    'saddle_height_mm': (550, 950, 'mm', "Saddle height (BB to saddle top)"),
    'saddle_setback_mm': (-40, 150, 'mm', "Saddle setback (saddle nose behind BB)"),
    'saddle_tilt_deg': (-15, 15, '°', "Saddle tilt (+ = nose up)"),
    'stem_length_mm': (30, 160, 'mm', "Stem length"),
    'stem_angle_deg': (-35, 35, '°', "Stem angle"),
    'spacer_mm': (0, 80, 'mm', "Spacers under the stem"),
    'crank_mm': (140, 185, 'mm', "Crank length"),
}
TEXT_FIELDS = {'cleats': "Cleats", 'note': "Note"}
TEXT_MAX = 200


class SetupError(ValueError):
    """A value outside its limits or a malformed entry; the message names the field."""


def _slug(text):
    key = validation.rider_key(text)
    return ''.join(c if c.isalnum() else '-' for c in key).strip('-') or 'unnamed'


def path_for(rider, bike, root=None):
    return os.path.join(root or SETUPS_DIR, _slug(rider), f'{_slug(bike) if bike else "no-bike"}.json')


def load(rider, bike, root=None):
    try:
        with open(path_for(rider, bike, root), 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {'rider': rider, 'bike': bike, 'entries': []}
    data['entries'] = sorted(data.get('entries') or [], key=lambda e: (e['date'], e.get('created', '')))
    return data


def _save(data, root=None):
    path = path_for(data['rider'], data['bike'], root)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def clean_entry(raw, lang='en'):
    """Validate one entry from the API: ISO date, numbers within limits, short texts."""
    try:
        day = date.fromisoformat(str(raw.get('date') or '')).isoformat()
    except ValueError:
        raise SetupError(t(lang, "Enter a date as YYYY-MM-DD."))
    if day > date.today().isoformat():
        raise SetupError(t(lang, "The date lies in the future."))
    values = {}
    for k, (lo, hi, unit, label) in FIELDS.items():
        v = (raw.get('values') or {}).get(k)
        if v is None or v == '':
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise SetupError(t(lang, "{f}: enter a number.", f=t(lang, label)))
        if not math.isfinite(v) or not lo <= v <= hi:
            raise SetupError(t(lang, "{f}: enter a value between {lo:g} and {hi:g} {u}.", f=t(lang, label), lo=lo, hi=hi,
                               u=unit))
        values[k] = v
    texts = {k: str((raw.get('values') or {}).get(k) or raw.get(k) or '').strip()[:TEXT_MAX] for k in TEXT_FIELDS}
    if not values and not any(texts.values()):
        raise SetupError(t(lang, "Enter at least one value or a note."))
    return {'date': day, 'values': values, 'cleats': texts['cleats'], 'note': texts['note']}


def add(rider, bike, raw, root=None, lang='en'):
    entry = clean_entry(raw, lang)
    data = load(rider, bike, root)
    entry.update(id=uuid.uuid4().hex[:10], created=date.today().isoformat())
    data['entries'].append(entry)
    data['entries'].sort(key=lambda e: (e['date'], e.get('created', '')))
    data.update(rider=rider, bike=bike)
    _save(data, root)
    return entry


def delete(rider, bike, entry_id, root=None):
    data = load(rider, bike, root)
    before = len(data['entries'])
    data['entries'] = [e for e in data['entries'] if e['id'] != entry_id]
    if len(data['entries']) == before:
        return False
    _save(data, root)
    return True


def changes(entries):
    """Each entry with the fields that differ from the entry before (the first entry has none)."""
    out, prev_vals, prev_cleats = [], {}, ''
    for i, e in enumerate(entries):
        ch = []
        if i:
            for k in FIELDS:
                a, b = prev_vals.get(k), e['values'].get(k)
                if b is not None and a != b:
                    ch.append({'field': k, 'from': a, 'to': b, 'delta': None if a is None else b - a})
            if e.get('cleats') and e['cleats'] != prev_cleats:
                ch.append({'field': 'cleats', 'from': prev_cleats or None, 'to': e['cleats'], 'delta': None})
        prev_vals = dict(prev_vals, **e['values'])
        prev_cleats = e.get('cleats') or prev_cleats
        out.append(dict(e, changes=ch, state=dict(prev_vals), first=(i == 0)))
    return out


def _effect(before, after, study):
    """Angle differences between two fits, each marked real / noise / unknown."""
    vm = (study or {}).get('metrics') or {}
    out = {}
    for k in validation.METRIC_KEYS:
        a, b = before['metrics'].get(k), after['metrics'].get(k)
        if not a or not b:
            continue
        d = b - a
        mdc = (vm.get(k) or {}).get('mdc95')
        if mdc:
            real, limit, source = abs(d) > mdc, mdc, 'mdc'
        else:
            ia, ib = before['intervals'].get(k), after['intervals'].get(k)
            if ia and ib:
                ha, hb = (ia[1] - ia[0]) / 2, (ib[1] - ib[0]) / 2
                limit = math.sqrt(ha * ha + hb * hb)
                real, source = abs(d) > limit, 'ci'
            else:
                real = limit = source = None
        out[k] = {'before': a, 'after': b, 'delta': d, 'real': real, 'limit': limit, 'source': source}
    return out


def timeline(entries, fits, study=None):
    """
    Entries with their changes, the fits measured with each setup, and for every change the fit
    before and after it with the angle differences. fits: history entries of the same rider and bike.
    """
    rows = changes(entries)
    day = lambda f: (f.get('created') or '')[:10]  # noqa: E731
    for i, e in enumerate(rows):
        end = rows[i + 1]['date'] if i + 1 < len(rows) else '9999-12-31'
        e['fits'] = [f['id'] for f in fits if e['date'] <= day(f) < end]
        if e['first'] or not e['changes']:
            e['effect'] = None
            continue
        before = [f for f in fits if day(f) < e['date'] and f['mode'] == 'video']
        after = [f for f in fits if e['date'] <= day(f) < end and f['mode'] == 'video']
        if before and after:
            b, a = before[-1], after[0]
            e['effect'] = {'before': b['id'], 'after': a['id'], 'before_date': b['created'],
                           'after_date': a['created'], 'metrics': _effect(b, a, study)}
        else:
            e['effect'] = None
    return rows


def setup_on(entries, when):
    """The setup state valid on an ISO date/time, or None."""
    state = None
    for e in changes(entries):
        if e['date'] <= (when or '')[:10]:
            state = e['state']
    return state
