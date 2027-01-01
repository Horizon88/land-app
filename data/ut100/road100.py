"""Replay the historical Summit block with the road test at the actual return end."""

from budget100 import bounded
from native92 import *
from paths100 import sweep
from summit97 import ids
from rules97 import require_hold
from itertools import combinations
from publish88 import decision
from summary76 import meter
from check_snowrecon_story import safe
import shutil

D = Path("data/ut100")
old = read("data/ut97/review.json")


def groups():
    for nlot in (1, 2, 3):
        for keys in combinations(sorted(old["lots"]), nlot):
            if nlot > 1 and not all(
                any(
                    e["connected"]
                    and e["shared_m"] > 0
                    and "UT|Summit|" + e["parcel"] in keys
                    for e in old["lots"][k]["neighbours"]
                )
                for k in keys
            ):
                continue
            yield "UT|Summit|" + "+".join(k.split("|")[-1] for k in keys), keys


def run(reverse=False):
    require_hold(old["rule10"])
    measure.W = Path(".west/ut71")
    lidar.W = mosaic.W = edges.W = W
    geo = {
        k: transform(
            project(4326, 32612), sh.geometry.shape(old["options"][k]["outline"])
        )
        for k in old["lots"]
    }
    # Restore shared boundaries at source precision for unions only.
    raw = get_geo("Summit", ids)
    for k, g in geo.items():
        if not any(q["area_m2"] for q in old["lots"][k]["boundaries"].values()):
            a = raw[k.split("|")[-1]]
            assert a.symmetric_difference(g).area < 0.1
            geo[k] = a
    roads = measure.roads(sh.union_all(list(geo.values())))
    tree = sh.STRtree(sh.get_parts(roads))
    urls = sorted(
        {w["url"] for k in geo for w in old["options"][k]["lidar"]["grid"]["windows"]}
    )
    jobs = {}
    for k, keys in groups():
        if k in old["options"] and "lidar" not in old["options"][k]:
            continue
        if k in old["options"]:
            p = transform(
                project(4326, 32612), sh.geometry.shape(old["options"][k]["outline"])
            )
        else:
            p = sh.union_all([sh.set_precision(geo[j], 0.0001) for j in keys])
            if p.geom_type != "Polygon":
                write(
                    stem(k).with_suffix(".skip"),
                    dict(parts=keys, status="disconnected after clipping"),
                )
                continue
        jobs[k] = p
    print("jobs", len(jobs), flush=True)
    tr = access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [
            (
                "ut100",
                [
                    [
                        k,
                        None,
                        None,
                        sh.geometry.mapping(transform(project(32612, 4326), p)),
                    ]
                    for k, p in jobs.items()
                ],
            )
        ],
    )
    with ThreadPoolExecutor(4) as pool:
        for k in (reversed(jobs) if reverse else jobs):
            p = jobs[k]
            f = stem(k).with_suffix(".result")
            if f.exists():
                continue
            parts = ["UT|Summit|" + i for i in k.split("|")[-1].split("+")]
            g = transform(project(32612, 4326), p)
            fit = gate.site_fit(g)
            assert fit["status"] == "qualified"
            folder = W / ("reverse100" if reverse else "block100")
            prev = old["options"].get(k)
            products = (
                [v["url"] for v in prev["lidar"]["grid"]["windows"]] if prev else urls
            )
            mosaic.acquire(folder.name, p, products, pool)
            grid = read(folder / "block.info")
            assert grid["missing"] == 0
            if prev:
                assert grid == prev["lidar"]["grid"], k
            x, _, _, y = grid["bounds"]
            t = rasterio.transform.from_origin(x, y, 1, 1)
            nw = n.nw
            route = nw.a.route
            original = route.ascent
            steep = route.terrain.steep_runs
            blocked = None
            line = None

            def remember(*a, **kw):
                nonlocal blocked
                length, blocked = steep(*a, **kw)
                return length, blocked

            def descent(edges, z, slope, floor):
                nonlocal line, audit
                if line is None:
                    line, audit = sweep(
                        edges, z, slope, floor, t * route.Affine.scale(3), tree
                    )
                return line

            audit = {}

            def avoid(edges, z, start, end, limit):
                a, b, _, _ = edges
                d = (b - a) % z.shape[1]
                dx = np.where(d == z.shape[1] - 1, -1, d)
                valid = ~(
                    blocked.flat[a]
                    | blocked.flat[b]
                    | blocked.flat[a + dx]
                    | blocked.flat[b - dx]
                )
                return original(tuple(v[valid] for v in edges), z, start, end, limit)

            with patch.object(route, "descent", descent), patch.object(
                route.terrain, "steep_runs", remember
            ), patch.object(route, "ascent", avoid):
                r = nw.measure(
                    folder,
                    k[3:],
                    g,
                    np.load(folder / "block.npy", mmap_mode="r"),
                    t,
                    roads,
                )
            assert (
                r["fit"]["floor_m"] == fit["floor_m"]
                and r["return_m"] == audit["selected"]["return_m"]
            )
            gates = r["gates"]
            inputs = dict(
                drop=r["relief_m"],
                road_m=audit["selected"]["road_m"],
                steep_sustained=not gates["steep"]["pass"],
                return_15_25_m=r["return_m"],
                transport=bool(r["routes"]["cat"]["line"]),
                vert_above_floor_m=gates["floor"]["value"],
                ski_ac_above_floor=gates["floor"]["ski_ac"],
                models={gate.us.CFG["active"]: dict(days_without_refill=r["days"])},
            )
            l = dict(
                inputs=inputs,
                gates=gate.us.evaluate(inputs)["gates"],
                grid=grid,
                safe={a: v["clear"] for a, v in r["routes"].items()},
                steep_pct=r["steep_pct"],
                longest_m=r["steep_max_run_m"],
                exposure=r["exposure"],
            )
            v = dict(
                parts=parts,
                fit=fit,
                travel=travel(tr, k),
                land="unresolved",
                status="held (rule 10)",
                candidate=False,
                outline=sh.geometry.mapping(g),
                lidar=l,
                footprint_road_m=r["road_m"],
                audit=audit,
                routes={a: r["routes"][a] for a in ("return", "cat")},
            )
            v["terrain"] = decision(l, v, old["lots"])
            safe(v)
            write(f, v)
            print(k, v["terrain"], audit, flush=True)
            shutil.rmtree(folder)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
