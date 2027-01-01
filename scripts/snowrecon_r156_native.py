"""Replay original diagnostics and test unique unmeasured additions offline."""

from snowrecon_r156_growth import *
import snowrecon_hok_b71_r2_measure as sight
import snowrecon_r146 as batch
import snowrecon_r145_measure as lift
from functools import lru_cache
from time import monotonic

d = read(T / "census")
m.native = lambda k: path("/".join(map(str, k)))
batch.load = m.load
m.load.cache_clear()
raw = lru_cache(24)(batch.raw.__wrapped__)


def src(g):
    return raw(m.lidar.tile_bounds(g, 17))


def heights(g):
    z, tf, _ = src(g)
    mask = r3.geometry_mask(
        [core.to_metres(g, 3857)], z.shape, tf, invert=True, all_touched=True
    )
    v = z[mask]
    return dict(
        low=float(np.nanmin(v)) if np.isfinite(v).any() else None,
        high=float(np.nanmax(v)) if np.isfinite(v).any() else None,
        missing=int((~np.isfinite(v)).sum()),
        pixels=len(v),
    )


def test(g):
    cap = []
    search = m.free.lift.search

    def capture(*args, **kw):
        value = search(*args, **kw)
        if "xy" in value[1]:
            xy = np.array(value[1]["xy"])
            cap.append(
                (
                    sh.get_coordinates(geo(sh.LineString(xy))).tolist(),
                    float(args[1](xy)[0]),
                )
            )
        return value

    with patch.object(m.free.lift, "search", capture):
        fit = m.fit(g, src(g))
    if fit.get("lines"):
        out = measure(g, keys(g))
        return dict(gate="profile", result=out)
    z = dict(
        gate=fit.get("constraint", fit.get("reason", fit.get("pending"))),
        margin=fit.get("margin"),
        limit=fit.get("limit"),
        actual=fit.get("actual"),
    )
    if cap:
        z.update(line=cap[-1][0], base_m=cap[-1][1])
    if fit.get("attempt"):
        z.update(line=fit["attempt"]["line"], base_m=fit["attempt"]["base_m"])
    return z


def seed_measure():
    manifest = {k: digest(path(k)) for i in d["parcels"] for k in keys(gs[i])}
    for i, p in d["parcels"].items():
        p.update(heights(gs[i]))
    values = depths({k for x in seeds.values() for k in x["mesh"]})
    items = []
    for h, x in seeds.items():
        g = shapes[h]
        z = test(g)
        assert z["gate"] == x["gate"] and z["margin"] == x["margin"], (h, z, x)
        pt = z["line"][0]
        z["snow"] = m.snow(pt, z["base_m"], "Shiribeshi", values)
        assert z["snow"]["live"] == "pass"
        z["road"] = rep.road(pt, manifest, False)
        z.update(heights(g))
        d["rows"][h].update(z)
        items.append(dict(base=list(local(sh.Point(pt)).coords[0]), z=z["base_m"]))
    dump(T / "triples", items)
    sight.views()
    for h, v in zip(seeds, read(T / "ranked")):
        d["rows"][h]["view"] = v["view"]
    d["pins"] = manifest
    dump(T / "measured", d)
    print(Counter(x["road"]["exact"] for x in d["rows"].values()))


def steep(g):
    z, tf, inside = r3.masked(g, *src(g)[:2], 3)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
    mask = inside & (slope > 35)
    n = int((inside & np.isfinite(slope)).sum())
    return dict(
        steepShare=int(mask.sum()) / n if n else None,
        longestM=float(m.lidar.terrain.steep_runs(z, mask, 3)[0]),
        unknown=int(inside.sum()) - n,
    )


def grow():
    data = read(T / "measured")
    rows = data["rows"]
    order = sorted(
        seeds,
        key=lambda h: (
            seeds[h]["margin"],
            int(seeds[h]["km"] // 10),
            not rows[h]["view"]["clear"],
            h,
        ),
    )
    prior = {
        tuple(sorted(ids[j] for j in x["group"])): i
        for i, x in enumerate(read(inp.R145)["ledger"])
    }
    done = {}
    for h in order:
        row = rows[h]
        for k, add in sorted(
            row["growth"].items(),
            key=lambda p: (
                len(p[1]),
                -max(data["parcels"][i]["high"] or 0 for i in p[1]),
            ),
        ):
            if k in done:
                continue
            f = T / ("trial" + k)
            x = data["sets"][k]
            g = sh.union_all([gs[i] for i in x["lots"]])
            assert few.c.digest(g) == k
            if not f.exists():
                if x["previous"] is not None:
                    w = b["ledger"][x["previous"]]
                    z = dict(
                        gate=w[4],
                        margin=w[5],
                        limit=w[6],
                        actual=w[7],
                        source="146/" + str(x["previous"]),
                    )
                elif tuple(x["lots"]) in prior:
                    z = dict(
                        gate="prior145", source="145/" + str(prior[tuple(x["lots"])])
                    )
                else:
                    z = test(g)
                z.update(steep(g))
                dump(f, z)
            done[k] = read(f)
            if len(done) % 200 == 0:
                print(len(done), Counter(x["gate"] for x in done.values()), flush=True)
    dump(T / "trials", done)
    print(len(done), Counter(x["gate"] for x in done.values()))


if __name__ == "__main__":
    seed_measure()
    grow()
