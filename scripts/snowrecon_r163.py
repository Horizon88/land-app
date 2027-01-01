"""Native coverage audit of the frozen Run 162 referrals, Hokkaido only.

In a clean SNOWRECON_SCRATCH, index with snowrecon_r160.index(), list
local pinned archive paths in scratch/paths and run snowrecon_r160_land.
Run controls, replay, inventory163, census, refresh and publish in order.
Only refresh uses the network. Stop for full native replay on changed bytes.
"""

from snowrecon_r162_fit import *
from snowrecon_r159 import share
from datetime import datetime, timezone
import snowrecon_r160_native as manager
from snowrecon_r162_report import LEDGER
from snowrecon_r162 import LANES

CUTOFF = 1798781722  # First Run 159 product, 0626c9266
CACHE162 = Path.home() / ".cache/snowrecon/r162"
CACHE163 = Path.home() / ".cache/snowrecon/r163"
OUTPUT = "docs/snowrecon_r163.json"
DETAIL = "docs/snowrecon_r163_ledger.json"


def restore_files():
    a = read(LEDGER)
    for k, h in {**a["holds"]["pins"], **a["pins"]}.items():
        suffix = ".png" if k.startswith("17/") else ""
        name = k.replace("/", "-") + suffix
        for f in (CACHE162 / name, D / name, files.get(k)):
            if f and f.exists() and sha(f.read_bytes()) == h:
                files[k] = f
                break
        else:
            raise ValueError(k)
    return a


def classify(path):
    if path is None:
        return dict(status="never requested")
    b = path.read_bytes()
    pixels = share(b)
    return dict(
        status="complete" if pixels == 65536 else "partial" if pixels else "empty",
        pixels=pixels,
        digest=sha(b),
        cacheUTC=datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
    )


def inventory163():
    a = restore_files()
    plan = a["holds"]["plan"]
    fresh = read(inp.R159)["tiles"]
    inventory = {}
    for k in sorted(a["holds"]["pins"]):
        f = files[k]
        v = inventory[k] = classify(f)
        v["prior"] = (
            "Run 162 retry"
            if k in plan["retry"]
            else (
                "Run 162 first request"
                if k in plan["uncached"]
                else "Run 159" if k in fresh else "prior cache"
            )
        )
        v["eligibleRetry"] = (
            v["status"] != "complete"
            and v["prior"] == "prior cache"
            and f.stat().st_mtime < CUTOFF
        )
    print(
        Counter(
            (v["status"], v["prior"], v["eligibleRetry"]) for v in inventory.values()
        )
    )
    write(T / "inventory163", inventory)


def graph_groups(v):
    adj = defaultdict(set)
    for i, j in v["edges"]:
        adj[i].add(j)
        adj[j].add(i)
    layer = {(i,) for i in range(len(v["ids"]))}
    for size in range(1, 6):
        for g in sorted(layer):
            if any("lo" not in v["samples"][i] for i in g):
                yield g
        if size < 5:
            layer = {
                tuple(sorted(g + (j,)))
                for g in layer
                for i in g
                for j in adj[i]
                if j not in g
            }


def window(g):
    return sorted(keys(geo(g)))


def parcel_window(z):
    g = geo(z)
    needed = window(z)
    if set(needed) - files.keys():
        return dict(keys=needed, missing=sorted(set(needed) - files.keys()))
    src = m.lidar.surface(g, masks=True)
    left, top, _, _ = m.lidar.tile_bounds(g, 17)
    mask = src[-1]
    void = {}
    for j in range(0, mask.shape[0], 256):
        for i in range(0, mask.shape[1], 256):
            count = int(mask[j : j + 256, i : i + 256].sum())
            if count:
                void[f"17/{left+i//256}/{top+j//256}"] = count
    return dict(keys=needed, coverage=src[2], void=void, inside=int(src[-2].sum()))


def endpoint_checks(a, gs):
    z = sh.union_all([gs[k] for k in a["continued"]["1"]["members"]])
    grid, tf, _, _ = raster(z)
    pts = lift.lattice(z.buffer(-10))
    h = heights(grid, tf, pts)
    out = {}
    for j in np.flatnonzero(~np.isfinite(h)):
        p = sh.Point(pts[j])
        u, v = ~tf * tuple(pts[j])
        col, row = math.floor(u - 0.5), math.floor(v - 0.5)
        pixels = []
        needed = set()
        for i, r in itertools.product([col, col + 1], [row, row + 1]):
            cell = sh.box(*(tf * (i, r)), *(tf * (i + 1, r + 1)))
            w, b, e, n = geo(cell).bounds
            l, t = map(int, m.core.tile_xy(n, w, 17))
            right, bottom = map(int, m.core.tile_xy(b, e, 17))
            ks = sorted(
                f"17/{x}/{y}" for x in range(l, right + 1) for y in range(t, bottom + 1)
            )
            needed.update(ks)
            pixels.append(dict(keys=ks, void=not np.isfinite(grid[r, i])))
        out[str(j)] = dict(point=point(p), keys=sorted(needed), cells=pixels)
    return out


def geometry(a):
    gs = {}
    for f in sorted(T.glob("01???")):
        gs.update(load(f.name))
    apply_remainders(gs, a["evidence"])
    keep = set(a["continued"]["1"]["members"])
    for v in a["subsets"].values():
        keep.update(v["ids"])
    for tag in ("gaps", "groups"):
        for g in a["scope"][tag].values():
            keep.update(g)
    for x in read(inp.R162)["cards"]:
        keep.update(x["members"])
    assert all(a["evidence"][k]["town"].startswith("01") for k in keep)
    return {k: local(gs[k]) for k in keep}


def census():
    a = restore_files()
    gs = geometry(a)
    save("geometry163", gs)
    groups = {}
    members = set()
    for k, v in a["subsets"].items():
        for g in graph_groups(v):
            ids = [v["ids"][i] for i in g]
            members.update(ids)
            groups[k.replace("/", "-") + "-" + "-".join(map(str, g))] = dict(
                block=k, members=ids
            )
    lots = {}
    for i, k in enumerate(sorted(members)):
        lots[k] = parcel_window(gs[k])
        if i % 50 == 0:
            print(i, len(members), flush=True)
    extra = {
        tag: {
            k: dict(parcel_window(sh.union_all([gs[i] for i in group])), members=group)
            for k, group in a["scope"][tag].items()
        }
        for tag in ("gaps", "groups")
    }
    ends = endpoint_checks(a, gs)
    assert (len(groups), len(ends), len(extra["gaps"]), len(extra["groups"])) == (
        28180,
        3,
        11,
        55,
    )
    for x in groups.values():
        x["keys"] = sorted(set().union(*(lots[i]["keys"] for i in x["members"])))
        # Include the entire rectangular native window for a joint profile.
        xx, yy = zip(*(map(int, t.split("/")[1:]) for t in x["keys"]))
        x["keys"] = [
            f"17/{i}/{j}"
            for i in range(min(xx), max(xx) + 1)
            for j in range(min(yy), max(yy) + 1)
        ]
        x["void"] = sorted(
            set().union(*(lots[i].get("void", {}) for i in x["members"]))
        )
        assert x["void"] or set(x["keys"]) - files.keys()
    allrows = [
        *groups.values(),
        *ends.values(),
        *extra["gaps"].values(),
        *extra["groups"].values(),
    ]
    used = set().union(*(x["keys"] for x in allrows))
    inv = read(T / "inventory163")
    print("keys", len(used), sorted(used - inv.keys())[:10], flush=True)
    for k in used - inv.keys():
        inv[k] = v = classify(files.get(k))
        if k in files:
            v["prior"] = "Run 159" if k in read(inp.R159)["tiles"] else "prior cache"
            v["eligibleRetry"] = (
                v["status"] != "complete"
                and v["prior"] == "prior cache"
                and files[k].stat().st_mtime < CUTOFF
            )
    inv = {k: inv[k] for k in sorted(used)}
    print(
        Counter((v["status"], v.get("eligibleRetry")) for v in inv.values()), flush=True
    )
    write(
        T / "classified",
        dict(keys=inv, lots=lots, subsets=groups, endpoints=ends, **extra),
    )


BEST = "20-42-55-65-71-94"


def replay():
    a = restore_files()
    tree, refs = network(a["pins"], files)
    gs = load("01404")
    apply_remainders(gs, a["evidence"])
    out = {}
    for k in [BEST] + [x["key"] for x in read(inp.R162)["cards"][:10]]:
        x = (
            a["trials"][k]
            if k == BEST
            else next(c["trial"] for c in read(inp.R162)["cards"] if c["key"] == k)
        )
        z = sh.union_all([local(gs[i]) for i in a["trials"][k]["members"]])
        y = detail(z, tree, refs)
        print(k, y["status"], y["actual"], y["return"]["median"], flush=True)
        for label in ("actual", "road", "margin"):
            assert abs(y[label] - x[label]) < 1e-7
        assert y["return"] == x["return"] and y["status"] == x["status"]
        out[k] = y
    write(T / "replay", out)


def plan(c, a):
    todo = {
        k
        for k, v in c["keys"].items()
        if v.get("eligibleRetry") or v["status"] == "never requested"
    }
    hits = defaultdict(Counter)
    for x in c["subsets"].values():
        b = x["block"]
        for t in set(x["keys"]) & todo:
            hits[t][b] += 1

    def rank(t):
        return min(
            [
                (
                    a["rows"][b]["band"],
                    -count,
                    not a["rows"][b]["view"]["clear"],
                    -a["rows"][b]["bound"],
                    t,
                )
                for b, count in hits[t].items()
            ]
            or [(999, 0, True, 0, t)]
        )

    return [
        dict(key=k, rank=rank(k), touch=sum(hits[k].values()), complete=0)
        for k in sorted(todo, key=rank)
    ]


def refresh():
    a = restore_files()
    c = read(T / "classified")
    log = plan(c, a)
    print(len(log), flush=True)
    assert len(log) <= 1500 and all(
        x["status"] != "never requested" for x in c["keys"].values()
    )
    CACHE163.mkdir(exist_ok=True)
    with patch.object(manager, "D", CACHE163):
        acquire([x["key"] for x in log])
    for row in log:
        k = row["key"]
        x = c["keys"][k]
        x["recheck"] = classify(files[k])
        row["changed"] = x["digest"] != x["recheck"]["digest"]
    print(Counter(x["changed"] for x in log))
    c["requests"] = log
    write(T / "checked", c)


def corridor(data, a):
    result = {}
    for tag, v in data["atlas"].items():
        for k, h, ha in v["unproven"]:
            x = a["rows"][k]
            assert x["missing"] and x["hi"] - x["lo"] == h
            assert not ha or h < 140
            result[tag + "/" + k] = dict(
                ha=ha,
                relief=h,
                gap=140 - h,
                road="unproven",
                outcome=(
                    "coarse relief below 140 m"
                    if h < 140
                    else "zero snow-qualified area"
                ),
                missing=x["missing"],
                span=x.get("length", x.get("hullBound")),
            )
    return result


def publish():
    a = read(LEDGER)
    d = read(inp.R162)
    c = read(T / "checked")
    assert all(
        not x["changed"] for x in c["requests"]
    ), "changed terrain requires new gate replay"
    assert read(T / "controls") == d["controls"]
    # Identical response bytes preserve every mask, so no new completion
    # is possible. Count actual in-lot dependencies separately from halo hits.
    affected = Counter(t for x in c["subsets"].values() for t in x["void"])
    for row in c["requests"]:
        row["insideVoidSets"] = affected[row["key"]]
        if not row["touch"]:
            row["rank"] = None
    c["replay"] = read(T / "replay")
    c["disk"] = (T / "disk").read_text().splitlines()
    c["screen"] = corridor(d, a)
    c["windows"] = []
    lookup = {}
    status = "unresolved (no DEM1A)"
    for tag in ("endpoints", "groups", "gaps"):
        for x in c[tag].values():
            assert x.get("void") or any(cell["void"] for cell in x["cells"])
            x["outcome"] = status
    for k, x in c["subsets"].items():
        pair = (tuple(x["keys"]), tuple(x["void"]))
        assert pair[1]
        if pair not in lookup:
            lookup[pair] = len(c["windows"])
            c["windows"].append(dict(keys=pair[0], void=pair[1]))
        c["subsets"][k] = [lookup[pair], status]
    c["fields"] = ["window index", "outcome"]
    c["members"] = {k.replace("/", "-"): x["ids"] for k, x in a["subsets"].items()}
    c["index"] = (
        "Each subset key is the block prefix followed by zero-based member indices. Window keys include the halo. Void keys have missing pixels inside lots."
    )
    c["sourceVoidKeys"] = sorted(affected)
    with patch.dict(LANES, {15: "10631a4f389777efc334b0f94e1a55729db42b3a"}):
        pool, c["lanes"] = lanes()
    if not c["lanes"][15]["pins"]:
        c["lanes"][15]["parentScope"] = 12
        c["lanes"][15][
            "scope"
        ] = "Honshu only, inherited lane 12 identities per scripts/snowrecon_b71_r15.md. No independent product at registration."
    assert not pool.intersection(a["evidence"])
    c["intersection"] = 0
    c["remainingNeverRequested"] = []
    c["noDEM1A"] = len(c["subsets"])
    write(DETAIL, c)
    data = {
        k: d[k]
        for k in (
            "atlas",
            "cards",
            "log",
            "blocks",
            "controls",
            "vertical",
            "trialCounts",
            "roadReviews",
        )
    }
    data.update(
        keys=c["keys"],
        requests=c["requests"],
        classes=Counter(x["status"] for x in c["keys"].values()),
        screen=c["screen"],
        legacy={k: c[k] for k in ("endpoints", "groups", "gaps")},
        noDEM1A=c["noDEM1A"],
        roadRequests=[],
        passes=[],
    )
    write(OUTPUT, inp.stamped(OUTPUT, data))
    print(data["classes"], len(c["windows"]), len(c["screen"]))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "step",
        choices=["inventory163", "census", "refresh", "controls", "replay", "publish"],
    )
    globals()[parser.parse_args().step]()
