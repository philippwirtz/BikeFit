"""Training data from FIT files next to the clip (src/training.py, scripts/make_fit.py, API)."""
import json
import math
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from scripts.make_fit import synthetic, write_fit  # noqa: E402
from src import training  # noqa: E402

START = datetime(2026, 11, 12, 10, 0, tzinfo=timezone.utc)
CLIP_AT = 300  # the clip starts five minutes into the ride
CLIP_S = 30


def _ride(tmp_path, wave=0.0):
    samples = synthetic(600, cadence=88, cadence_wave=wave, seed=4)
    path = tmp_path / 'ride.fit'
    write_fit(str(path), START, samples)
    return str(path), samples


def _track(samples, fps=30):
    """Crank angle of a clip whose cadence follows the FIT cadence from CLIP_AT on."""
    t = np.arange(0, CLIP_S, 1 / fps)
    rpm = np.interp(t, np.arange(CLIP_S), [samples[CLIP_AT + i]['cadence'] for i in range(CLIP_S)])
    theta = np.cumsum(rpm * 6.0 / fps) % 360
    return {'t': t.round(3).tolist(), 'theta': theta.round(1).tolist()}


def test_fit_round_trip_and_units(tmp_path):
    path, samples = _ride(tmp_path)
    recs, info = training.parse_fit(path)
    assert len(recs) == 600 and info['start'] == START.isoformat()
    assert recs[10]['power'] == round(samples[10]['power'])
    assert recs[10]['speed'] == pytest.approx(samples[10]['speed_kmh'], abs=0.01)
    bad = tmp_path / 'bad.fit'
    bad.write_bytes(b'not a fit file at all')
    with pytest.raises(training.TrainingError):
        training.parse_fit(str(bad))


def test_window_summary_and_cadence_check(tmp_path):
    path, samples = _ride(tmp_path)
    recs, _ = training.parse_fit(path)
    track = _track(samples)
    vid = training.video_cadence(track, CLIP_S)
    w = training.window(recs, START + timedelta(seconds=CLIP_AT), CLIP_S, vid, 'manual')
    clip = samples[CLIP_AT:CLIP_AT + CLIP_S]
    assert w['summary']['power_avg'] == pytest.approx(np.mean([round(s['power']) for s in clip]), abs=0.5)
    assert len(w['samples']) == CLIP_S and w['samples'][0]['t'] == 0
    assert w['cadence_check']['ok'] and abs(w['cadence_check']['diff']) < 2
    with pytest.raises(training.TrainingError, match="does not cover"):
        training.window(recs, START + timedelta(hours=2), CLIP_S, vid)


def test_cadence_match_corrects_a_wrong_clock(tmp_path):
    path, samples = _ride(tmp_path, wave=6.0)
    recs, _ = training.parse_fit(path)
    vid = training.video_cadence(_track(samples), CLIP_S)
    guess = START + timedelta(seconds=CLIP_AT + 25)  # camera clock 25 s off
    start, method, corr = training.locate(recs, guess, CLIP_S, vid)
    assert method == 'cadence' and corr > 0.8
    assert abs((start - (START + timedelta(seconds=CLIP_AT))).total_seconds()) <= 1


def test_steady_cadence_keeps_the_clock_guess(tmp_path):
    path, samples = _ride(tmp_path, wave=0.0)
    recs, _ = training.parse_fit(path)
    flat = {'t': [i / 30 for i in range(900)], 'theta': [(i * 17.6) % 360 for i in range(900)]}
    vid = training.video_cadence(flat, CLIP_S)
    guess = START + timedelta(seconds=CLIP_AT)
    assert training.locate(recs, guess, CLIP_S, vid) == (guess, None, None)


def test_start_from_file_time(tmp_path):
    end = START + timedelta(seconds=CLIP_AT + CLIP_S)
    start, method = training.video_start(None, CLIP_S, mtime_ms=end.timestamp() * 1000)
    assert method == 'file_time' and start == START + timedelta(seconds=CLIP_AT)
    assert training.video_start(None, CLIP_S) == (None, None)


def test_training_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from src.web import app as web
    sessions = tmp_path / 'sessions'
    sid = 'zz-train'
    (sessions / sid).mkdir(parents=True)
    with open(os.path.join(os.path.dirname(__file__), '..', 'assets', 'demo', 'result.json'), encoding='utf-8') as f:
        data = json.load(f)
    path, samples = _ride(tmp_path)
    data['id'] = sid
    dur = data['quality']['duration_s']  # the demo clip with its own crank track (~7.7 s, ~81 rpm)
    end = START + timedelta(seconds=CLIP_AT + dur)
    data['source'] = {'sample': 'videos/tes2.mp4', 'type': 'video', 'mtime_ms': end.timestamp() * 1000}
    (sessions / sid / 'result.json').write_text(json.dumps(data), encoding='utf-8')
    monkeypatch.setattr(web, 'SESSIONS_DIR', str(sessions))
    monkeypatch.setattr(training, '_creation_time', lambda p: None)
    c = TestClient(web.app)
    with open(path, 'rb') as f:
        r = c.post(f'/api/sessions/{sid}/training', files={'file': ('ride.fit', f, 'application/octet-stream')})
    assert r.status_code == 200, r.text
    tr = r.json()
    assert tr['method'] == 'file_time' and tr['start'] == (START + timedelta(seconds=CLIP_AT)).isoformat()
    shifted = c.post(f'/api/sessions/{sid}/training/sync', json={'shift_s': 5}).json()
    assert shifted['method'] == 'manual'
    assert shifted['start'] == (START + timedelta(seconds=CLIP_AT + 5)).isoformat()
    got = c.get(f'/api/sessions/{sid}', params={'lang': 'de'}).json()
    rows = {r['label']: r['value'] for r in got['befund']['method']['rows']}
    assert 'Belastung im Clip' in rows and 'W' in rows['Belastung im Clip']
    # the demo pedals ~81 rpm, the synthetic ride 88 rpm: the report asks to check the alignment
    assert any('Trittfrequenz aus dem Video' in x for x in got['befund']['assessment'])
    with open(path, 'rb') as f:
        assert c.post(f'/api/sessions/{sid}/training', files={'file': ('ride.csv', f, 'text/csv')}).status_code == 400
    assert c.delete(f'/api/sessions/{sid}/training').json() == {'deleted': True}
    assert 'training' not in json.loads((sessions / sid / 'result.json').read_text(encoding='utf-8'))
    shutil.rmtree(sessions)
    assert math.isfinite(1.0)
