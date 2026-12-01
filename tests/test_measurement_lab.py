"""Measurement lab: uncertainty-aware verdicts, evidence levels and the structured finding report."""
import json
import os
import string
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src import befund, engine, evidence  # noqa: E402
from src import fit_profiles as fp  # noqa: E402
from src.locale_de import DE  # noqa: E402

DEMO = os.path.join(os.path.dirname(__file__), '..', 'assets', 'demo', 'result.json')


@pytest.mark.parametrize('iv, expected', [
    ((142.0, 148.0, 'bootstrap'), 'sure_in'),
    ((151.0, 155.0, 'bootstrap'), 'sure_out'),
    ((135.0, 139.0, 'bootstrap'), 'sure_out'),
    ((148.0, 152.0, 'bootstrap'), 'uncertain'),
    (None, 'unknown'),
])
def test_certainty_compares_the_whole_interval_with_the_range(iv, expected):
    value = (iv[0] + iv[1]) / 2 if iv else 145.0
    assert evidence.certainty(value, (140, 150), iv) == expected


def test_interval_uses_bootstrap_ci_and_widens_to_validated_sem():
    det = {'ci': [148.0, 150.0]}
    assert evidence.interval(149.0, det) == (148.0, 150.0, 'bootstrap')
    lo, hi, src = evidence.interval(149.0, det, sem=2.0)
    assert src == 'repeatability' and hi - 149.0 == pytest.approx(3.92)
    # a small SEM does not shrink a wider bootstrap interval
    assert evidence.interval(149.0, det, sem=0.1)[2] == 'bootstrap'
    assert evidence.interval(149.0, None) is None
    assert evidence.interval(None, det) is None


def test_evidence_levels_follow_the_sources_and_the_profile():
    road = fp.PROFILES['road_endurance']
    ref = road['ranges']
    assert evidence.evidence_for('knee_ext', road, ref['knee_ext'])['level'] == 'study'
    assert evidence.evidence_for('torso', road, ref['torso'])['level'] == 'practitioner'
    assert evidence.evidence_for('knee_flex', road, ref['knee_flex'])['level'] == 'estimate'
    # the TT elbow range differs from the studied road range, so it is a practitioner adaptation
    tt = fp.PROFILES['tri_tt']
    assert tt['ranges']['elbow'] != ref['elbow']
    assert evidence.evidence_for('elbow', tt, ref['elbow'])['level'] == 'practitioner'
    city = next(p for p in fp.PROFILES.values() if p.get('estimate'))
    assert evidence.evidence_for('knee_ext', city, ref['knee_ext']) == {'level': 'estimate', 'refs': []}
    for refs in evidence.METRIC_SOURCES.values():
        assert all(r in evidence.REFERENCES for r in refs)


def _demo():
    with open(DEMO, encoding='utf-8') as f:
        return json.load(f)


def test_scored_fit_carries_a_finding_report_with_numbered_references():
    res = engine.score_result(_demo(), 'road_endurance')
    b = res['befund']
    assert set(b) >= {'question', 'method', 'findings', 'assessment', 'plan', 'followup', 'references'}
    assert [r['n'] for r in b['references']] == list(range(1, len(b['references']) + 1))
    used = {n for f in b['findings'] for n in f['refs']}
    assert used <= {r['n'] for r in b['references']}
    for f in b['findings']:
        assert f['certainty'] in evidence.CERTAINTY_LABEL
        assert f['interval'][0] <= f['value'] <= f['interval'][1]
    assert b['assessment'] and b['followup']


def test_validation_study_changes_uncertainty_and_follow_up(monkeypatch):
    study = {'metrics': {k: {'sem': 3.0, 'mdc95': 8.3} for k in ('knee_ext', 'elbow')}}
    monkeypatch.setattr(engine.validation, 'load_for', lambda name: dict(study, scope='rider'))
    b = engine.score_result(_demo(), 'road_endurance')['befund']
    knee = next(f for f in b['findings'] if f['key'] == 'knee_ext')
    assert knee['u'] == pytest.approx(1.96 * 3.0)
    assert '8.3' in b['followup'][0]
    assert any(r['id'] == 'weir' for r in b['references'])


def test_other_modes_have_no_finding_report():
    assert befund.build({'mode': 'frontal', 'profile': 'road_endurance'}) is None


def test_every_lab_text_has_a_german_translation(monkeypatch):
    seen = []
    for mod in (evidence, befund):
        original = mod.t
        monkeypatch.setattr(mod, 't', lambda lang, text, _o=original, **kw: seen.append(text) or _o(lang, text, **kw))
    res = _demo()
    res['quality']['grade'] = 'poor'
    res['quality']['filter'] = {'method': 'butterworth', 'cutoff_hz': 7.2, 'floor_hz': 6.8}
    other = _demo()
    other['quality']['filter'] = {'method': 'savgol', 'cutoff_hz': None, 'floor_hz': None}
    engine.score_result(other, 'road_race', lang='de')
    res['rider'] = {'pains': ['knee_front']}
    engine.score_result(res, 'tri_tt', lang='de')
    engine.score_result(_demo(), 'city', lang='de')
    with pytest.MonkeyPatch.context() as m:
        for scope in ('rider', 'method'):
            m.setattr(engine.validation, 'load_for',
                      lambda name, s=scope: {'scope': s, 'metrics': {'knee_ext': {'sem': 3.0, 'mdc95': 8.3}}})
            engine.score_result(_demo(), 'road_endurance', lang='de')
    texts = set(seen) | {r['short'] for r in evidence.REFERENCES.values()} | set(evidence.LEVEL_LABEL.values()) \
        | set(evidence.CERTAINTY_LABEL.values())
    missing = sorted(x for x in texts if x not in DE)
    assert not missing, missing
    names = lambda s: {f[1] for f in string.Formatter().parse(s) if f[1]}  # noqa: E731
    assert all(names(x) == names(DE[x]) for x in texts)


def test_summary_verdict_follows_certainty_not_score():
    b = engine.score_result(_demo(), 'tri_tt')['befund']
    sm = b['summary']
    assert sm['total'] == len(b['findings'])
    assert sm['sure_in'] + sm['sure_out'] + sm['uncertain'] + sm['unknown'] == sm['total']
    if sm['sure_out']:
        assert sm['verdict'] == 'adjust'
    findings = [dict(f, certainty='sure_in') for f in b['findings']]
    assert befund._summary(findings, 'en')['verdict'] == 'ok'
    findings[0]['certainty'] = 'uncertain'
    assert befund._summary(findings, 'en')['verdict'] == 'retest'
    assert befund._summary([], 'en')['verdict'] == 'none'
    for f in findings:
        f['certainty'] = 'unknown'
    assert befund._summary(findings, 'de')['text'] == "Einzelfoto: Messwerte ohne Messunsicherheit"


def test_without_any_study_the_fit_uses_its_own_interval_and_no_correction(monkeypatch):
    monkeypatch.setattr(engine.validation, 'load_for', lambda name: None)
    raw = _demo()
    res = engine.score_result(json.loads(json.dumps(raw)), 'road_endurance')
    assert res['study'] is None
    knee = next(f for f in res['befund']['findings'] if f['key'] == 'knee_ext')
    assert knee['value'] == raw['metrics']['knee_ext']  # no offset applied
    assert knee['interval'][0] <= raw['metric_detail']['knee_ext']['ci'][0] + 1e-9


def test_legacy_single_rider_file_is_not_a_method_study(tmp_path, monkeypatch):
    from src import validation
    path = tmp_path / 'validation.json'
    path.write_text(json.dumps({'source': 'app', 'metrics': {'knee_ext': {'sem': 2, 'mdc95': 5.5}}}), encoding='utf-8')
    assert validation.load(str(path)) is None
    path.write_text(json.dumps({'metrics': {'knee_ext': {'sem': 2, 'mdc95': 5.5}}}), encoding='utf-8')
    assert validation.load(str(path))['scope'] == 'method'
