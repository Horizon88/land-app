from pathlib import Path
import json, re, sys, hashlib
from collections import Counter

sys.path.insert(0, "scripts")
import snowrecon_search_gate2 as gate
from check_snowrecon_story import safe

D = Path(__file__).parent
r = json.loads((D / "review.json").read_text())
old = json.loads((D.parent / "ut88/review.json").read_text())


def test_cache():
    assert set(r["options"]) == {
        k
        for k, v in old["options"].items()
        if "cap" in v["status"] or "steep" in v["status"]
    }
    assert Counter(a["status"] for a in r["options"].values()) == {
        "steep terrain review": 3,
        "fail": 4,
    }
    assert (
        len(r["control"]["references"]) == 5
        and min(r["control"]["references"].values()) >= 1
    )
    for key, a in r["options"].items():
        assert (
            not a["candidate"]
            and a["land"] == "unresolved"
            and a["parent_control"] == "unknown"
        )
        assert len(a["travel"]) == 7 and a["fit"] == gate.site_fit(
            gate.sh.Point(a["fit"]["lon"], a["fit"]["lat"])
        )
        layers = []
        for lot in a["parts"]:
            c = r["control"]["checks"][lot]
            assert (
                c["checked"]
                and c["comparable"]
                and set(key.split("|")[-1].split("+")) <= set(c["same"])
            )
            assert (
                not c["run_match"]
                and not c["terms"]
                and not c["irs"]
                and set(c["areas"].values()) == {False}
            )
            b = r["lots"][lot]
            assert b["boundary_ok"] and not b.get("neighbour_errors")
            layers.append(
                {
                    k: {f: v.get(f, 0) for f in ("width_m", "depth_m")}
                    for k, v in b["boundaries"].items()
                }
            )
        l = a["lidar"]
        assert l["grid"]["missing"] == 0 and all(
            w["identical"] for w in l["grid"]["windows"]
        )
        assert (
            gate.decision(
                l["inputs"],
                a["fit"],
                native_verified=True,
                lots=layers,
                cat_clear=l["safe"]["cat"],
                descent_clear=l["safe"]["return"],
                land=a["land"],
            )
            == a["status"]
        )
        if a["status"] == "fail":
            assert l["gates"]["capacity"]["value"] < 3
        else:
            assert l == old["options"][key]["lidar"]
    assert "403" in r["manual"]["Morgan"]
    assert "UT|Weber|220060005" in r["excluded"]["confirmed comparison"]


def test_window_inputs():
    assert len(r["windows"]) == len({(v["x"], v["y"]) for v in r["windows"]}) == 166
    assert r["coverage"] == {"parcels": 12169, "sma": 9}
    for name, v in r["ranges"].items():
        rows = [a for a in r["windows"] if a["range"] == name]
        assert (
            len(rows) == v["windows"]
            and sum(a["area_m2"] > 0 for a in rows) == v["nonempty"]
        )
        assert all(
            not a["gaps"] and re.fullmatch("[a-f0-9]{64}", a["source_sha256"])
            for a in rows
        )
    assert sum(v["nonempty"] for v in r["ranges"].values()) == 153
    assert set(r["max_gap_m2"]) == {"Nye", "Lander", "Elko", "Humboldt"}


def test_scope():
    assert not r["claims"] and not r["candidates"]
    assert hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest() == old["sha256"]
    safe(r)
    assert not re.search(
        r"owner_name|owner_address|mailing_address|registry_number|agent_name|@|\bP\.?O\.? Box\b",
        json.dumps(r),
        re.I,
    )
    log = json.loads((D / "disk.json").read_text())
    assert all(len(v) == r["meter"]["checks"] for v in log.values())
    assert (
        min(map(int, log["before"])) * 1024 >= 6 * 2**30
        and r["meter"]["acquired_bytes"] < 2**31
    )
