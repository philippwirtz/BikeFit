"""Setup log per rider and bike (src/setups.py) and its API."""
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src import setups  # noqa: E402


def _fit(fid, created, knee, ci=1.0):
    return {'id': fid, 'created': created, 'mode': 'video', 'metrics': {'knee_ext': knee},
            'intervals': {'knee_ext': [knee - ci, knee + ci]}}


def test_entries_are_validated_with_readable_messages():
    with pytest.raises(setups.SetupError, match="YYYY-MM-DD"):
        setups.clean_entry({'date': '1.11.2026', 'values': {'saddle_height_mm': 740}})
    with pytest.raises(setups.SetupError, match="between 550 and 950 mm"):
        setups.clean_entry({'date': '2026-11-01', 'values': {'saddle_height_mm': 74}})
    with pytest.raises(setups.SetupError, match="Sattelhöhe"):
        setups.clean_entry({'date': '2026-11-01', 'values': {'saddle_height_mm': 'hoch'}}, lang='de')
    with pytest.raises(setups.SetupError, match="at least one value"):
        setups.clean_entry({'date': '2026-11-01', 'values': {}})
    e = setups.clean_entry({'date': '2026-11-01', 'values': {'saddle_height_mm': '741', 'stem_length_mm': ''},
                            'note': ' new saddle '})
    assert e == {'date': '2026-11-01', 'values': {'saddle_height_mm': 741.0}, 'cleats': '', 'note': 'new saddle'}


def test_store_add_delete_and_changes(tmp_path):
    root = str(tmp_path)
    a = setups.add('Philipp', 'TT', {'date': '2026-10-01', 'values': {'saddle_height_mm': 740, 'crank_mm': 172.5}}, root)
    setups.add('Philipp', 'TT', {'date': '2026-10-20', 'values': {'saddle_height_mm': 744, 'cleats': 'moved 2 mm back'}}, root)
    setups.add('philipp ', 'tt', {'date': '2026-10-10', 'values': {'spacer_mm': 10}}, root)  # same file, sorted by date
    data = setups.load('Philipp', 'TT', root)
    assert [e['date'] for e in data['entries']] == ['2026-10-01', '2026-10-10', '2026-10-20']
    rows = setups.changes(data['entries'])
    assert rows[0]['changes'] == [] and rows[0]['first']
    assert rows[1]['changes'] == [{'field': 'spacer_mm', 'from': None, 'to': 10.0, 'delta': None}]
    third = {c['field']: c for c in rows[2]['changes']}
    assert third['saddle_height_mm']['delta'] == pytest.approx(4)
    assert third['cleats']['to'] == 'moved 2 mm back'
    assert rows[2]['state'] == {'saddle_height_mm': 744.0, 'crank_mm': 172.5, 'spacer_mm': 10.0}
    assert setups.setup_on(data['entries'], '2026-10-15T08:00:00')['spacer_mm'] == 10
    assert setups.setup_on(data['entries'], '2026-09-01') is None
    assert setups.delete('Philipp', 'TT', a['id'], root) and not setups.delete('Philipp', 'TT', a['id'], root)
    assert setups.load('Philipp', 'Road', root)['entries'] == []


def test_timeline_links_each_change_to_the_fits_around_it():
    entries = setups.changes([
        {'id': '1', 'date': '2026-10-01', 'values': {'saddle_height_mm': 740}},
        {'id': '2', 'date': '2026-10-20', 'values': {'saddle_height_mm': 746}},
    ])
    fits = [_fit('f1', '2026-10-05T10:00:00', 145.0), _fit('f2', '2026-10-12T10:00:00', 145.4),
            _fit('f3', '2026-10-21T10:00:00', 149.0, ci=0.5)]
    rows = setups.timeline(entries, fits)
    assert rows[0]['fits'] == ['f1', 'f2'] and rows[0]['effect'] is None
    eff = rows[1]['effect']
    assert eff['before'] == 'f2' and eff['after'] == 'f3'
    knee = eff['metrics']['knee_ext']
    assert knee['delta'] == pytest.approx(3.6) and knee['real'] and knee['source'] == 'ci'
    # with the rider's study the MDC decides
    rows = setups.timeline(entries, fits, {'metrics': {'knee_ext': {'mdc95': 4.0}}})
    assert rows[1]['effect']['metrics']['knee_ext']['real'] is False


def test_setup_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from src.web import app as web
    monkeypatch.setattr(setups, 'SETUPS_DIR', str(tmp_path / 'setups'))
    monkeypatch.setattr(web, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    c = TestClient(web.app)
    r = c.post('/api/setups', json={'rider': 'Anna', 'bike': 'Road', 'date': '2026-11-01',
                                    'values': {'saddle_height_mm': 720}, 'note': 'start'})
    assert r.status_code == 200
    bad = c.post('/api/setups', json={'rider': 'Anna', 'bike': 'Road', 'date': '2026-11-02',
                                      'values': {'saddle_height_mm': 20}, 'lang': 'de'})
    assert bad.status_code == 400 and 'Sattelhöhe' in bad.json()['detail']
    got = c.get('/api/setups', params={'rider': 'Anna', 'bike': 'Road', 'lang': 'de'}).json()
    assert len(got['entries']) == 1 and got['fields']['stem_length_mm']['label'] == 'Vorbaulänge'
    assert c.delete(f"/api/setups/{r.json()['id']}", params={'rider': 'Anna', 'bike': 'Road'}).status_code == 200
    assert c.delete('/api/setups/nope', params={'rider': 'Anna', 'bike': 'Road'}).status_code == 404
