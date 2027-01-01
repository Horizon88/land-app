import gzip, hashlib, json, sys, re
from pathlib import Path
from collections import Counter

sys.path[:0] = ["scripts"]
from check_snowrecon_story import safe
import snowrecon_search_gate2 as gate

D = Path(__file__).parent
r = json.loads((D / "review.json").read_text())
c = json.load(gzip.open(D / "compare.json.gz"))


def test_comparison():
    assert c["compare_only"] and c["pin"] == "8b5eae4feccb5676c208076ea9bf92a5b7fe8e91"
    assert len(c["records"]) == 1197 and len(c["M1"]) == 11
    assert Counter(v["change"] for v in c["records"].values()) == Counter(
        unchanged=1195, pass_to_fail=2
    )
    assert (
        set(r["attention"])
        == set(c["attention"])
        == {"00-0000-2111+00-0000-2129", "00-0000-2103+00-0000-2111+00-0000-2129"}
    )
    assert not r["counts"]["fail_to_pass_candidate"]
    for k, v in c["records"].items():
        old = c["historical"][str(v["old_floor_m"])]
        assert old["n"] == len(old["stations"])
        f = v["fit"]
        assert f == gate.site_fit(gate.sh.Point(f["lon"], f["lat"]))
        for side, floor in [("old", old), ("own", f)]:
            assert v[side]["vertical_m"] == min(
                v["relief_m"], v["high_m"] - floor["floor_m"]
            )
        if k in r["attention"]:
            assert v["old"]["status"] == "pass" and v["own"]["failed"] == ["floor"]
            assert v["own"]["vertical_m"] == 141.75450198138105
        else:
            assert v["old"]["status"] == v["own"]["status"]
    assert not r["candidates"] and not r["claims"]


def test_coverage():
    assert len(r["groups"]) == 4 and len(r["traces"]) == 172
    prior = json.load(gzip.open("data/nv78/UT.json.gz"))["leaders"]
    assert not set(prior) & set(r["traces"])
    for name, v in r["groups"].items():
        traces = [a for a in r["traces"].values() if a["group"] == name]
        assert v["corridors"] == sum(not a["prior"] for a in traces) == 40
        assert v["off_public"] == sum(a["off"] and not a["prior"] for a in traces)
        assert all(not a["cited"] and (not a["off"] or "lots" in a) for a in traces)
    assert len(r["lots"]) == 20 and len(r["options"]) == 49
    assert all(not v.get("neighbour_errors") for v in r["lots"].values())
    assert all(v["status"] == "floor_near_miss" for v in r["near"].values())
    assert {0.39002026540032825, 0.39868276924190077, 0.39790288109729294} <= {
        f["r2"] for f in r["near"].values()
    }


def test_lidar():
    assert len(r["selected"]) == 15
    assert Counter(r["options"][k]["status"] for k in r["selected"]) == Counter(
        fail=13, pending_lidar=2
    )
    for k, v in r["options"].items():
        if len(v["parts"]) > 1:
            assert v["basis"] == "same_owner"
            for j in v["parts"]:
                flag = r["flags"]["checks"][j]
                assert flag["identity"] == "checked" and set(
                    k.split("|")[-1].split("+")
                ) <= set(flag["same"])
        if k not in r["selected"]:
            continue
        f = v["fit"]
        assert (
            f == gate.site_fit(gate.sh.Point(f["lon"], f["lat"]))
            and f["status"] == "qualified"
        )
        assert len(v["travel"]) == 7
        a = v["lidar"]
        grid = a["grid"]
        assert all(w["identical"] and "/1m/" in w["url"] for w in grid["windows"])
        if grid["missing"]:
            assert a["status"] == "pending_lidar" and "inputs" not in a
            assert all("50cm" in t["TILE_INDEX"] for t in r["backup"][k]["ugrc"])
            continue
        layers = []
        for key in v["parts"]:
            lot = r["lots"][key]
            assert lot["boundary_ok"] and set(lot["boundaries"]) == {
                "pad",
                "sma",
                "state",
            }
            layers.append(
                {
                    j: {i: b.get(i, 0) for i in ("width_m", "depth_m")}
                    for j, b in lot["boundaries"].items()
                }
            )
            assert all(max(b.values()) <= 5 for b in layers[-1].values())
        assert (
            gate.decision(
                a["inputs"],
                f,
                native_verified=True,
                lots=layers,
                cat_clear=a["safe"]["cat"],
                descent_clear=a["safe"]["return"],
                land=v["land"],
            )
            == a["status"]
        )


def test_exclusions_and_privacy():
    assert len(r["excluded"]["extensions"]) == 30
    assert "230440010" in r["excluded"]["Weber #481/#496"]
    assert "16-014-0002" in r["excluded"]["Cache"]
    for table in [r["traces"], r["flags"]["checks"]]:
        excluded = [a["land"] == gate.EXCLUDED for a in table.values()]
        assert any(excluded) and excluded == sorted(excluded)
    assert all(r["flags"]["checks"]["UT|Weber|220060005"]["confirmed"].values())
    assert r["module"] == "0105f9648868dce15ed3caf315d675a05dd22e5d"
    assert (
        r["sha256"]
        == hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest()
        == "4a43c524c78620d51cc8414bf0ec661dbf03be91efbd8b054ed8cd4e394cf658"
    )
    assert (
        r["meter"]["minimum_free_bytes"] >= 5 * 2**30
        and 0 < r["meter"]["acquired_bytes"] < 2**31
    )
    for v in [r, c]:
        safe(v)
        assert not re.search(
            r"owner_name|owner_address|owner_city|registry_number|mailing_address|agent_name|\bP\.?O\.? Box\b|@",
            json.dumps(v),
            re.I,
        )
