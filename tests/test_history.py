"""Measurement history (riders, bikes, timeline) and in-app repeatability studies."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src import history, validation  # noqa: E402


def _fit(root, sid, created, rider, bike, knee, mode='video', backend='mediapipe'):
    d = root / sid
    d.mkdir()
    data = {'id': sid, 'created': created, 'mode': mode, 'profile': 'road_endurance', 'backend': backend,
            'rider': {'name': rider, 'bike': bike}, 'score': 80,
            'metrics': {'knee_ext': knee, 'torso': 45.0}, 'ranges': {'knee_ext': [140, 150], 'torso': [45, 55]},
            'metric_detail': {'knee_ext': {'ci': [knee - 1, knee + 1]}}, 'quality': {'grade': 'good'}}
    (d / 'result.json').write_text(json.dumps(data), encoding='utf-8')


@pytest.fixture
def sessions(tmp_path, monkeypatch):
    monkeypatch.setattr(validation, 'load_for', lambda name, root=None: None)
    root = tmp_path / 'sessions'
    root.mkdir()
    _fit(root, 'a1', '2026-10-01T10:00:00+00:00', 'Anna', 'Tri', 146.0)
    _fit(root, 'a2', '2026-10-01T10:10:00+00:00', 'anna ', 'Tri', 147.0)
    _fit(root, 'a3', '2026-10-01T10:20:00+00:00', 'Anna', 'Tri', 145.5)
    _fit(root, 'a4', '2026-11-01T10:00:00+00:00', 'Anna', 'Road', 142.0)
    _fit(root, 'b1', '2026-09-01T10:00:00+00:00', 'Ben', '', 150.0)
    _fit(root, 'f1', '2026-09-02T10:00:00+00:00', 'Ben', '', 150.0, mode='frontal')
    (root / 'broken').mkdir()
    (root / 'broken' / 'result.json').write_text('{', encoding='utf-8')
    return root


def test_riders_group_by_name_and_bike_ignoring_case_and_spaces(sessions):
    entries = history.load_all(str(sessions))
    assert [e['id'] for e in entries] == ['b1', 'a1', 'a2', 'a3', 'a4']  # oldest first, frontal and broken skipped
    rs = history.riders(entries)
    assert [r['name'] for r in rs] == ['Anna', 'Ben']
    anna = rs[0]
    assert anna['count'] == 4
    assert [(b['name'], b['count']) for b in anna['bikes']] == [('Road', 1), ('Tri', 3)]


def test_timeline_filters_rider_and_bike_and_carries_intervals(sessions):
    entries = history.load_all(str(sessions))
    tri = history.timeline(entries, 'anna', 'tri')
    assert [e['id'] for e in tri] == ['a1', 'a2', 'a3']
    assert tri[0]['intervals']['knee_ext'] == [145.0, 147.0]
    assert 'torso' not in tri[0]['intervals']  # no CI stored, no validation study
    assert len(history.timeline(entries, 'anna')) == 4


def test_study_reports_sem_and_mdc_and_flags_mixed_sets(sessions):
    entries = history.load_all(str(sessions))
    tri = history.timeline(entries, 'anna', 'tri')
    res = history.study(tri)
    knee = res['metrics']['knee_ext']
    assert knee['repeats'] == 3 and knee['sem'] == pytest.approx(0.7637626, rel=1e-5)
    assert knee['mdc95'] == pytest.approx(1.96 * 2 ** 0.5 * knee['sem'])
    assert res['warnings'] == []
    mixed = history.study(history.timeline(entries, 'anna'))
    assert 'several_bikes' in mixed['warnings']
    assert history.study(tri[:1]) == {'metrics': {}, 'warnings': ['too_few']}
    assert 'few_repeats' in history.study(tri[:2])['warnings']


def test_saved_study_belongs_to_its_rider_only(sessions, tmp_path, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(validation, 'VALIDATION_PATH', str(tmp_path / 'none.json'))
    entries = history.load_all(str(sessions))
    tri = history.timeline(entries, 'anna', 'tri')
    root = tmp_path / 'studies'
    history.save_study(history.study(tri), tri, root=str(root))
    back = validation.load_rider('ANNA ', root=str(root))
    assert back['scope'] == 'rider' and back['fits'] == ['a1', 'a2', 'a3']
    assert back['metrics']['knee_ext']['mdc95'] > 0
    assert validation.load_for('Ben', root=str(root)) is None  # nobody else gets Anna's noise
    with pytest.raises(ValueError):
        history.save_study(history.study(entries[:2]), entries[:2], root=str(root))


def test_history_api(sessions, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from src.web import app as web
    monkeypatch.setattr(web, 'SESSIONS_DIR', str(sessions))
    saved = {}
    monkeypatch.setattr(history, 'save_study', lambda result, fits: saved.setdefault('ids', [f['id'] for f in fits]))
    c = TestClient(web.app)
    two_riders = c.post('/api/repeatability', json={'ids': ['a1', 'b1'], 'save': True})
    assert two_riders.status_code == 400 and 'ids' not in saved
    rs = c.get('/api/riders').json()['riders']
    assert rs[0]['name'] == 'Anna'
    fits = c.get('/api/history', params={'rider': 'ANNA', 'bike': 'tri'}).json()['fits']
    assert [f['id'] for f in fits] == ['a1', 'a2', 'a3']
    r = c.post('/api/repeatability', json={'ids': ['a1', 'a2', 'a3'], 'save': True})
    assert r.status_code == 200 and r.json()['saved'] and saved['ids'] == ['a1', 'a2', 'a3']
    assert c.post('/api/repeatability', json={'ids': ['a1', 'nope']}).status_code == 404
    assert c.post('/api/repeatability', json={'ids': ['a1']}).status_code == 400
