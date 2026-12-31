"""Offline reconciliation of the CR-B survey."""

import csv, json, math
from collections import Counter
import numpy as np
import snowrecon_continuous_return as c
from snowrecon_continuous_return import r, sh, core
from snowrecon_stale import changes


def check():
    d = r.read("crb")
    assert not changes(r.inputs.CRB)
    assert len(d["downloads"]) <= 1500 and d["margin"] == c.MARGIN
    rows = d["entries"]
    csv_rows = list(csv.DictReader((r.ROOT / "data/snowrecon_crb_effect.csv").open()))
    assert len(rows) == len(csv_rows) == 4917
    assert [o["rule10"] for o in rows] == sorted(o["rule10"] for o in rows)
    for x, y in zip(rows, csv_rows):
        assert {k: ("" if v is None else str(v)) for k, v in x.items()} == y
        if x["rule10"] == "True":
            assert x["crb"] == "not a lead: resort or club land"
            continue
        result = c.verdict(
            x["tier"],
            x["median_m"],
            x["p25_m"],
            x["live"] not in ("failed", "held", "blocked"),
        )
        if result == "discretion" and x["live"] not in ("passed", "pass", "discretion"):
            result = "pending"
        if x["country"] == "USA" and result == r.LOWER_PASS:
            assert x["id"] in c.native_profiles(x["source"])
        assert result == x["crb"] or (
            result == "pass"
            and x["crb"] == "conditional"
            and (x["D0"] == "conditional" or x["live"] == "conditional")
        )
        if x["id"].startswith("N44-"):
            assert result == "pending"
        if x["tier"] == "context_only":
            assert x["reason"]
    assert d["changes_vs_D0"] == [i for i, x in enumerate(rows) if x["D0"] != x["crb"]]
    for country, counts in d["counts"].items():
        assert counts == Counter(x["crb"] for x in rows if x["country"] == country)
    review = [
        n
        for n, x in enumerate(rows)
        if x["tier"] == "lidar_route_lower_bound"
        and x["rule10"] == "False"
        and abs(x["median_m"] - 150) <= c.MARGIN
    ]
    assert d["profile_review"] == review
    assert all("Discretion review" in rows[n]["near"] for n in review)
    for x in rows:
        if x["tier"] == "lidar_route_lower_bound" and x["rule10"] == "False":
            assert x["p25_m"] is None
            assert x["crb"] == ("pending" if x["median_m"] < 150 else r.LOWER_PASS)
    assert len(d["nested"]) >= 120
    jobs = d["measurements"]
    for a, b in d["nested"]:
        assert jobs[a]["base"] == jobs[b]["base"]
        assert all(u <= v for u, v in zip(jobs[a]["estimates"], jobs[b]["estimates"]))
    for i, m in jobs.items():
        if not m.get("tier"):
            continue
        assert len(m["estimates"]) == 16 and m["coverage"] == 1
        s = r.lidar.summary(m["estimates"])
        assert s["median"] == m["median"] and s["p25"] == m["p25"]
        line = m["reference"]
        if not line["path"]:
            assert not line["m"]
            continue
        assert line["path"][-1] == line["runout"][0]
        assert np.allclose(line["runout"][-1][:2], m["base"], rtol=0, atol=1e-9)
        assert abs(line["m"] - (line["path"][0][2] - line["path"][-1][2])) < 1e-7
        raw = np.array(line["path"])
        pitch = np.degrees(np.arctan(-np.diff(raw[:, 2]) / 10))
        assert (pitch >= 15).all() and (pitch < 25).all()
        assert (np.diff(np.array(line["runout"])[:, 2]) <= 0).all()
    for i, x in d["cards"].items():
        assert len(x["travel"]) == 7 and all(v >= 0 for v in x["travel"].values())
        if x.get("reference", {}).get("path"):
            g = r.shape(x["geometry"])
            crs = core.local_crs(g)
            local = core.to_metres(g, crs).buffer(0.00001)
            for key in ("path", "runout"):
                coords = np.array(x["reference"][key])
                if len(coords) < 2:
                    continue
                xy = np.column_stack(core.transformer(4326, crs)(*coords[:, :2].T))
                assert local.covers(sh.LineString(xy)), i
                lengths = np.linalg.norm(np.diff(xy, axis=0), axis=1)
                if key == "path":
                    assert np.allclose(lengths, 10)
                else:
                    assert (
                        -np.diff(coords[:, 2])
                        < lengths * math.tan(math.radians(35)) + 1e-7
                    ).all()
    sr = d["cards"]["SR-OSA-B01"]
    prev = r.read("return_definition")
    assert {x["hash"] for x in sr["lots"]} == {
        x["hash"] for x in prev["cards"]["SR-OSA-B01"]["ring"]
    }
    assert sum(x["overlap"] > 0 for x in sr["lots"]) == 13
    assert all(set(x["ref"]) == {"地番", "所在"} for x in sr["lots"])
    assert max(x["width_m"] for x in sr["screen"]["hoan_check"]) > 5
    assert any(x["screen"]["kind"] == "ski-through only" for x in sr["lots"])
    assert all(x["status"] == r.LOWER_PASS for x in d["benchmark"].values())
    for i in (
        r.read("us/sweetgrass/close")["benchmark"],
        r.read("us/sweetgrass/sweetgrass")["base_id"],
    ):
        assert {x["crb"] for x in rows if x["id"] == i} == {r.LOWER_PASS}
    assert len(d["benchmark"]["base-north-west"]["lots"]) == 3
    assert abs(d["benchmark"]["base-east"]["D1"] - 440.54) < 0.5
    print(
        len(rows),
        "rows",
        len(d["nested"]),
        "same-station checks",
        len(d["downloads"]),
        "new keys",
        d["counts"],
    )


if __name__ == "__main__":
    check()
