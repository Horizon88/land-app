import json

from scripts import snowrecon_access as a
from scripts.check_snowrecon_access import check


def test_access_table():
    check()
    data = json.loads((a.DOC / "snowrecon_access.json").read_bytes())
    row = data["plots"]["MT-4794AFC2C63919B1"]
    points = [data["points"][i] for i in row[::2]]
    assert [p[0] for p in points[:6]] == [
        "US-4073",
        "K6S0",
        "KLVM",
        "KBZN",
        "KBIL",
        "KBOI",
    ]
    assert points[0][2:5] == ["unknown", 0, ""]
    assert points[1][2:5] == ["public", 5285, "ASPH"]
    assert points[2][2:5] == ["public", 5701, "ASPH"]
    assert row[1::2] == [177, 270, 303, 711, 1349, 5402, 269, 275, 379, 674, 1343]
    assert points[6][:3] == ["Clyde Park town, MT", 348, 2025]
    assert "CTS" in a.HUBS and len(a.HUBS) == 28
    assert "HB-032" in data["variants"]


def test_centroid_and_ellipsoid():
    report = json.loads(
        (a.DOC / "snowrecon_us/sweetgrass/sweetgrass.json").read_bytes()
    )
    center = a.origin(report["card"]["geometry"])
    assert tuple(round(x, 5) for x in center) == (-110.26870, 45.94129)
    data = json.loads((a.DOC / "snowrecon_access.json").read_bytes())
    row = data["plots"][report["card"]["snowrecon_id"]]
    for index, tenths in zip(row[::2], row[1::2]):
        assert round(a.distance(center, data["points"][index][-2:]) * 10) == tenths


def test_nearest_reranks_close_candidates_on_ellipsoid():
    records = [((0, 1), None), ((0.999, 0), None), ((2, 1), None)]
    assert a.nearest(records)((0, 0), 1)[0][1] == 0
