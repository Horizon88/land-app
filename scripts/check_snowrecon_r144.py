"""Run 144 offline controls and optional full source replay."""

import argparse, json, math
from pathlib import Path
from statistics import median
import snowrecon_inputs as inp
from snowrecon_stale import changes
from check_snowrecon_privacy import check_r144


def check():
    check_r144()
    assert changes(inp.R144) == []
    obj = json.loads(Path(inp.R144).read_bytes())
    old = json.loads(Path(inp.OTARU_R143).read_bytes())
    s = old["snow"]["sites"][obj["otaru"]]
    assert (
        s["difference"]["median"] == 232.2932451040333
        and s["matched_lapse"]["median"] == 136.39093975702414
    )
    a = obj["snow"]
    assert len(a["stations"]) == 11 and len(a["covered"]) <= 11
    errors = []
    for f in a["scenes"]:
        assert f["id"] and set(f["assets"]) == {"scl", "green", "swir16"}
        for asset in f["assets"].values():
            assert len(asset["sha256"]) == 64 and len(asset["ranges"]) >= 2
        assert all(0 <= snow <= n for n, snow in f["obs"].values())
    for k, v in a["points"].items():
        assert len(v["melt"]) == 8
        preds = []
        for y, b in v["melt"].items():
            if "held_out_error_cm" in b:
                errors.append(b["held_out_error_cm"])
            if "prediction" in b:
                intercept, slope = a["models"][y]["model"]
                assert b["prediction"] == intercept + slope * b["day"]
                preds.append(b["prediction"])
        if "/" in k:
            assert (
                v["summary"]["n"] == len(preds) and v["verdict"] == "methods disagree"
            )
            if preds:
                assert v["summary"]["median"] == median(preds)
    assert len(errors) == a["n"] and math.isclose(sum(errors) / len(errors), a["bias"])
    assert math.isclose(math.sqrt(sum(e * e for e in errors) / len(errors)), a["rmse"])
    assert len(obj["screen"]) == 24
    assert obj["regions"]["01409"]["rows"][0]["data"]["id"] == next(
        x["id"] for x in obj["screen"] if not x["stops"]
    )
    for code, g in obj["regions"].items():
        assert len(g["rows"]) == (6 if code == "01233" else 1)
        assert not g["terrain"]["edge"]
        for row in g["rows"]:
            x = row["data"]
            key = x["id"]
            assert x == next(t for t in old["backup"]["rows"] if t["id"] == key)
            assert row["outcome"] == "Open (methods disagree)"
            assert len(x["travel"]) == 7 and len(x["lots"]) <= 5
            assert all(
                g["parcels"][i]["kind"] == "clearable"
                and not old["backup"]["lots"][i]["zones"]["hoan"]
                for i in x["lots"]
            )
            assert set(row["contacts"]) == set(x["ring"])
            for i, q in row["contacts"].items():
                assert math.isclose(q["gap_m"], x["ring"][i]["gap_m"], abs_tol=1e-6)
                if q["gap_m"] <= 5:
                    assert i in g["parcels"] and q["roles"]
                else:
                    assert q["reason"] == "not adjoining"
                assert (i in row["strips"]) == (0 < q["gap_m"] <= 5)
            assert (
                row["access"]["match_m"] <= 10 and row["margin"] == 1000 - x["road_m"]
            )
            assert all(v["winter"] == "unknown" for v in row["access"]["legs"])
            for seg in g["terrain"]["segments"][key].values():
                assert (
                    seg["release_m2"] == 9 * len(seg["cells"])
                    and not seg["void_contact"]
                )
                assert seg["longest_m"] == max(seg["lengths"], default=None)
            if key.startswith("0dbbaa5f22b6"):
                h = x["history"][x["selected"]]
                assert (
                    h["depth"],
                    h["median"],
                    x["lift"]["length_m"],
                    x["lift"]["gain_m"],
                    x["road_m"],
                    x["return_exposure"],
                    x["lift_exposure"],
                ) == (
                    171.23581359169881,
                    181.82106108926004,
                    320.0,
                    139.08389134122882,
                    980.3310139085881,
                    1881,
                    1620,
                )
            if key.startswith("142aa46bd546"):
                assert (
                    round(x["lift"]["length_m"], 2),
                    round(x["lift"]["gain_m"], 2),
                ) == (322.82, 136.31)
    return obj


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", action="store_true")
    args = parser.parse_args()
    d = check()
    if args.sources:
        from snowrecon_r144 import build

        d.pop("_inputs")
        assert json.loads(json.dumps(build())) == d
    print("Run 144 · snow controls, routes, neighbours, terrain and survey holds OK")
