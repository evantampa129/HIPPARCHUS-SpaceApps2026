"""Public historical geometry and synthetic catalogue checks. No target selection."""
import hashlib
from public_docs import section
import itertools
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend/scripts'))
from control_windows import candidates, prior_positions, require_coverage
from select_control_stars import CELLS, cell_of


def sep(a, b):
    x, y = map(math.radians, [a['dec'], b['dec']])
    return math.degrees(math.acos(math.sin(x)*math.sin(y) + math.cos(x)*math.cos(y)*math.cos(math.radians(a['ra']-b['ra']))))


def test_extent_and_exclusions():
    stars = json.loads((ROOT/'submission/control_stars/targets.json').read_text())['stars']
    assert len(stars) == 24 and {cell_of(x['ra'], x['dec']) for x in stars} == {4}
    assert max(sep(a,b) for a,b in itertools.combinations(stars,2)) == pytest.approx(1.12515, abs=.00001)
    details = (ROOT/'README.md').read_text()
    assert 'one 1.1° patch' in details and 'stars are spread over the sky' not in details
    path = ROOT/'submission/blind_test_round2/targets.json'
    assert hashlib.sha256(path.read_bytes()).hexdigest() == '6e31cde5f270d2316dea4953a674fa64608715ad9a61acc4dec4e56287e1aa49'
    c = next(r for r in json.loads(path.read_text())['targets'] if r['gaia_source_id']==24434069751936)
    assert sorted(round(sep(c,r),3) for r in stars if sep(c,r)<.15) == [.119,.148]


def test_catalogue_windows():
    calls = []
    def fetch(sql):
        calls.append(sql)
        assert 'g.phot_rp_mean_mag BETWEEN 12.5 AND 13.5' in sql
        lo, hi = map(int, sql.split()[:2])
        return (list(range(4000)) if hi-lo>1 else [lo]), 'sha'
    for cell in CELLS:
        assert list(candidates(lambda lo,hi:f'{lo} {hi}',fetch,cell,(12.5,13.5),[],hi=2)) == [0,1]
    assert len(set(calls)) == 36


def test_history_and_coverage(tmp_path):
    for i, folder in enumerate(['control_stars','blind_test','blind_test_round2']):
        d = tmp_path/'submission'/folder
        d.mkdir(parents=True)
        (d/'targets.json').write_text(json.dumps({'targets' if i else 'stars':[dict(gaia_source_id=10+i,ra=i,dec=1)]}))
    assert list(prior_positions(tmp_path)) == [(0,1),(1,1),(2,1)]
    path = tmp_path/'failed.json'
    require_coverage(range(5),path)
    assert not path.exists()
    with pytest.raises(ValueError):
        require_coverage([1,1,1,1,2],path)
    assert json.loads(path.read_text())['cells']==[1,2]


def test_floor_limits():
    from hipparchus.calibration_floor import significance_with_floor, estimate
    data = json.loads((ROOT/'submission/evidence/calibration_floor.json').read_text())
    rows = data['ratios']
    precise = min(rows, key=lambda x:x['sigma_stat'])
    assert (round(precise['ratio'],3),round(precise['sigma_stat'],3)) == (.974,.012)
    low, high = estimate([r for r in rows if r != precise])['interval_68']
    assert (low,round(100*high,1)) == (0,10.3)
    assert [round(significance_with_floor(r,0,1,data['upper_95']),1) for r in (1.8,1/1.8)] == [4.4,-8.0]


def test_container_versions():
    import re
    workflow = (ROOT/'.github/workflows/verify.yml').read_text()
    versions = set(re.findall(r'node-version: "(\d+)"',workflow))
    assert versions == {'22'}
    for path in (ROOT/'deploy').glob('Dockerfile*'):
        for image in re.findall(r'^FROM (\S+)',path.read_text(),re.M):
            assert re.search(r'@sha256:[0-9a-f]{64}$',image)
            if image.startswith('node:'):
                assert image.split(':')[1].split('-')[0] in versions


def test_status_and_anchors():
    import re
    pinned = ROOT / 'submission/preregistrations/BLIND_TEST_ROUND2_PREREGISTRATION.txt'
    assert hashlib.sha256(pinned.read_bytes()).hexdigest() == 'c44c7888051156d02ca945cdc825ebdbd4210b16b74de241f46f614ac533b742'
    texts = [(ROOT/n).read_text() for n in ['CHANGELOG.txt','docs/ROUND2_PLAN_FOR_EXPERTS.txt','submission/preregistrations/PREREGISTRATION_BLIND_TEST_FINAL.txt']]
    for text in [*texts, section('limitations')]:
        assert re.search(r'BLIND_TEST_STATUS\.(md|txt)', text)
        assert not re.search(r'no draw has been made|nothing has been drawn', text, re.I)
    assert 'drawn once' in (ROOT/'README.md').read_text()
    html = (ROOT/'docs/index.html').read_text()
    assert "name='description'" in html and '{REPO}' not in html
    assert 'HIPPARCHUS-SpaceApps2026#how-hipparchus' not in html
    fragments = re.findall(r'/blob/main/docs/DETAILS.md#(how-hipparchus[-a-z]+)',html)
    assert len(fragments) >= 3
    titles = re.findall(r'^#+ (.+)$',(ROOT/'docs/DETAILS.md').read_text(),re.M)
    anchors = {re.sub(r'[^a-z0-9 -]', '', title.lower()).replace(' ', '-') for title in titles}
    assert set(fragments) <= anchors


def test_film_pair_and_text():
    import csv
    scene = (ROOT/'video/remotion/src/scenes.tsx').read_text()
    assert '0.763 µm' in scene and '0.770 µm' in scene
    source = (ROOT/'video/remotion/src/captions.ts').read_text()
    assert 'These wavelengths are close enough to compare.' in source
    with (ROOT/'submission/evidence/refused_pairs.csv').open() as f:
        assert not any(row['target']=='rw_aur' and 'wavelength_mismatch' in row['reason_codes']
                       and round(float(row['wavelength_a_um']),3)==.763
                       and round(float(row['wavelength_b_um']),3)==.770 for row in csv.DictReader(f))
