"""Verify the control diagnostics independently of DEM availability."""

import snowrecon_crb_station as s
from snowrecon_stale import changes


def check():
    data = s.r.read("crb_station")
    assert not changes(s.r.inputs.CRB_STATION)
    assert len(data["manifest"]) <= 3000
    rows = data["controls"]
    assert tuple(rows) == s.CONTROLS
    prior = s.r.read("crb")["cards"]
    belt = s.r.read("crb_belt")["table"]
    for i, x in rows.items():
        assert x["surface"] == prior[i]["digest"]
        assert x["recorded"]["estimates"] == prior[i]["estimates"]
        assert x["recorded"]["point"] == prior[i]["base"]
        assert x["travel"] == belt[i]["travel"] and len(x["travel"]) == 7
        assert x["ski_m"] > 0
        assert x["prior_max"] == belt[i]["max_votes"]
        for a in x["trials"]:
            assert a["votes"] == s.crb_station_votes(a)
            stats = s.lidar.summary(a["estimates"])
            assert all(stats[k] == a[k] for k in ("median", "p25"))
        best = x["best"]
        eligible = [a for a in x["trials"] if a["gate"] == "eligible"]
        winner = max(
            eligible, key=lambda a: (a["median"], a["p25"], a["votes"], -a["road_m"])
        )
        assert all(best[k] == v for k, v in winner.items() if k != "old_votes")
        assert x["old_votes"] == winner["old_votes"]
        assert best["votes"] >= 12 and best["road_m"] <= 1000 and best["base_ha"] >= 3
        ref = best["reference"]
        assert ref["path"][-1] == ref["runout"][0]
        assert all(a[2] >= b[2] for a, b in zip(ref["runout"], ref["runout"][1:]))
        assert all(abs(a - b) < 1e-9 for a, b in zip(ref["runout"][-1], best["point"]))
    assert s.diagnostics(rows) == data["failed"]
    print("Control evidence reconciles. Unresolved controls:", data["failed"])


if __name__ == "__main__":
    check()
