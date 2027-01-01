import json, sys, hashlib
from pathlib import Path
from collections import Counter
import shapely as sh

D = Path(__file__).parent
sys.path[:0] = [str(D), "scripts"]
import snowrecon_search_gate2 as gate
import snowrecon_search_gate2_private as private
from land92 import subtract
from check_snowrecon_story import safe

d = json.loads((D / "review.json").read_text())
prior = json.loads((D.parent / "nv91/review.json").read_text())


def test_ruby():
    v = d["ruby"]
    assert (
        v["status"] == "steep terrain review"
        and not v["candidate"]
        and v["rule10"] == "unresolved"
    )
    p = prior["options"]["NV|Elko|6510019"]
    assert p["status"] == v["status"]
    for route in p["alternate"].values():
        assert route["clear"] and sh.geometry.shape(p["outline"]).covers(
            sh.LineString(route["line"]["polyline"])
        )
    assert set(v["adjacent"]) == set(v["ops"]["neighbours"]) and len(v["adjacent"]) == 5
    assert all(
        a["checked"] and not a["entity"] and not a["mail"]
        for a in list(v["ops"]["neighbours"].values()) + v["ops"]["comparisons"]
    )
    assert len(v["ops"]["comparisons"]) == 5
    assert v["corner"]["top"] == v["corner"]["sma"] == v["corner"]["pad"]
    assert max(v["corner"]["top"][k] for k in ["pad_m", "sma_m"]) <= 5
    assert len(p["travel"]) == 7


def test_retry():
    c = d["cache"]
    assert c["status"] == "unresolved"
    hits = [v for row in c["areas"].values() for k, v in row.items() if k != "error"]
    assert (
        sum(v["records"] for v in hits) == 590
        and sum(v["complete"] for v in hits) == 567
    )
    assert all(not v["entity"] and not v["mail"] and not v["both"] for v in hits)
    for v in hits:
        assert v["records"] - v["complete"] == len(v["incomplete_positions"])
        if v["incomplete_positions"]:
            assert v["host"] and v["status"] == "not_checked"


def test_land():
    private_area = sh.box(0, 0, 100, 100)
    blocks = [sh.box(i, 0, i + 10, 100) for i in [0, 20, 40]]
    g = subtract(private_area, blocks[0], private_area, *blocks[1:])
    assert g.area == 7000 and not g.intersection(blocks[0]).area
    assert len(d["windows"]) == 1739 and len(d["county"]) == 18
    assert all(len(w["source_sha256"]) == 64 for w in d["windows"])
    assert not d["ranges"]["Wasatch / Bear River"]["coverage"].get(
        "pending terrain · transfer cap"
    )
    for g, r in d["ranges"].items():
        assert len(r["rows"]) == min(40, r["ends"])
        blocked = [gate.EXCLUDED in a["hits"].values() for a in r["rows"]]
        assert blocked == sorted(blocked)
        for a in r["rows"]:
            assert (
                a["source_sha256"] == d["windows"][a["index"]]["source_sha256"]
                and a["triage_only"]
            )
            assert all(k in d["lots"] for k, w in a["hits"].items() if w == "check")
    assert (
        d["excluded"]
        == json.loads((D.parent / "nv90/review.json").read_text())["excluded"]
    )
    assert len(d["targets"]["references"]) == 7


def test_options():
    assert len(d["chosen"]) == 15
    assert sum(len(r["measured"]) for r in d["ranges"].values()) == 15
    for k, v in d["options"].items():
        assert not v["candidate"] and v["status"] != "pass"
        if v["basis"] == "ownership_unverified":
            assert len(v["parts"]) == 1
        if len(v["parts"]) > 1:
            for i in v["parts"]:
                assert all(
                    j.split("|")[-1] in d["flags"]["checks"][i]["same"]
                    for j in v["parts"]
                )
        if k not in d["chosen"]:
            continue
        assert len(v["travel"]) == 7 and all(
            d["lots"][i]["boundary_ok"] and not d["lots"][i].get("neighbour_errors")
            for i in v["parts"]
        )
        l = v["lidar"]
        assert l["grid"]["missing"] == 0 and l["grid"]["epsg"] == 32612
        assert all(
            w["identical"] and "0.5m" not in w["url"] for w in l["grid"]["windows"]
        )
        layers = [
            {
                n: {f: b.get(f, 0) for f in ["width_m", "depth_m"]}
                for n, b in d["lots"][i]["boundaries"].items()
            }
            for i in v["parts"]
        ]
        assert (
            gate.decision(
                l["inputs"],
                v["fit"],
                native_verified=True,
                lots=layers,
                cat_clear=l["safe"]["cat"],
                descent_clear=l["safe"]["return"],
                land=v["land"],
            )
            == v["status"]
        )
    assert d["options"]["UT|Cache|16-012-0004"]["status"] == "review"
    assert (
        d["options"]["UT|Cache|16-012-0001+16-012-0004"]["lidar"]["inputs"][
            "return_15_25_m"
        ]
        == 269.721435546875
    )
    assert d["options"]["UT|Morgan|00-0002-8207"]["basis"] == "ownership_unverified"


def test_privacy():
    safe(d)
    assert not d["candidates"] and not d["claims"]
    log = json.loads((D / "disk.json").read_text())
    assert (
        len(log["root"]) == d["meter"]["attempts"]
        and min(map(int, log["before"])) >= 6 * 2**20
    )
    assert d["meter"]["acquired_bytes"] < 2**31
    assert (
        hashlib.sha256(Path(private.__file__).read_bytes()).hexdigest()
        == prior["module_sha256"]
    )
