import json

import pytest

from scripts import snowrecon_landsale as sales


def test_municipality_only():
    sales.check()
    plots = json.loads((sales.ROOT / "docs/snowrecon_plots.geojson").read_bytes())
    assert all(f["properties"]["deck"] != "landsale" for f in plots["features"])


@pytest.mark.parametrize("change", [
    {"geometry": None}, {"municipality": "小樽市" + chr(0x756a)}, {"area_m2": 29999},
    {"location_basis": "published_map"}, {"blocker": "private text"},
    {"notice": "https://lfb.mof.go.jp/other.pdf"}, {"area_m2": float("nan")},
])
def test_fail_closed(change):
    data = json.loads((sales.ROOT / "data" / sales.NAME).read_bytes())
    data["counts"]["planned_rows"] = 1
    data["leads"] = [dict(municipality="鶴居村", area_m2=178194.81, status="planned",
                          location_basis="municipality", blocker="district_unresolved",
                          notice="https://lfb.mof.go.jp/hokkaido/content/honkyoku/022/kongonyusatsu_kushiro202612.pdf")]
    data["leads"][0].update(change)
    with pytest.raises(ValueError):
        sales.validate(data)
