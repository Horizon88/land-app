"""Run 142 offline checks. --sources also rebuilds from local source archives."""

import argparse, csv, json
from pathlib import Path
import snowrecon_inputs as inp
from snowrecon_stale import changes
from check_snowrecon_privacy import check_otaru_r142


def check():
    check_otaru_r142()
    assert changes(inp.OTARU_R142) == []
    d = json.loads(Path(inp.OTARU_R142).read_bytes())
    v = json.loads(Path(inp.SNOW_R141).read_bytes())
    n = v["neighbours"]
    originals = {
        k for k, x in v["sites"].items() if x["town"] == "小樽市" and x["original"]
    }
    swaps = {k for k, x in n["cards"].items() if x["status"] == "pass"}
    assert (len(originals), len(swaps), len(swaps & originals)) == (3, 7, 2)
    rows = d["rows"]
    assert len(rows) == len({tuple(sorted(x["lots"])) for x in rows}) == 8
    assert {x["id"] for x in rows} == swaps | originals
    assert set().union(*(x["neighbours"] for x in rows)) == set(n["neighbours"])
    assert len(d["strips"]) == 8 and d["trials"] == n["trials"]
    assert all(not t["capped"] for t in n["reports"].values())
    assert sum("stop" in t for t in d["trials"]) == 19
    assert all(len(t["sha256"]) == 64 and t["date"] for t in d["sources"].values())
    assert (
        d["sources"]["道有林"]["sha256"]
        == json.loads(Path(inp.DOYU_TABLE).read_bytes())["sha256"]
    )
    for i, x in enumerate(rows):
        k = x["id"]
        a = v["sites"][k]
        assert a["verdict"] == x["verdict"] == "Supported"
        assert x["notice"] == "gate pass, rule-10 registry check pending"
        assert x["lots"] == a["lots"] and len(x["lots"]) <= 5
        assert x["years"] == a["frequency"]["pooled"][2] and x["years"]["n"] == 103
        assert x["snow"] == a["methods"]["G02-22 difference"]["adjusted_cm"]
        fields = "median p25 lower point steep longest above_return above_lift road piste_m ski_m"
        for key in fields.split():
            assert x[key] == a[key]
        assert (
            x["access"]["distance_m"] == x["road"]
            and x["paths"]["lift"][0] == x["point"]
        )
        assert set(x["dependencies"]) == set(x["paths"])
        assert not any(
            z
            for name, z in x["terrain"]["contacts"].items()
            if name.startswith(("cat", "return"))
        )
        assert x["terrain"]["cells"] and x["terrain"]["coverage"] == 1
        assert {j: y[1] for j, y in x["travel"].items() if y[0]} == a["travel"]
        assert x["travel"]["strip"] == x["travel"]["airline"] == x["travel"]["public"]
        assert x["resorts"][0]["distance_m"] == x["ski_m"]
        assert not any(z["overlap_m2"] for z in x["resorts"])
        for j in x["lots"]:
            p = d["parcels"][j]
            assert (
                p["kind"] == "clearable" and p["building_m2"] == p["zones"]["hoan"] == 0
            )
        for j, z in x["neighbours"].items():
            assert n["parcels"][j]["screen"][k] == {
                u: y for u, y in z.items() if u != "strip"
            }
            assert ("strip" in z) == (z["gap_m"] > 0)
            if "strip" in z:
                assert not z["strip"]["crossings"] and z["strip"]["status"] == "unknown"
        assert x["delta"] == [
            len(x["questions"]) - len(rows[0]["questions"]),
            rows[0]["median"] - x["median"],
            x["above_return"]
            + x["above_lift"]
            - rows[0]["above_return"]
            - rows[0]["above_lift"],
            x["road"] - rows[0]["road"],
            len(x["lots"]) - len(rows[0]["lots"]),
        ]
    assert rows == sorted(rows, key=lambda x: (*x["delta"], x["id"]))
    c = {x["id"][:6]: x for x in rows}
    assert rows[0] == c["f7d373"] and rows[0]["median"] == 179.4794851945877
    assert (
        c["d3e48a"]["median"] == 166.0580318916849
        and c["26f944"]["median"] == 161.7283140467649
    )
    assert (rows[0]["lift"]["length_m"], rows[0]["lift"]["gain_m"]) == (
        340.58772731852804,
        140.18571173047624,
    )
    assert [round(c[k]["snow"], 3) for k in ["f7d373", "26f944"]] == [232.610, 220.602]
    refs = {
        ("小樽市", "見晴町", d["parcels"][i]["ref"]["地番"])
        for x in rows[:3]
        for i in x["lots"]
    }
    with Path(inp.OTARU_R142).with_suffix(".csv").open() as f:
        packet = csv.reader(f)
        assert next(packet) == ["市町村", "所在", "地番"] and list(
            map(tuple, packet)
        ) == sorted(refs)
    return d


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sources", action="store_true")
    args = cli.parse_args()
    d = check()
    if args.sources:
        from snowrecon_otaru_r142 import replay

        data, sources = replay()
        assert json.loads(json.dumps(dict(data, sources=sources))) == {
            k: v for k, v in d.items() if k != "_inputs"
        }
    print(
        "Run 142: 8 Supported configurations, 18 neighbours, 8 gap contacts, 159 trials"
    )
