"""
Measurement lab: how sure is a reading, and how well is its target range supported?

Two questions a fitter (or a clinician) asks before acting on a number:

1. Uncertainty. Is the reading clearly inside or outside the target range, or does its
   uncertainty interval straddle a limit? The interval is the per-fit bootstrap 95 % CI from the
   stroke model, widened to +/-1.96 * SEM when a repeatability study (assets/validation.json)
   shows that re-filming the same rider scatters more than one clip suggests.
2. Evidence. Where does the target range come from? Each range is tagged with the strongest
   source behind it: a published study, a practitioner reference, or an estimate. Sources are
   listed in docs/RESEARCH.md; the ids here are the keys of REFERENCES.
"""
import math

from src.i18n import t

# Evidence levels, strongest first
LEVELS = ('study', 'practitioner', 'estimate')
LEVEL_LABEL = {
    'study': "Published study",
    'practitioner': "Practitioner reference",
    'estimate': "Estimate",
}

REFERENCES = {
    'holmes': {
        'short': "Holmes method, joint-angle averages (PMC9219349)",
        'url': "https://pmc.ncbi.nlm.nih.gov/articles/PMC9219349/", 'level': 'study'},
    'dynamic_offset': {
        'short': "Fonda, Sarabon & Li 2014, J Sports Sci 32:940-6: dynamic vs static knee angle; 2D video "
                 "reads about 2.2° lower than 3D motion capture",
        'url': "https://doi.org/10.1080/02640414.2013.868919", 'level': 'study'},
    'burt': {
        'short': "Burt P. Bike Fit. Bloomsbury, 2014",
        'url': None, 'level': 'practitioner'},
    'bikefitadviser': {
        'short': "Practitioner joint-angle ranges (bikefitadviser.com)",
        'url': "https://www.bikefitadviser.com/blog/not-basic-bike-fit-part-3-bike-fit-joint-angles",
        'level': 'practitioner'},
    'barratt': {
        'short': "Barratt et al. 2016, crank length and hip/knee flexion",
        'url': "https://pmc.ncbi.nlm.nih.gov/articles/PMC5638423/", 'level': 'study'},
    'weir': {
        'short': "Weir 2005, J Strength Cond Res 19:231-40: ICC, SEM and minimal detectable change",
        'url': "https://doi.org/10.1519/15184.1", 'level': 'study'},
}

# Which sources back each side-view target range
METRIC_SOURCES = {
    'knee_ext': ('holmes', 'dynamic_offset'),
    'knee_flex': ('barratt',),
    'hip_closed': ('burt', 'bikefitadviser'),
    'torso': ('bikefitadviser',),
    'shoulder': ('bikefitadviser',),
    'elbow': ('holmes', 'bikefitadviser'),
}

# No published range exists for the knee bend at the top. Barratt et al. only show the direction
# (longer cranks close hip and knee), so the range stays an estimate.
_LEVEL_OVERRIDE = {'knee_flex': 'estimate'}

CERTAINTY_LABEL = {
    'sure_in': "Clearly in range",
    'sure_out': "Clearly outside",
    'uncertain': "Within measurement uncertainty of a limit",
    'unknown': "Uncertainty not available",
}


# The studies describe endurance road positions. A profile whose range differs from this one was
# adapted by practitioners, so its evidence is capped at "practitioner".
STUDY_PROFILE = 'road_endurance'


def evidence_for(metric, profile, reference_range=None):
    """
    {'level', 'refs'} for a metric's target range in a profile dict (from fit_profiles.PROFILES).
    reference_range: the same metric's range in the study profile, to detect adapted ranges.
    """
    if profile.get('estimate'):
        return {'level': 'estimate', 'refs': []}
    refs = list(METRIC_SOURCES.get(metric, ()))
    if not refs:
        return {'level': 'estimate', 'refs': []}
    level = _LEVEL_OVERRIDE.get(metric) or min((REFERENCES[r]['level'] for r in refs), key=LEVELS.index)
    own = (profile.get('ranges') or {}).get(metric)
    if level == 'study' and reference_range is not None and own is not None \
            and tuple(own) != tuple(reference_range):
        level = 'practitioner'
    return {'level': level, 'refs': refs}


def interval(value, detail=None, sem=None):
    """
    95 % uncertainty interval (lo, hi, source) for a reading, or None.
    Uses the bootstrap CI of this fit; a validated SEM widens it if it is larger.
    """
    if value is None or not math.isfinite(value) or value <= 0:
        return None
    ci = (detail or {}).get('ci')
    lo = hi = None
    source = None
    if ci and len(ci) == 2 and all(c is not None and math.isfinite(c) for c in ci):
        lo, hi = min(ci[0], value), max(ci[1], value)
        source = 'bootstrap'
    if sem:
        u = 1.96 * sem
        if lo is None or u > max(value - lo, hi - value):
            lo, hi = value - u, value + u
            source = 'repeatability'
    if lo is None:
        return None
    return lo, hi, source


def certainty(value, rng, iv):
    """'sure_in', 'sure_out', 'uncertain' or 'unknown' for a reading with interval iv vs range rng."""
    if value is None or value <= 0:
        return 'unknown'
    if iv is None:
        return 'unknown'
    lo, hi = rng
    a, b = iv[0], iv[1]
    if lo <= a and b <= hi:
        return 'sure_in'
    if b < lo or a > hi:
        return 'sure_out'
    return 'uncertain'


def assess(res, profile, validation=None, lang='en', reference_ranges=None):
    """
    Per-metric measurement-lab view for a scored side-view result:
    {metric: {value, lo, hi, u, source, certainty, certainty_label, evidence, evidence_label}}
    """
    vmetrics = (validation or {}).get('metrics') or {}
    detail = res.get('metric_detail') or {}
    out = {}
    for k, rng in (res.get('ranges') or {}).items():
        if k not in METRIC_SOURCES:
            continue
        v = (res.get('metrics') or {}).get(k)
        if not v:
            continue
        iv = interval(v, detail.get(k), (vmetrics.get(k) or {}).get('sem'))
        cert = certainty(v, rng, iv)
        ev = evidence_for(k, profile, (reference_ranges or {}).get(k))
        out[k] = {
            'value': v,
            'lo': iv[0] if iv else None, 'hi': iv[1] if iv else None,
            'u': max(v - iv[0], iv[1] - v) if iv else None,
            'source': iv[2] if iv else None,
            'certainty': cert, 'certainty_label': t(lang, CERTAINTY_LABEL[cert]),
            'evidence': ev, 'evidence_label': t(lang, LEVEL_LABEL[ev['level']]),
        }
    return out


def references(lang='en'):
    """Reference list for the UI and the report, in a stable order."""
    return [dict(id=k, short=t(lang, r['short']), url=r['url'], level=r['level'],
                 level_label=t(lang, LEVEL_LABEL[r['level']])) for k, r in REFERENCES.items()]
