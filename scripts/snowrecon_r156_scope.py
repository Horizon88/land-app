"""Freeze only source-backed near misses. No terrain measurements."""

from snowrecon_r155 import *
from collections import Counter
import re

REF = "9ceb65a0d20cc526569fb57d618f72962353bc35"
BASE = "54eb656fc58673ebca5a04e935a75b480ab49ee7"
SCOPE = "scripts/snowrecon_r156_scope.json"
c = read(inp.R145_CENSUS)
u = read(inp.R155)
a = read(inp.R147)
b = read(inp.R146)
ids = sorted(k for k, v in c["lots"].items() if not v["stop"])


def lane8():
    # The published restack has the same census and parcel inventory.
    published = "9e33ce8d4d85f436928eb6ab17098853fb40f1c6"
    lots = json.loads(pinned(published, "docs/snowrecon_b71_r8_lots.json"))
    windows = json.loads(pinned(published, "docs/snowrecon_b71_r8_census.json"))["rows"]
    tree = sh.STRtree([local(sh.geometry.shape(x["window"])) for x in windows.values()])
    blocked = {i for x in lots.values() for i in x["lots"]}
    for name in ["r149", "r150", "hok_b71_r5"]:
        blocked.update(
            re.findall(
                r"[0-9a-f]{64}", Path("docs/snowrecon_" + name + ".json").read_text()
            )
        )
    return tree, blocked


available = lru_cache(None)(archive)


def freeze():
    tree, blocked = lane8()
    gs = load("geom01404")
    cells = {k: opp.snow.mesh_cell(k) for k in c["rows"] if k.startswith("64")}
    west, south, east, north = sh.total_bounds(list(gs.values()))
    codes = {
        opp.snow.mesh_code(y, x)
        for y in np.arange(south - 0.01, north + 0.01, 0.004)
        for x in np.arange(west - 0.015, east + 0.015, 0.006)
    }
    values = depths(codes)["G02-12"]
    cells.update({k: opp.snow.mesh_cell(k) for k in codes})
    mesh = sh.STRtree(list(cells.values()))
    labels = list(cells)
    seeds = {}
    stopped = {}
    for n, items in [(146, enumerate(b["ledger"])), (147, a["cases"].items())]:
        for j, x in items:
            group, km, gate = (
                (x[0], x[2], x[4]) if n == 146 else (x["group"], x["km"], x["status"])
            )
            if len(group) > 4 or km > 40:
                continue
            if gate in ("average", "gain"):
                margin = x[5] if n == 146 else x["margin"]
                if gate == "gain" and margin > 30:
                    continue
            elif gate in ("fit", "return shortfall"):
                if n == 146:
                    if not x[7]:
                        continue
                    med, q, v = x[8:11]
                else:
                    med, q, v = x["median"], x["p25"], x["votes"]
                margin = max(150 - med, 135 - q)
                if not 0 < margin <= 30 or v < 12:
                    continue
                gate = "return"
            else:
                continue
            lots = [(ids if n == 146 else a["graph"]["ids"])[i] for i in group]
            codes = sorted({c["lots"][k]["code"] for k in lots})
            key = f"{n}/{j}"
            z = dict(gate=gate, margin=margin, km=km, codes=codes, lots=lots)
            if codes != ["01404"]:
                assert all(k in ("01401", "01409") and not available(k) for k in codes)
                stopped[key] = dict(
                    **z,
                    reason="no verified cached archive",
                    reserved=sorted(blocked.intersection(lots)),
                )
                continue
            g = sh.union_all([gs[k] for k in lots])
            assert not tree.query(
                local(g), predicate="intersects"
            ).size and not blocked.intersection(lots)
            cover = [labels[i] for i in mesh.query(g, predicate="intersects")]
            assert sh.union_all([cells[k] for k in cover]).buffer(1e-10).covers(g), (
                key,
                g.bounds,
                cover,
                g.difference(sh.union_all([cells[k] for k in cover])).area,
            )
            if not all((values.get(k) or 0) >= 159.409882813857 for k in cover):
                stopped[key] = dict(
                    **z,
                    reason="base snow not established",
                    mesh={k: values.get(k) for k in cover},
                )
                continue
            h = few.c.digest(g)
            if h in seeds:
                stopped[key] = dict(
                    **z, reason="duplicate", original=seeds[h]["source"]
                )
                continue
            seeds[h] = dict(**z, source=key, mesh={k: values[k] for k in sorted(cover)})
    return dict(
        base=BASE,
        lane8=REF,
        seeds=seeds,
        stopped=stopped,
        intersection=[],
        archive=c["towns"]["01404"]["sha"],
    )


if __name__ == "__main__":
    d = freeze()
    print(len(d["seeds"]), Counter(x["reason"] for x in d["stopped"].values()))
    dump(SCOPE, d)
