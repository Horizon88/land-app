"""Publish the frozen audit. Supply stage1, audit and extents from the local survey."""

from snowrecon_r159 import T, inp, read, write, other, gzip, sh, Path
from snowrecon_r159_ledger import archive_pins


def build():
    d = read(T / "stage1")
    d.update(read(T / "audit"))
    a = read(inp.R155)
    d.update(
        results=a["results"],
        cards=a["cards"],
        nativeReplay=[x["block"] for x in a["cards"][:10]],
    )
    d["pins"] = {k: sorted(v) for k, v in archive_pins().items()}
    d["extents"] = read(T / "extents")
    assert len(d["extents"]) == 16
    d["examples"] = {}
    for k, x in d["towns"].items():
        if not x["pinned"]:
            if any(d["archives"][f] for f in x["archives"]):
                x["reason"] = "no matching pin · cached file excluded"
            continue
        assert x["sliceHa"] == 0
        if k in d["extents"]:
            e = d["extents"][k]
            assert e["beyond80"] == 0
            assert not e["within40"] or "B71 10 reserved" in x["methods"]
            d["examples"][k] = e["point"]
        elif "B71 10 reserved" in x["methods"]:
            with gzip.open(Path("/tmp/b71r10") / ("whole" + k)) as f:
                gs = sh.from_wkb(f.read().splitlines())
            assert len(gs) == x["methods"]["B71 10 reserved"]["inside"]
            if len(gs):
                d["examples"][k] = list(gs[0].representative_point().coords[0])
    d["subsets"] = {
        k: v for k, v in read(inp.R157)["rows"].items() if v["status"] == "unresolved"
    }
    hills = other("9")
    d["windows"] = {
        x["id"]: {
            k: x[k]
            for k in ("valid", "pixels", "keys", "verdict", "reason", "reference")
        }
        for x in hills["rows"]
        if x["id"] in d["records"]
    }
    for k, v in d["windows"].items():
        if not d["records"][k]["keys"]:
            d["records"][k][
                "outcome"
            ] = "held · route void despite complete source tiles"
    return d


if __name__ == "__main__":
    write(inp.R159, inp.stamped(inp.R159, build()))
