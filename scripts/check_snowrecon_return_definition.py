"""Offline reconciliation for Run 135. No downloads or implicit policy changes."""

import csv, json, math
from collections import Counter, defaultdict
import numpy as np
import snowrecon_return_definition as r
from snowrecon_stale import changes


def calibration(c):
    table = {k: Counter(positive=0, negative=0) for k in c["table"]}
    source = r.read("return_scale")
    assert len(c["samples"]) == 78 and len(c["relief_controls"]) == 26
    for row, old in zip(c["samples"], source["samples"]):
        assert (row["way"], row["dem"], row["group"]) == (
            old["way"],
            old["dem"],
            old["group"],
        )
        assert abs(row["scores"]["D0"][0] - old["m0"]["median"]) < 1e-6
        group = "positive" if row["group"] in ("easy", "intermediate") else "negative"
        for k in table:
            m, q = row["scores"][k]
            table[k][group] += m >= 150 and q >= 135
    assert table == c["table"]
    assert [x["upper_m"] for x in c["relief_controls"]] == [
        x["relief"] for x in source["history"] if "control" in x
    ]
    assert max(x["upper_m"] for x in c["relief_controls"]) < 150


def verify_line(g, k, row):
    crs = r.core.local_crs(g)
    xy = np.asarray(row["points"])
    coords = np.column_stack(r.core.transformer(4326, crs)(*xy[:, :2].T))
    assert r.core.to_metres(g, crs).buffer(1e-5).covers(r.sh.LineString(coords))
    lengths = np.linalg.norm(np.diff(coords, axis=0), axis=1)
    assert np.allclose(lengths, 10) and row["length"] == 10 * len(lengths)
    drop = -np.diff(xy[:, 2])
    pitch = np.degrees(np.arctan2(drop, 10))
    good = (pitch >= 15) & (pitch < 25)
    assert abs(drop[good].sum() - row["m"]) < 1e-6
    assert row["breaks"] == np.flatnonzero(~good).tolist()
    if k == "D1":
        assert good.all()
    else:
        assert good.mean() >= 0.8 and (pitch >= 10).all() and (pitch < 30).all()
        assert "0000" not in "".join("1" if x else "0" for x in good)
        v = coords[3:] - coords[:-3]
        if len(v) > 3:
            assert np.all(
                (v[:-3] * v[3:]).sum(axis=1)
                >= np.linalg.norm(v[:-3], axis=1)
                * np.linalg.norm(v[3:], axis=1)
                * math.cos(math.pi / 4)
                - 1e-5
            )


def check():
    d = r.read("return_definition")
    assert changes(r.inputs.RETURN_DEFINITION) == []
    calibration(d["calibration"])
    assert d["recommendation"] == r.choose(d["calibration"]["table"], True)
    assert len(d["monotonic"]) >= 100
    for pair in d["monotonic"]:
        for k in ["D1", "D2"]:
            assert all(a <= b for a, b in zip(*pair[k]))
    assert set(d["cards"]) == {*r.TOP, r.AKA, r.AKA + "-3", r.AKA + "-4"}
    for i, x in d["cards"].items():
        assert len(x["travel"]) == 7 and all(v >= 0 for v in x["travel"].values())
        assert x["native"] and x["crossing"]["uphill"] >= 0
        assert (
            abs(
                sum(a["rise"] for a in x["crossing"]["rises"]) - x["crossing"]["uphill"]
            )
            < 1e-6
        )
        for k in ["D0", "D1", "D2"]:
            score = x["scores"][k]
            assert len(score["estimates"]) == 16 and score == r.lidar.summary(
                score["estimates"]
            )
            if k != "D0":
                verify_line(r.shape(x["geometry"]), k, x["paths"][k])
                assert abs(score["estimates"][4] - x["paths"][k]["m"]) < 1e-6
        if x["status"] == "no_lidar_coverage":
            assert (
                set(x["native"].values()) == {"404"}
                and x["logs"][0]["layer"] == "dem5a_png"
            )
            assert x["logs"][-1]["coverage"] == 1
        else:
            assert "D3" in x and x["cat"]
        for lot in x["ring"]:
            assert set(lot["ref"]) == {"所在", "地番"} and "kind" in lot["screen"]
        for trial in x["blocks"]:
            assert 1 <= len(trial["indices"]) <= 3 and trial["reason"]
    a = d["cards"][r.AKA]
    assert abs(a["scores"]["D0"]["median"] - 185.74) < 0.005
    assert abs(a["scores"]["D0"]["p25"] - 185.41) < 0.005
    assert a["score_route"]["longest"] == 56.75
    assert d["cards"]["N44-04"]["ring"] == []
    assert set(d["benchmark"]["base-north-west"]["lots"]) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    }
    assert all(x["D1"] >= 150 for x in d["benchmark"].values())
    us, b = r.profiles()
    assert us == d["profiles"] and b == d["benchmark"]
    assert all(
        i in us
        for i in (
            "NW-ID-RP57N03W030001A",
            "NV-ELKO-7070007-7080091",
            "W2-MT-06025623101010000",
            "FSE-291-ID-49468D04D3066FF9",
        )
    )
    counts = defaultdict(lambda: defaultdict(Counter))
    rows = list(
        csv.DictReader((r.ROOT / "data/snowrecon_return_definition_effect.csv").open())
    )
    windows = [row for row in rows if row["list"] == "north44"]
    assert len(windows) == 15
    for row in windows:
        reason, source, land = r.window_effect(row["id"], d["cards"])
        assert (row["reason"], row["source"], row["land_screen"]) == (
            reason,
            source,
            land,
        )
        for k in ("D0", "D1", "D2"):
            assert row[k] == "pending" and not row[k + "_m"] and not row[k + "_p25"]
    for i, x in d["cards"].items():
        if not i.startswith("N44-"):
            continue
        expected = x.copy()
        r.window_scope(i, expected)
        assert x == expected
        index = x["cadastral_index"]
        if index is not None:
            lot = x["ring"][index]
            assert lot["overlap"] > x["land"]["area"] / 2
            if lot["screen"]["kind"] == "blocked":
                assert all(index in trial["held"] for trial in x["blocks"] if index in trial["indices"])
    last = False
    for row in rows:
        assert not last or row["rule10"] == "True"
        last = row["rule10"] == "True"
        for k in ("D0", "D1", "D2"):
            counts[row["list"]][k][row[k]] += 1
            if last:
                assert row[k] == "not a lead: resort or club land"
            elif row["country"] == "USA" and row[k + "_m"]:
                profile = us[row["id"]]
                assert float(row[k + "_m"]) == profile[k]
                assert row[k] == r.profile_verdict(profile[k])
                assert row["reason"] == r.profile_note({j: profile[j] for j in ("D1", "D2")})
            elif row[k + "_m"]:
                result = r.classify(
                    float(row[k + "_m"]),
                    float(row[k + "_p25"]) if row[k + "_p25"] else None,
                )
                assert result == row[k] or (
                    result == "pass" and row[k] == "conditional"
                )
            else:
                assert row[k] == "pending" and row["reason"]
    assert counts == d["effects"] and len(rows) >= 3850
    for prefix, cap in [("dem1", 3000), ("dem5", 200)]:
        assert sum(x.startswith(prefix) for x in d["manifest"]["new"]) <= cap
    print(
        len(rows),
        "list entries",
        len(counts),
        "lists",
        len(us),
        "US profiles",
        len(d["monotonic"]),
        "nested checks",
        d["recommendation"],
    )


if __name__ == "__main__":
    check()
