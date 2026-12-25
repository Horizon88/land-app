import numpy as np
from shapely.geometry import box
from scripts.snowrecon_tbar import record, search


def plane(along, across=0):
    return lambda xy: xy @ np.tan(np.radians([along, across]))


def test_uniform_lift_and_access_tie():
    metrics, ends, _ = search(box(0, 0, 1000, 1000), plane(15), [10, 10])
    assert 920 <= metrics["tbar_len_m"] <= 1000
    assert metrics["tbar_cross_deg"] == 0
    assert metrics["tbar_avg_deg"] == 15
    assert metrics["tbar_access_m"] < 50
    assert ends[1, 0] > ends[0, 0]


def test_steep_and_cross_tilt():
    assert search(box(0, 0, 1000, 1000), plane(35)) is None
    # A wide square allows a rotated fall line. Constrain travel to this corridor.
    lot = box(0, 0, 1000, 50)
    assert search(lot, plane(15))
    assert search(lot, plane(15, 12)) is None


def test_concave_and_narrow_lots():
    lot = box(0, 0, 280, 60).union(box(0, 0, 60, 280))
    assert search(lot.envelope, plane(15, -15))
    assert search(lot, plane(15, -15)) is None
    assert search(box(0, 0, 1000, 19), plane(15)) is None


def test_model_comparison():
    assert record(True, False)["tbar_agree"] is False
    assert record(False, False)["tbar_agree"] is True
    assert record(None, True)["tbar_agree"] is None
    assert record(True, None)["tbar_agree"] is None


def test_local_cliff_and_reversal():
    lot = box(0, 0, 520, 40)
    # All eligible lines must cross the step. Their average grades alone pass.
    assert search(lot, plane(15))
    for step in (22, -22):
        def stepped(xy):
            return plane(15)(xy) + step * (xy[..., 0] >= 260)
        assert search(lot, stepped) is None


def test_published_model_flags():
    import json
    from scripts.snowrecon_tbar import DOCS, models
    rows = json.loads((DOCS / "snowrecon_tbar.json").read_bytes())
    rows.pop("_inputs")
    expected = models()
    assert {pid: row["tbar_model"] for pid, row in rows.items()
            if row["tbar_model"] is not None} == expected
