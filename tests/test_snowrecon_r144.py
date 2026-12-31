import sys
from pathlib import Path
from statistics import mean
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_r144 as verify


@pytest.fixture(scope="module")
def dossier():
    return verify.check()


def test_held_out_predictions(dossier):
    s = dossier["snow"]
    n = 0
    for year, model in s["models"].items():
        for omit in model["train"]:
            train = [s["points"][i] for i in model["train"] if i != omit]
            days = [v["melt"][year]["day"] for v in train]
            depths = [v["years"][year] for v in train]
            v = s["points"][omit]
            held = v["melt"][year]
            if len(set(days)) < 2:
                assert "held_out_error_cm" not in held
                continue
            mx, my = mean(days), mean(depths)
            slope = sum((x - mx) * (y - my) for x, y in zip(days, depths)) / sum(
                (x - mx) ** 2 for x in days
            )
            assert held["held_out_error_cm"] == pytest.approx(
                my + slope * (held["day"] - mx) - v["years"][year]
            )
            n += 1
    assert n == 55
    assert s["rmse"] == pytest.approx(31.29412850020249)


def test_no_inferred_ground(dossier):
    s = dossier["snow"]
    for k, p in s["points"].items():
        for y, b in p["melt"].items():
            rows = [
                (f["day"], f["obs"][k])
                for f in s["scenes"]
                if k in f["obs"] and f["day"].startswith(y)
            ]
            snow = [day for day, (n, m) in rows if n and 2 * m >= n]
            dry = [
                day
                for day, (n, m) in rows
                if n and 2 * m < n and snow and day > max(snow)
            ]
            if not dry:
                assert "reason" in b
            else:
                assert (max(snow), min(dry)) == (b["last"], b["ground"])


def test_tie_break_and_comparator(dossier):
    rows = dossier["regions"]["01233"]["rows"]
    assert len(rows) == 6 and not any(q["questions"] for q in rows)
    assert [x["margin"] for x in rows] == sorted(
        (x["margin"] for x in rows), reverse=True
    )
    assert rows[0]["data"]["id"].startswith("ef95f25d")
    assert rows[3]["margin"] == pytest.approx(19.6689860914119)
    assert all(v["delta"][1] >= 0 for v in rows)


def test_aka_extra_review(dossier):
    a = dossier["regions"]["01409"]["rows"][0]
    assert len(a["strips"]) == 3
    assert all(
        v["intervening"] and v["status"] == "other" for v in a["strips"].values()
    )
    assert len([v for v in a["resorts"] if v[0] <= 15000]) == 4
    for v in dossier["screen"][:5]:
        assert 0 < v["short"][0] <= 5
        assert v["id"] + "/base" in dossier["snow"]["points"]


def test_capture_classes(dossier):
    rows = {i: v for t in dossier["day1"]["tiles"] for i, v in t["rows"].items()}
    assert set(rows) == {
        k for k in dossier["snow"]["points"] if "/" not in k or k.endswith("/base")
    }
    for r in rows.values():
        assert (
            r["lower_cm"] == {(0, 65, 255): 20, (250, 245, 0): 50}[tuple(r["rgba"][:3])]
        )
