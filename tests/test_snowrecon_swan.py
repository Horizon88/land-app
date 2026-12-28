import json
from pathlib import Path
from itertools import combinations

from shapely.geometry import box

import snowrecon_swan as scan


def test_windows():
    inventory = json.loads(Path(__file__).with_name("swan_windows.json").read_text())
    assert set("151 152 163 165 170 172 185 186 184 164 162 167 173 183 bear-river or-central-cascades".split()) <= set(inventory)
    windows = [box(*scan.mt.bounds(*center)) for center in scan.WINDOWS.values()]
    for a,b in combinations(windows, 2):
        assert a.intersection(b).area == 0
    for ref, source in inventory.items():
        assert source["windows"]
        for name, bounds in source["windows"].items():
            assert all(not w.intersection(box(*bounds)).area for w in windows), (ref,name)


def test_reference_fits():
    table = json.loads((scan.OUT / "fits.json").read_text())
    for name, expected in [("swan", (7, 0.83, 1654, 66)), ("big-belt", (7, 0.82, 2077, 46))]:
        r = table[name]
        assert (r["n"], round(r["r2"], 2), round(r["floor_m"]), round(r["se_m"])) == expected
