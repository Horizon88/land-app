"""Offline fixtures for resort discovery and the browser's actual ordering function."""
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import numpy as np
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_scan as scan


def test_area_clips_at_polygon_edge_and_excludes_listed():
    def town(name, x):
        return dict(properties=dict(N03_002="後志総合振興局", N03_004=name),
                    geometry=sh.geometry.mapping(sh.box(x, 43, x+.02, 43.01)))

    config = scan.REGIONS["resort_belt"]
    areas, excluded = scan.search_area(config, {"niseko": sh.box(140, 43, 140.1, 43.1)},
                                       [town("仁木町", 140.4), town("岩内町", 140.2),
                                        town("倶知安町", 140.2), town("遠方", 140.5)])
    assert list(areas) == ["仁木町"]
    assert 140.4 < areas["仁木町"].bounds[2] < 140.42
    assert set(excluded) == {"倶知安町", "岩内町"}


def test_connected_return_and_drop():
    z = np.tile(np.arange(60, dtype=float)*3.6, (4, 1))
    inside = np.ones_like(z, bool)
    assert len(list(scan.find_pods(z, inside, 10, lambda xy: xy))) == 1
    inside[:, 30] = False
    assert not list(scan.find_pods(z, inside, 10, lambda xy: xy))


def test_only_explicit_clear_and_unlisted():
    for value in (False, None, "unverified", 1, True):
        assert scan.qualified(dict(base_clear=value, doyu_basis="municipality-absent")) is (value is True)
    assert not scan.qualified(None)
    assert not scan.qualified(dict(base_clear=True, doyu_basis="polygon"))


def test_kiroro_must_be_unique_and_pinned():
    ref = ("way", 1081650641)
    assert scan.resorts.kiroro([ref]) == ref
    for matches in ([], [("way", 2)], [ref, ("relation", 2)]):
        assert scan.resorts.kiroro(matches) is None


def test_ids_by_top_mesh_then_area():
    rows = [dict(run=[[x, 43]], area_m2=a) for x, a in [(141, 100), (140, 200), (140, 100)]]
    expected = {"RB-001": rows[2], "RB-002": rows[1], "RB-003": rows[0]}
    assert scan.assign_ids(rows, "RB") == scan.assign_ids(reversed(rows), "RB") == expected


def test_planner_order():
    html = (ROOT / "docs/index.html").read_text()
    order = html[html.index("function plannerOrder("):html.index("function snowDeck(")]
    js = """
    const snowFacts=r=>r, verifiedChecks=[[0,0,r=>r.pass]];
    const rows=[[false,true,1,500],[true,false,1,300],[true,true,9,200],
                [true,true,9,400],[true,true,2,200],[true,null,null,999]];
    const result=plannerOrder(rows.map(([pass,jp_view,resort_km,drop],id)=>({pass,jp_view,resort_km,drop,id})));
    console.log(JSON.stringify(result.map(r=>r.id)));
    """
    assert json.loads(subprocess.check_output(["node", "-e", order+js])) == [4, 3, 2, 1, 5, 0]
