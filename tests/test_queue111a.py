import sys
from pathlib import Path
from collections import Counter

sys.path.insert(0, "scripts")
import snowrecon_queue111a as a
from check_snowrecon_story import safe


def result(name):
    return a.read(a.D / (name + ".json"))


def test_reviewed_split():
    endpoints, queue = a.inventory()
    assert a.HASH == "a1c1767c780bfb32f5b488efdc30831a3375c76fea494d9bf7d6e775d61db66a"
    assert list(endpoints) == list(result("endpoints"))
    rows = result("ranks")
    assert [(x["rank"], x["id"]) for x in rows] == [(i, queue[i][0]) for i in range(91, 166)]
    assert len(set(x["id"] for x in rows)) == 75
    assert all(x["status"] == "queued · 30-layout limit" and "stops" not in x for x in rows[30:])
    assert sum(x["stops"]["endpoints"] for x in rows[:30]) == 6025567
    assert sum(x["stops"]["qualifying"] for x in rows[:30]) == 192
    for x in rows[:30]:
        assert x["fit"]["n"] >= 6 and x["fit"]["r2"] >= 0.4
        assert x["stops"]["within"] == 0 and x["stops"]["private_access"] == "unresolved"
        assert x["stops"]["longest"]["drop_m"] >= x["prior"]["return_m"]
        if x["original_hash"] != x["sha256"]:
            assert "unresolved" in x["status"] or "no prior grid hash" in x["status"]
        assert len(x["travel"]) == 7 and x["trigger"] is None
    for x in rows[28:30]:
        assert x["fit"]["floor_m"] == 2158.0625332111963 != x["prior_floor_m"]
        assert x["stops"]["vertical_m"] == 142.0192538981787


def test_stops_and_limits():
    rows = result("endpoints")
    assert len(rows) == 33 and all(x["outside_m"] == 0 for x in rows.values())
    assert Counter(x["road_m"] for x in rows.values()) == {
        179.29998685665922: 6,
        1376.7724419994922: 10,
        1379.8696251154943: 6,
        1067.1749167785676: 1,
        2555.4204639066243: 9,
        3266.9873495603338: 1,
    }
    for k, x in rows.items():
        assert x["private_access"] == "unresolved" and len(x["travel"]) == 7
        if x["road_m"] <= 1000:
            assert x["rule10"] == "unresolved" and x["connected_after_trim"]
            assert "survey only" in x["status"]
            assert a.archived(k)[-1] == x["endpoint"]
            assert a.same_block(k.split("+"), result("screen")["blocks"])
            assert any(
                max(v["depth_m"], v["width_m"]) > 5
                for i in k.split("+")
                for v in result("boundaries")[i].values()
            )
    assert a.trigger(145, 160, 160, 800, 4) is None
    assert a.trigger(140, 160, 160, 800, 4) == "return"
    assert a.trigger(140, 142, 160, 800, 4) is None
    assert a.trigger(151, 160, 160, 1250, 4) == "road"
    assert not a.trigger(151, 160, 160, 1250.001, 4)
    assert not a.trigger(151, 160, 160, 1001, 2.99)
    for bad in [
        None,
        "contact_only",
        "ownership_unverified",
        "multi-owner",
        "agent_only",
        "tax_only",
        "mail_only",
    ]:
        assert not a.same_block(["a", "b"], dict(a=bad, b=bad))
    assert not a.same_block(["a", "b", "c"], dict(a="A", b="B", c="A"))
    assert not a.same_block(["a", "b", "c"], dict(a="A", c="A"))


def test_retries_and_controls():
    o = result("oregon")
    assert len(o) == 22 and sum(r["status"] == "pending lidar" for r in o) == 10
    assert [r["dogami"]["missing"] for r in o[:3]] == [3505, 7113, 7113]
    assert [len(r["verified_exports"]) for r in o[:3]] == [6, 8, 9]
    assert all(not r["controls_pass"] for r in o[3:])
    assert o[9]["error"] == "HTTP 504 twice"
    c = result("controls")
    assert c["SweetGrass"]["longest"]["drop_m"] == 482.558837890625
    assert (
        c["MT96"]["best"]["drop_m"] == 157.9189453125
        and c["MT96"]["best"]["road_m"] == 784.0867941459047
    )
    d = result("meter")
    assert sum(v["bytes"] for v in d["by_host"].values()) == d["total_bytes"] <= 2**30
    assert d["minimum_free_bytes"] >= 6 * 2**30
    for p in [*a.D.glob("*.json"), a.DOC / "summary.json"]:
        safe(a.read(p))
        assert not any(
            s in p.read_text().lower()
            for s in (
                "ownername",
                "mailcity",
                "owneraddress",
                "mailaddress",
                "grantee",
                "@",
                "wkb_hex",
            )
        )
    assert "lead" not in (a.US / "report-ready/mt-o19-survey.md").read_text().lower()
