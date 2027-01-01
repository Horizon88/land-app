import json, hashlib, sys
from pathlib import Path

sys.path.insert(0, "scripts")
import snowrecon_search_gate2 as gate
import snowrecon_search_gate2_private as private
from check_snowrecon_story import safe

D = Path(__file__).parent
r = json.loads((D / "review.json").read_text())
old = json.loads((D.parent / "nv90/review.json").read_text())


def test_scope():
    assert (
        r["module_sha256"]
        == hashlib.sha256(Path(private.__file__).read_bytes()).hexdigest()
    )
    assert len(r["windows"]) == 166
    assert [x["source_sha256"] for x in r["windows"]] == [
        x["source_sha256"] for x in old["windows"]
    ]
    assert {k: v["terminals"] for k, v in r["ranges"].items()} == {
        "Ruby": 59,
        "East Humboldt": 171,
        "Independence": 87,
        "Jarbidge": 6,
        "Santa Rosa": 0,
        "Toiyabe": 0,
    }
    for name, v in r["ranges"].items():
        rows = v["selected"]
        assert len(rows) == min(40, v["terminals"])
        assert all(a["rank_m"] >= b["rank_m"] for a, b in zip(rows, rows[1:]))
        for a in rows:
            window = r["windows"][a["index"]]
            assert (
                window["area"] == name and window["source_sha256"] == a["source_sha256"]
            )
            assert (
                a["triage_only"]
                and a["keep"]
                and a["upper_m"] >= 50
                and a["high_m"] - a["provisional_floor_m"] >= 150
            )
            assert all(h["parcel"] in r["lots"] for h in a["hits"])
    assert len(r["lots"]) == 52 and len(r["options"]) == 152
    assert not r["candidates"] and not r["claims"]


def test_blocks():
    assert len(r["chosen"]) == 6
    assert sorted(r["options"][k]["status"] for k in r["chosen"]) == ["fail"] * 5 + [
        "steep terrain review"
    ]
    assert sum(len(a["measured"]) for a in r["ranges"].values()) == 6
    assert r["assessor_counts"] == {"checked": 167}
    assert sum(len(v["neighbours"]) for v in r["lots"].values()) == 561
    assert "NV|Elko|7300006+7520019" in r["chosen"]
    assert r["lots"]["NV|Elko|4920001"]["flags"]["built"]
    assert r["options"]["NV|Elko|7070902"]["land"] == "operating land review"
    for k in r["chosen"]:
        a = r["options"][k]
        assert all(a["maps"]["easements"][name]["pct"] == 0 for name in ["pad", "nced"])
        for i in a["parts"]:
            control = r["lots"][i]["control"]
            assert (
                not control["entity_match"]
                and not control["mail_match"]
                and control["kind"] == "entity"
            )

    for k, a in r["options"].items():
        assert 1 <= len(a["parts"]) <= 3 and a["status"] != "pass"
        for i in a["parts"]:
            row = r["lots"][i]
            assert not row.get("neighbour_errors")
            assert all(
                j == i or j.split("|")[-1] in row["flags"]["same"] for j in a["parts"]
            )
            if not row["boundary_ok"]:
                assert a["status"] == "boundary review"
        if k not in r["chosen"]:
            continue
        assert len(a["travel"]) == 7 and a["land"] == "unresolved"
        l = a.get("lidar", {})
        if "inputs" not in l:
            assert a["status"] == "pending_lidar" and (
                a.get("reason") or l["grid"]["missing"]
            )
            continue
        assert not l["grid"]["missing"] and all(
            w["identical"] for w in l["grid"]["windows"]
        )
        layers = [
            {
                n: {f: b.get(f, 0) for f in ("width_m", "depth_m")}
                for n, b in r["lots"][i]["boundaries"].items()
            }
            for i in a["parts"]
        ]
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
    x = r["options"]["NV|Elko|6510019"]
    assert (
        x["status"] == "steep terrain review"
        and x["lidar"]["original_status"] == "fail"
    )
    assert not x["lidar"]["original_safe"]["cat"] and all(
        x["alternate"][k]["clear"] for k in ("return", "cat")
    )
    assert x["lidar"]["inputs"]["return_15_25_m"] == 157.402587890625
    assert x["alternate"]["cat"]["line"]["max_deg"] <= 25
    footprint = gate.sh.geometry.shape(x["outline"])
    for path in x["alternate"].values():
        assert footprint.covers(gate.sh.LineString(path["line"]["polyline"]))


def test_cache_and_budget():
    safe(r)
    c = r["cache"]
    assert c["status"] == "unresolved" and not any(
        c["excluded_reference"][k] for k in ("entity", "mail", "both")
    )
    assert len(c["areas"]) == 4 and len(c["irs"]) == 2
    assert len([v for v in c["neighbours"].values() if v == "same"]) == 3
    assert (
        "16-014-0002"
        in Path("docs/snowrecon_us/discretion-ut/cache-entity-steep.md").read_text()
    )
    log = json.loads((D / "disk.json").read_text())
    assert (
        len(log["root"]) == r["meter"]["attempts"]
        and min(map(int, log["before"])) >= 6 * 2**20
    )
    assert r["meter"]["acquired_bytes"] < 2**31
