"""Fatigue analysis: start vs end of a long clip (engine.analyze_fatigue, befund._fatigue)."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src import befund, engine  # noqa: E402
from src import fit_profiles as fp  # noqa: E402

DEMO = os.path.join(os.path.dirname(__file__), '..', 'assets', 'demo', 'result.json')
EXAMPLE = os.path.join(os.path.dirname(__file__), '..', 'assets', 'examples', 'videos', 'tes2.mp4')


def _window(label, start, torso, torso_ci=0.3, rounding=8.0):
    return {'label': label, 'from_s': start, 'to_s': start + 45, 'cadence_rpm': 85, 'hip_rock_mm': 20,
            'roundness': rounding, 'rounded_share': 0.5, 'grade': 'good',
            'metrics': {'knee_ext': 146.0, 'torso': torso}, 'ci': {'knee_ext': [145.5, 146.5],
                                                                   'torso': [torso - torso_ci, torso + torso_ci]}}


def test_changes_are_judged_against_noise():
    res = {'fatigue': {'clip_s': 300, 'windows': [_window('start', 0, 18.0), _window('end', 254, 15.0, rounding=10.0)]}}
    f = befund._fatigue(res, None, fp.localized('en'), 'en')
    rows = {r['key']: r for r in f['rows']}
    assert rows['torso']['real'] and rows['torso']['delta'] == pytest.approx(-3.0)
    assert rows['knee_ext']['real'] is False
    assert f['start'] == {'from': '0:00', 'to': '0:45'} and f['end']['from'] == '4:14' and f['clip'] == '5:00'
    assert any('Torso' in x for x in f['assessment']) and any('rounds more' in x for x in f['assessment'])
    # a rider's MDC larger than the change turns it into noise
    study = {'metrics': {'torso': {'mdc95': 4.0}}}
    assert {r['key']: r for r in befund._fatigue(res, study, fp.localized('en'), 'en')['rows']}['torso']['real'] is False


def test_holding_position_and_no_fatigue_data():
    res = {'fatigue': {'clip_s': 200, 'windows': [_window('start', 0, 18.0), _window('end', 150, 18.1)]}}
    f = befund._fatigue(res, None, fp.localized('de'), 'de')
    assert f['assessment'] == ["Die Position hält: Kein Winkel ändert sich vom Anfang zum Ende des Clips über das "
                               "Messrauschen hinaus."]
    assert befund._fatigue({}, None, fp.localized('en'), 'en') is None


def test_report_carries_the_fatigue_section():
    with open(DEMO, encoding='utf-8') as fh:
        res = json.load(fh)
    res['fatigue'] = {'clip_s': 300, 'windows': [_window('start', 0, 18.0), _window('end', 254, 14.0)]}
    out = engine.score_result(res, 'tri_tt', lang='de')
    assert out['befund']['fatigue']['rows']
    assert any(r['label'] == 'Ermüdungsvergleich' for r in out['befund']['method']['rows'])


def test_short_clip_is_refused_with_a_clear_message():
    with pytest.raises(engine.AnalysisError, match='mindestens 2 Minuten'):
        engine.analyze_fatigue(EXAMPLE, lang='de')
