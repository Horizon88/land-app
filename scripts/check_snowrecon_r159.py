"""Check the frozen coverage ledger without a network or cadastral archives."""

from collections import Counter
from check_snowrecon_r147 import read, inp, changes
from check_snowrecon_privacy import check_r159
from check_snowrecon_r158 import verify as controls


def tiles(d):
    t = d["tiles"]
    assert len(t) == 1816 and len(d["free"]) == 38
    assert all(float(s.removesuffix("Gi")) >= 6 for s in d["free"])
    assert Counter(x["status"] for x in t.values()) == {
        "unchanged": 1500,
        "stage 1 key cap": 316,
    }
    assert set(t) == {k for x in d["records"].values() for k in x["keys"]}
    for k, x in t.items():
        assert (
            k.startswith("17/") and len(x["old"]) == 64 and 0 <= x["oldPixels"] < 65536
        )
        if x["status"] == "unchanged":
            assert (
                x["new"] == x["old"]
                and x["pixels"] == x["oldPixels"]
                and x["date"] == "2027-01-01"
            )
        else:
            assert x["new"] is None
    for x in d["records"].values():
        assert not x["reserved"]
        assert x["deferred"] == [k for k in x["keys"] if t[k]["new"] is None]
        assert x["outcome"] == (
            "held · key cap"
            if x["deferred"]
            else (
                "held · unchanged"
                if x["keys"]
                else "held · route void despite complete source tiles"
            )
        )


def archives(d):
    assert len(d["towns"]) == 441
    assert sum(bool(a) for a in d["archives"].values()) == 77
    for name, rows in d["archives"].items():
        for x in rows:
            assert x["matched"] == ([x["size"], x["sha256"]] in d["pins"].get(name, []))
    assert len(d["examples"]) == 60
    for k, x in d["towns"].items():
        assert x["pinned"] == any(
            y["matched"] for f in x["archives"] for y in d["archives"][f]
        )
        assert x["pinned"] == (k in d["examples"])
        if not x["pinned"]:
            assert x["sliceHa"] is None
            continue
        assert x["sliceHa"] == 0
        m = x["methods"]
        if k.startswith("01"):
            e = d["extents"][k]
            assert not e["beyond80"] and e["maxM"] <= 80000
            if "B71 10 reserved" in m:
                assert e["whole"] == m["B71 10 reserved"]["whole"]
                assert e["within40"] <= m["B71 10 reserved"]["inside"]
            if "R151 outer band" in m and m["R151 outer band"]["lots"]:
                assert e["within40"] == m["R151 outer band"]["lots"]["outside"]
            if e["within40"]:
                assert "B71 10 reserved" in m
            if e["whole"] > e["within40"]:
                assert m["R151 outer band"]["status"] in ("screened", "no passing cell")
        else:
            b = m["B71 10 reserved"]
            assert b["whole"] == b["inside"]


def verify(d):
    tiles(d)
    archives(d)
    a = read(inp.R155)
    assert d["results"] == a["results"] and d["cards"] == a["cards"]
    assert d["nativeReplay"] == [x["block"] for x in a["cards"][:10]]
    assert all(len(x["travel"]) == 7 for x in d["cards"])
    r = d["records"]
    missing = {
        i: x for i, x in read(inp.R157)["rows"].items() if x["status"] == "unresolved"
    }
    assert (
        set(r) == set(a["results"]) | set(d["windows"]) | set(missing) and len(r) == 695
    )
    assert d["subsets"] == missing
    assert len(d["windows"]) == 66 and len(missing) == 458
    assert sum(bool(x["deferred"]) for x in r.values()) == 6
    banned = set(d["lane"]["members"])
    assert len(banned) == 4512 and not d["lane"]["intersection"]
    for i, x in missing.items():
        assert x["voids"] == r[i]["voids"] and not banned.intersection(x["lots"])
        assert r[i]["keys"] == sorted(a["results"]["H" + x["group"]]["missingPixels"])
    for label, src in [("H", inp.HOK_B71_R4_CENSUS), ("T", inp.R153_CENSUS)]:
        c = read(src)
        for i, x in a["results"].items():
            if i.startswith(label):
                assert not banned.intersection(
                    c["ids"][j] for j in c["groups"][int(i[1:])]
                )
                assert (
                    r[i]["coverage"] == x["coverage"] and r[i]["reason"] == x["cause"]
                )
                assert set(x["empty"]) | set(x.get("missingPixels", {})) <= set(
                    r[i]["keys"]
                )
    pins = {**read(inp.R153)["pins"], **read(inp.R154)["pins"], **a["nativePins"]}
    for key, t in d["tiles"].items():
        if key in pins:
            assert pins[key] == t["old"]
    controls(read(inp.R158))


def sources(d):
    from snowrecon_r159_ledger import ledger, other, archive_pins, L9, L10

    assert d["hills"] == L9 and d["lane"]["head"] == L10
    pins = other("9_ledger")["pins"]
    for x in d["windows"].values():
        for k in x["keys"]:
            if k in d["tiles"]:
                assert d["tiles"][k]["old"] == pins[k][0]
    assert {k: sorted(map(list, v)) for k, v in archive_pins().items()} == d["pins"]
    for k, x in ledger(d["archives"]).items():
        assert x["methods"] == d["towns"][k]["methods"]


if __name__ == "__main__":
    import sys

    d = read(inp.R159)
    verify(d)
    if "--sources" in sys.argv:
        sources(d)
    assert not changes(inp.R159)
    check_r159()
    print("Run 159 · 695 holds, 1500 unchanged, 316 deferred, 60 verified archives")
