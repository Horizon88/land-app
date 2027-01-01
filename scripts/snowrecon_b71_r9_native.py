"""Native terrain, gap accounting and exact continuation of the Run 140 fit queue."""

from snowrecon_b71_r9_scope import *
import snowrecon_b71_r8_native as n
import snowrecon_b71_r7_land as forest
import snowrecon_b71_r7_snow as snow
from collections import Counter

C9 = "docs/snowrecon_b71_r9_windows.json"
prior = read(C8)["rows"]
old = read(P + "_ledger.json")
cap = next(k for k, d in rows.items() if d["verdict"] == "unresolved (search cap)")
gaps = [k for k, d in rows.items() if d["verdict"] == "unresolved (void)"]
known = [k for k, d in rows.items() if d.get("parcel")]
xs = {x["id"]: x for x in points}


@lru_cache(None)
def here(k):
    f = n.here(k)
    return f if f.exists() else STORE / f.name


def setup():
    forest.guard = disk
    n.tiles.D = n.road.D = STORE
    n.tiles.locate = n.road.locate = n.native.locate = here
    v.h.location = here
    v.h.init()


def capped():
    setup()
    write(T / "snow", old["snow"])
    g = shape(prior[cap]["land"]["geometry"])
    src = v.source(g, v.tilekeys(g))
    lattice = v.m.free.lift.lattice

    def prep(poly):
        sh.prepare(poly)
        return lattice(poly)

    with patch.object(v.m.lidar, "resample", v.r3.masked), patch.object(
        v.m.free.lift, "lattice", prep
    ), patch.object(v.m.free, "CAP", 2367):
        fit = v.m.fit(g, src)
    lines = fit["lines"]
    assert len(lines) == 2367 and lines[:1000] == [t["lift"] for t in old["trials"][cap]]
    for start in range(1000, 2367, 200):
        batch = lines[start : start + 200]
        out = T / ("batch" + str(start))
        if not out.exists():
            trials = n.native.trial(g, src, batch, False, core.local_crs(g))
            for t in trials:
                t["index"] += start
            write(out, dict(lines=batch, votes=trials))
        votes = read(out)["votes"]
        print(start, len(batch), Counter(t["status"] for t in votes), flush=True)
        if any(t["status"] == "road pending" for t in votes):
            break


def baseline():
    setup()
    for k in known + gaps:
        d = rows[k]
        missing = [key for key in d["keys"] if not here(key).is_file()]
        assert not missing, missing
        assert all(hashfile(here(key)) == old["pins"][key] for key in d["keys"])
        if k in known:
            g = shape(prior[k]["land"]["geometry"])
            src = v.source(g, v.tilekeys(g))
            vote = n.native.trial(g, src, [d["lift"]], False, core.local_crs(g))[0]
            assert vote["drops"] == d["vote"]["drops"]
            road = n.road.nearest(vote["base"]["point"])
            assert road["exact"] and road["m"] == d["road"]["m"]
            print(k, vote["median"], vote["p25"], road["m"], flush=True)
        else:
            out = T / ("gap" + k)
            if not out.exists():
                r = n.native.measure(dict(xs[k], window=prior[k]["window"]), prior[k]["land"])
                assert r["valid"] == d["valid"] and r["pixels"] == d["pixels"]
                write(out, r)
    assert old["yuzawa"]["top"][0]["relief"] == 134.76
    assert all(r[3] <= 134.76 for r in old["yuzawa"]["audit"] if r[2] >= 300)


if __name__ == "__main__":
    capped()
    baseline()


def fetch9():
    setup()
    jobs = []
    for k, d in read(T / "hills").items():
        g = shape(d["window"])
        if n.extent(core.to_metres(g, core.local_crs(g))) >= 300:
            jobs.extend(v.tilekeys(g))
    for k, b in read(P + "_lots.json").items():
        g = [shape(t["geometry"]) for t in b["lots"].values() if not t["stop"]]
        if g:
            jobs += v.tilekeys(sh.union_all(g))
    print(len(set(jobs)), flush=True)
    n.tiles.acquire(jobs)


def snow9():
    setup()
    with patch.object(
        snow, "seeds", lambda: [dict(xs[k], window=h["window"]) for k, h in read(T / "hills").items()]
    ):
        snow.build_snow()
    s = read(T / "snow")
    for e, d in old["snow"]["values"].items():
        s["values"][e].update(d)
    s["pins"].update(old["snow"]["pins"])
    write(T / "snow", s)


def one(k, d):
    site = dict(xs[k], window=d["window"])
    land = d["land"]
    g = shape(site["window"])
    if not land["geometry"]:
        return dict(id=k, verdict="no remaining footprint", reason="all land masked")
    left = shape(land["geometry"])
    length = n.extent(core.to_metres(left, core.local_crs(g)))
    if length < 300:
        return dict(
            id=k,
            verdict="unresolved (3 km hillside limit)",
            reason="10 m inset still too short",
            actual=length,
            limit=300,
            unit="m",
            margin=300 - length,
            relative=(300 - length) / 300,
        )
    missing = [t for t in v.tilekeys(g) if not here(t).exists()]
    if missing:
        return dict(id=k, verdict="unresolved (missing tiles)", reason="DEM1A missing", missing=missing)
    return n.native.measure(site, land)


def run():
    setup()
    for k, d in read(C9)["rows"].items():
        if (T / k).exists():
            continue
        print(k, flush=True)
        a = one(k, d)
        write(T / k, a)
        print(a["verdict"], a.get("reason"), flush=True)


def deficit(t):
    choices = [
        (field, t[field], limit, unit)
        for field, limit, unit in (("median", 150, "m"), ("p25", 135, "m"), ("votes", 12, "votes"))
        if t[field] < limit
    ]
    if t["status"] == "snow":
        choices = [("snow", t["base"]["cm"], t["base"]["required"], "cm")]
    return max((n.native.miss({}, *a) for a in choices), key=lambda d: d["relative"])


def finish_cap():
    setup()
    d = rows[cap]
    batches = [read(T / ("batch" + str(start))) for start in range(1000, 2367, 200)]
    previous = old["trials"][cap]
    votes = [t["metrics"] for t in previous] + [t for b in batches for t in b["votes"]]
    lines = [t["lift"] for t in previous] + [t for b in batches for t in b["lines"]]
    print(Counter(t["status"] for t in votes))
    assert len(votes) == len(lines) == 2367 and not any(t["status"] == "road pending" for t in votes)
    candidates = [t for t in votes if t["status"] == "return"]
    best = min(candidates, key=lambda t: deficit(t)["relative"])
    i = best["index"]
    g = shape(prior[cap]["land"]["geometry"])
    replay = n.native.trial(g, v.source(g, v.tilekeys(g)), [lines[i]], False, core.local_crs(g))[0]
    assert replay["drops"] == best["drops"]
    replay["index"] = i
    write(
        T / "capResult",
        dict(
            d,
            **deficit(best),
            fit=dict(d["fit"], capped=False),
            vote=replay,
            lift=lines[i],
            selected=i,
            blocks=[len(b["votes"]) for b in batches]
        ),
    )


def roads9():
    setup()
    sites = [read(T / k) for k in read(C9)["rows"]]
    d = read(T / "capResult")
    d["reference"] = d["vote"]["base"]
    n.road.roads([t for t in sites if "reference" in t] + [d])


def replay9():
    setup()
    census = read(C9)["rows"]
    trials = [read(T / k) for k in census]
    selected = sorted((d for d in trials if d["verdict"] == "fail"), key=lambda d: d["relative"])[
        :10
    ] + [d for d in trials if d["verdict"] == "road pending"]
    checks = {}
    for d in selected:
        k = d["id"]
        fresh = one(k, census[k])
        assert fingerprint(fresh) == fingerprint(d), k
        checks[k] = fingerprint(fresh)
        print(k, flush=True)
    write(T / "replay", checks)


def replay_parent():
    setup()
    checks = {}
    for k, h in old["replay"].items():
        p = prior[k]
        fresh = n.run_one(dict(xs[k], window=p["window"]), p["land"])
        assert fingerprint(fresh) == h, k
        checks[k] = h
    write(T / "parentReplay", checks)


def gap_shapes():
    from rasterio.features import shapes

    setup()
    hills = read(C9)["rows"]
    masks = {}
    for k in list(hills) + gaps:
        d = read(T / (k if k in hills else "gap" + k))
        if d.get("valid") == d.get("pixels"):
            continue
        p = hills.get(k, prior[k])
        g = shape(p["land"]["geometry"])
        grid, tf, _ = v.source(shape(p["window"]), d["keys"])
        mask = v.r3.geometry_mask(
            [core.to_metres(g, 3857)], grid.shape, tf, invert=True, all_touched=True
        ) & ~np.isfinite(grid)
        assert int(mask.sum()) == d["pixels"] - d["valid"]
        polys = [shape(a) for a, _ in shapes(mask.astype("uint8"), mask=mask, transform=tf)]
        masks[k] = mapping(
            core.from_metres(sh.union_all(polys).intersection(core.to_metres(g, 3857)), 3857)
        )
    write(T / "voids", masks)
