"""Replay distinct downhill endpoints on prior native terrain."""

from pathlib import Path
import ast, hashlib, json, subprocess
import numpy as np
import rasterio as rio
from rasterio.warp import reproject, Resampling
from rasterio.features import geometry_mask
from snowrecon_wy107 import nw, b, u, edge, wy, old, sh, transform, gate, read, save
from snowrecon_field102 import permitted_footprint

D = Path("data/snowrecon_us_stops110")
DOC = Path("docs/snowrecon_us/stops110")
W = Path("/tmp/wy110")
PIN = "10f52814ff60190a99c28af57d9b6ba36bfd4e67"
MT = "06060209101010000"
rt = gate.rt


def source(path):
    return subprocess.check_output(["git", "show", PIN + ":" + path])


def pinned(path):
    return json.loads(source("docs/snowrecon_us/" + path + ".json"))


def data(name):
    return read(Path("data/snowrecon_us_" + name + ".json"))


def targets():
    return {
        k: x
        for f in ("interior80/native", "coverage88/WY-terrain", "private90/WY-terrain")
        for k, x in data(f).items()
        if x.get("measurement") and near(x["measurement"]) and x.get("status") != "floor_near_miss"
    }


def acquire():
    W.mkdir(exist_ok=True)
    nw.guard = u.guard
    b.W = W
    keys = sorted({i for k in targets() for i in k.split("+")})
    if not (W / "shapes").exists():
        rows = b.get(W, where="parcelnb IN (" + ",".join(map(repr, keys)) + ")", fields="parcelnb")
        assert len(rows) == len(keys)
        save(W / "shapes", {b.pid(a): g.wkb_hex for a, g in rows})
    lots = {k: sh.from_wkb(v) for k, v in read(W / "shapes").items()}
    for k, x in [(MT, pinned("mt96/options")[MT]), *targets().items()]:
        nw.W = W / k
        nw.W.mkdir(exist_ok=True)
        if (nw.W / "proof").exists():
            continue
        if k == MT:
            g = sh.geometry.shape(pinned("reach109/upper-polygons")[k])
            url = x["native"]["windows"][-1]["url"]
        else:
            g = sh.union_all([lots[i] for i in k.split("+")])
            url = x["tiles"][0]["url"]
        print(k, g.bounds, url, flush=True)
        proof = wy.native_window(nw.W, dict(downloadURL=url), g)
        assert proof
        save(nw.W / "proof", proof)
        save(nw.W / "dem", dict(items=[dict(downloadURL=url)]))


def layers():
    b.W = W
    nw.guard = u.guard
    w = W / "details"
    w.mkdir(exist_ok=True)
    for i, h in read(W / "shapes").items():
        if (w / i).exists():
            continue
        g = sh.from_wkb(h)
        p = edge.polygon(transform(edge.xy, g))
        pad = b.reg.a.clip(b.maps()["public"], p)
        parts = b.v.agency(w, g.envelope.buffer(0.001).bounds, i)
        sma = transform(edge.xy, sh.union_all([s for _, s in parts]))
        kept, checks = permitted_footprint(p, dict(pad=pad, sma=sma))
        print(i, checks, flush=True)
        save(
            w / i,
            dict(
                kept=transform(edge.ll, kept).wkb_hex,
                historical=transform(edge.ll, p.difference(pad).difference(sma)).wkb_hex,
                checks=checks,
            ),
        )


def engine():
    # Load only the pure search functions from the pinned lane. The data loader
    # in that commit expects a specific Gallatin scratch tree.
    tree = ast.parse(source("scripts/snowrecon_sweep109.py"))
    tree.body = [
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name in ("highest", "gate", "base_angle")
    ]
    ns = {"np": np}
    exec(compile(tree, PIN, "exec"), ns)
    return ns


def stops(z, t, p, roads, floor):
    method = engine()
    mask = geometry_mask([p], z.shape, t, invert=True)
    assert np.isfinite(z[mask]).all() and t.a == 3
    angle = method["base_angle"](z)
    a, d, _, grade = rt.links(z, mask, p, t)
    band = (angle >= 15) & (angle <= 25)
    ok = band.flat[a] & band.flat[d] & (abs(grade) >= 15) & (abs(grade) <= 25)
    high = np.where(grade[ok] > 0, d[ok], a[ok])
    low = np.where(grade[ok] > 0, a[ok], d[ok])
    start, parent = method["highest"](z, high, low)
    ends = np.unique(low)
    top = start[ends]
    drops = z.flat[top] - z.flat[ends]
    xy = rt.coords(t, ends, z.shape)
    tree = sh.STRtree(sh.get_parts(roads))
    idx, dist = tree.query_nearest(sh.points(xy), all_matches=False, return_distance=True)
    assert np.array_equal(idx[0], np.arange(len(ends)))
    eligible = method["gate"](drops, dist)

    def best(allowed, order):
        if not allowed.any():
            return None
        j = np.flatnonzero(allowed)[np.argmin(order[allowed])]
        return dict(
            drop_m=float(drops[j]),
            road_m=float(dist[j]),
            start_cell=int(top[j]),
            stop_cell=int(ends[j]),
        )

    return dict(
        endpoints=len(ends),
        qualifying=int((drops >= 150).sum()),
        within=int(eligible.sum()),
        above_within=int((eligible & (z.flat[top] >= floor)).sum()),
        longest=best(drops > 0, -drops),
        inside=best(dist <= 1000, -drops),
        closest=best(drops >= 150, dist),
        best=best(eligible, -drops),
        private_access="unresolved",
        vertical_m=max(0, float(z[mask].max()) - max(floor, float(z[mask].min()))),
        relief_m=float(np.ptp(z[mask])),
    )


def route_grid(z, t, epsg):
    z3 = np.empty((z.shape[0] // 3, z.shape[1] // 3), np.float32)
    t3 = t * rt.Affine.scale(3)
    reproject(
        z,
        z3,
        src_transform=t,
        dst_transform=t3,
        src_crs=epsg,
        dst_crs=epsg,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    return z3.astype(float), t3


def controls():
    import snowrecon_cal74 as cal

    k = MT
    g = sh.geometry.shape(pinned("reach109/upper-polygons")[k])
    info = pinned("mt96/options")[k]["native"]
    x, y, X, Y = info["bounds"]
    t = rio.transform.from_origin(x, Y, 1, 1)
    z = np.full((Y - y, X - x), np.nan, np.float32)
    with rio.open(next((W / k).glob("*.tif"))) as ds:
        win = rio.windows.Window(*info["windows"][-1]["window"])
        reproject(
            ds.read(1, window=win, masked=True).filled(np.nan),
            z,
            src_transform=ds.window_transform(win),
            src_crs=ds.crs,
            dst_crs=info["epsg"],
            dst_transform=t,
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=Resampling.nearest,
        )
    assert hashlib.sha256(z.tobytes()).hexdigest() == info["sha256"]
    ref = pinned("reach109/layouts")[k]
    epsg, p, _ = rt.project(nw.n.row(k, g))
    mt = stops(*route_grid(z, t, epsg), p, nw.n.roads(g, g.centroid.x), ref["fit"]["floor_m"])
    print(mt, flush=True)
    assert mt["best"]["drop_m"] == 157.9189453125 and mt["best"]["road_m"] == 784.0867941459047
    cal.init()
    plots = cal.sg.eligible()
    p = sh.union_all([plots[i] for i in ["base", "north", "west"]])
    z, t = cal.sg.grid()
    x, y, X, Y = p.buffer(15).bounds
    a, b0 = map(int, ~t * (x, Y))
    c, d = map(int, ~t * (X, y))
    sg = stops(
        z[b0 : d + 1, a : c + 1],
        t * rt.Affine.translation(a, b0),
        p,
        sh.union_all(list(cal.sg.co.lines(cal.sg.ZONE))),
        2236.420707153126,
    )
    print(sg, flush=True)
    assert sg["longest"]["drop_m"] == 482.558837890625
    save(W / "controls", dict(MT96=mt, SweetGrass=sg, pin=PIN))


ROOT = DOC.parent
FIRST = "WY-0AD50D891F55E625"


def extra():
    xs = read(ROOT / "wy101/summary.json")["native"]
    return {x["id"]: x for x in xs if near(x["measurement"])}


def more():
    import snowrecon_overlap105 as prior

    nw.guard = u.guard
    w = W / "more"
    w.mkdir(exist_ok=True)
    if not (w / "all").exists():
        keys = sorted({i for x in extra().values() for i in x["lots"]})
        save(w / "all", {k: g.wkb_hex for k, g in prior.export(w, b.URL, "parcelnb", keys).items()})
    lots = {k: sh.from_wkb(g) for k, g in read(w / "all").items()}
    for k, x in [
        (FIRST, read(ROOT / "inholdings70/cards.json")["layouts"][FIRST]),
        *extra().items(),
    ]:
        nw.W = W / k
        nw.W.mkdir(exist_ok=True)
        if (nw.W / "proof").exists():
            continue
        if k == FIRST:
            g = sh.geometry.shape(data("inholdings70/footprints")[k])
            urls = list(x["native"])
        else:
            g = transform(edge.ll, sh.union_all([lots[i] for i in x["lots"]]))
            urls = [
                proof["url"]
                for proof, win in zip(x["proofs"], x["grid"]["windows"])
                if win["cells"]
            ]
        proofs = []
        for url in urls:
            print(k, url, flush=True)
            proof = wy.native_window(nw.W, dict(downloadURL=url), g)
            assert proof
            proofs.append(proof)
        save(nw.W / "proof", proofs)
        save(nw.W / "dem", dict(items=[dict(downloadURL=url) for url in urls]))


def more_layers():
    w = W / "more"
    nw.guard = u.guard
    ref = data("wy101/verified")
    for i, h in read(w / "all").items():
        if (w / i).exists():
            continue
        p = sh.from_wkb(h)
        pad = b.reg.a.clip(b.maps()["public"], p)
        sma = sh.union_all(
            [
                transform(edge.xy, g)
                for _, g in b.v.agency(w, transform(edge.ll, p.buffer(10).envelope).bounds, i)
            ]
        )
        assert all(ref[i]["layers"][s]["area_m2"] == 0 for s in ["state", "county"])
        kept, checks = permitted_footprint(p, dict(pad=pad, sma=sma))
        print(i, checks, flush=True)
        save(
            w / i,
            dict(
                kept=kept.wkb_hex,
                historical=p.difference(pad).difference(sma).wkb_hex,
                checks=checks,
            ),
        )


def historical_union():
    w = W / "more"
    private = old.union()
    for i, h in read(w / "all").items():
        p = sh.from_wkb(h)
        parts = b.v.agency(w, transform(edge.ll, p.buffer(10).envelope).bounds, i)
        sma = sh.union_all([transform(edge.xy, g) for _, g in parts])
        shape = edge.polygon(old.clip(private, p)).difference(sma)
        meta = read(w / i)
        meta["historical"] = shape.wkb_hex
        save(w / i, meta)


def first():
    k = FIRST
    d = read(ROOT / "inholdings70/cards.json")["layouts"][k]
    info = d["grid"]
    x, y, X, Y = info["bounds"]
    t = rio.transform.from_origin(x, Y, 1, 1)
    z = np.full((Y - y, X - x), np.nan, np.float32)
    with rio.open(next((W / k).glob("*.tif"))) as ds:
        win = rio.windows.Window(*info["windows"][0]["window"])
        reproject(
            ds.read(1, window=win, masked=True).filled(np.nan),
            z,
            src_transform=ds.window_transform(win),
            src_crs=ds.crs,
            dst_crs=info["epsg"],
            dst_transform=t,
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=Resampling.nearest,
        )
    assert hashlib.sha256(z.tobytes()).hexdigest() == info["sha256"]
    g = sh.geometry.shape(data("inholdings70/footprints")[k])
    epsg, p, _ = rt.project(nw.n.row(k, g))
    fit = nw.snow(g)
    m = d["lidar"]
    r = stops(*route_grid(z, t, epsg), p, nw.n.roads(g, g.centroid.x), fit["floor_m"])
    print(r, m["return_m"], flush=True)
    assert r["longest"]["drop_m"] == m["return_m"] and fit["floor_m"] == m["fit"]["floor_m"]
    for mode in ["kept", "historical"]:
        save(
            W / k / mode,
            dict(
                fit=fit,
                grid=info,
                sha256=info["sha256"],
                stops=r,
                layers={d["lots"][0]: d["details"][d["objects"][0]]["sources"]},
            ),
        )


def replay():
    old.p.W = W
    for k, x in {**targets(), **extra()}.items():
        nw.W = W / k
        if not (nw.W / "proof").exists():
            continue
        legacy = k in targets()
        lots = {i: read(W / ("details" if legacy else "more") / i) for i in k.split("+")}
        for mode in ["historical", "kept"]:
            g = sh.union_all([sh.from_wkb(r[mode]) for r in lots.values()])
            if not legacy:
                g = transform(edge.ll, g)
            fit = nw.snow(g)
            if mode == "historical":
                z, t, grid = nw.grid(nw.W, {k: g})
                assert grid["bounds"] == x["grid"]["bounds"]
                assert [v for v in x["grid"]["windows"] if v["cells"]] == grid["windows"]
                sig = hashlib.sha256(z.tobytes()).hexdigest()
                z3, t3 = route_grid(z, t, grid["epsg"])
                (nw.W / "block.npy").unlink()
            epsg, p, _ = rt.project(nw.n.row(k, g))
            assert epsg == grid["epsg"]
            roads = old.p.road_lines(g)
            r = stops(z3, t3, p, roads, fit["floor_m"])
            m = x["measurement"]
            print(
                k,
                mode,
                fit == m["fit"],
                r["longest"],
                m["return_m"],
                r["vertical_m"],
                m["vertical_m"],
                flush=True,
            )
            assert fit == m["fit"] and r["longest"]["drop_m"] >= m["return_m"]
            if mode == "historical":
                assert r["vertical_m"] == m["vertical_m"] and r["relief_m"] == m["relief_m"]
            save(
                nw.W / mode,
                dict(
                    fit=fit,
                    grid=grid,
                    sha256=sig,
                    stops=r,
                    layers={i: v["checks"] for i, v in lots.items()},
                ),
            )


def metrics(m):
    gates = m.get("gates") or {}
    return dict(
        return_m=m.get("return_m"),
        vertical_m=m.get("vertical_m"),
        relief_m=(
            m.get("relief_m")
            if m.get("relief_m") is not None
            else gates.get("vertical", {}).get("value")
        ),
        road_m=m.get("road_m"),
        days=m.get("days"),
        misses=sorted(k for k, g in gates.items() if g.get("pass") is False),
    )


def near(m):
    v = metrics(m)
    r = v["return_m"]
    return (
        r is not None
        and (
            120 <= r <= 150
            or (
                r >= 150
                and v["misses"] == ["road"]
                and v["road_m"] is not None
                and 1000 < v["road_m"] <= 2500
            )
        )
    ) or any(n is not None and abs(n - 150) <= 20 for n in [v["vertical_m"], v["relief_m"]])


RESORT = "not a lead: resort or club land"


def sources():
    for pr, path in [(549, "inholdings70/cards"), (591, "west79/report")]:
        for k, x in read(ROOT / (path + ".json"))["layouts"].items():
            if k.startswith("WY") and x.get("lidar"):
                yield "WY", pr, k, x, x["lidar"]
    land = data("interior80/land")["layouts"]
    for k, x in data("interior80/native").items():
        yield "WY", 595, k, land[k], x["measurement"]
    for region, pr, path in [
        ("WY", 615, "carbon86/context"),
        ("WY", 623, "coverage88/WY-terrain"),
        ("EOR", 623, "coverage88/OR-terrain"),
        ("WY", 638, "private90/WY-terrain"),
        ("EOR", 638, "private90/OR-terrain"),
        ("OR Cascades", 647, "absaroka93/layouts"),
        ("OR Cascades", 654, "warners96/layouts"),
        (None, 674, "overlap105/native"),
    ]:
        for k, x in data(path).items():
            yield region or x["region"], pr, k, x, x.get("measurement")
    for x in read(ROOT / "wy101/summary.json")["native"]:
        yield "WY", 667, x["id"], x, x["measurement"]


def population():
    rows = []
    for region, pr, k, x, m in sources():
        status = x.get("status") or x.get("outcome")
        rule = x.get("rule10")
        if not isinstance(rule, str):
            rule = status if pr == 549 else "unresolved"
        fit = (m or {}).get("fit") or x.get("fit") or {}
        if RESORT in (rule, status):
            reason = RESORT
        elif region == "NV":
            reason = "ownership_unverified"
        elif status in ("floor_near_miss", "no_R0_floor") or fit.get("n") == 5:
            reason = status or "floor_near_miss"
        elif not m:
            reason = status or "unresolved"
        elif near(m):
            reason = "replay"
        else:
            reason = "outside bands"
        row = dict(
            region=region,
            pr=pr,
            id=k,
            lots=x.get("lots") or k.removeprefix("drop-").removeprefix("trim-").split("+"),
            reason=reason,
            source_status=status,
            rule10=rule,
            n=fit.get("n"),
            r2=fit.get("r2"),
            measured=bool(m),
            **metrics(m or {})
        )
        if reason == "replay":
            row.update(
                getting_there_km=x["getting_there_km"],
                built_on=x.get("built_on", x.get("development", {}).get("built_on")),
                high_value=x.get("high_value"),
                steep_pct=m.get("steep_pct"),
                steep_max_run_m=m.get("steep_max_run_m"),
            )
            if pr == 549:
                row["high_value"] = next(iter(x["rule10"].values()))["high_value"]
        rows.append(row)
    return sorted(rows, key=lambda r: r["reason"] == RESORT)


def subset_bounds(row, upper):
    """A subgraph cannot gain downhill paths on this grid, even without a floor."""
    from itertools import combinations

    ids = row["lots"]
    if len(ids) < 2:
        return []
    folder = W / ("more" if row["pr"] == 667 else "details")
    shapes = {i: sh.from_wkb(read(folder / i)["kept"]) for i in ids}
    edges = [
        (i, j) for i, j in combinations(ids, 2) if shapes[i].intersection(shapes[j]).length > 0
    ]
    out = []
    for size in range(1, len(ids) + 1):
        for part in combinations(ids, size):
            visited = {part[0]}
            for _ in part:
                for i, j in edges:
                    if i in part and j in part and visited.intersection([i, j]):
                        visited.update([i, j])
            connected = len(visited) == size
            if size == len(ids):
                assert connected
            else:
                out.append(
                    dict(
                        lots=part,
                        connected=connected,
                        return_upper_bound_m=upper if connected else None,
                    )
                )
    return out


def publish():
    rows = population()
    save(D / "population.json", rows)
    cards = []
    for row in rows:
        if row["reason"] != "replay":
            continue
        k = row["id"]
        path = W / k
        proof = read(path / "proof")
        historical = read(path / "historical")
        kept = read(path / "kept")
        s = kept["stops"]
        assert s["qualifying"] == 0 and s["longest"]["drop_m"] >= row["return_m"]
        save(
            D / (k + ".json"),
            dict(
                proofs=proof if isinstance(proof, list) else [proof],
                historical=historical,
                kept=kept,
                subsets=subset_bounds(row, s["longest"]["drop_m"]),
            ),
        )
        cards.append(dict(row, stops=s, floor_m=kept["fit"]["floor_m"]))
    assert len(cards) <= 20
    counts = {}
    for region in ["WY", "NV", "EOR", "OR Cascades"]:
        group = [r for r in rows if r["region"] == region and r["measured"]]
        counts[region] = dict(
            measured=len(group),
            replayed=sum(r["reason"] == "replay" for r in group),
            excluded=sum(r["reason"] not in ("outside bands", "replay") for r in group),
        )
    print(counts, sum(c["stops"]["endpoints"] for c in cards))
    save(
        DOC / "summary.json",
        dict(counts=counts, cards=sorted(cards, key=lambda c: -c["stops"]["longest"]["drop_m"])),
    )
    save(D / "controls.json", dict(read(W / "controls"), proofs=read(W / MT / "proof")))
    logs = [
        json.loads(line)
        for name in ("log", "transfer")
        for p in W.rglob(name)
        if p.is_file()
        for line in p.read_text().splitlines()
    ]
    meter = dict(
        requests=len(logs),
        bytes=sum(r["bytes"] for r in logs),
        minimum_free_bytes=min(r["before"] for r in logs),
    )
    print(meter)
    assert meter["bytes"] <= 2**30 and meter["minimum_free_bytes"] >= 6 * 2**30
    save(D / "disk.json", meter)


if __name__ == "__main__":
    import sys

    stages = [
        acquire,
        layers,
        controls,
        more,
        more_layers,
        historical_union,
        first,
        replay,
        publish,
    ]
    for name in sys.argv[1:]:
        {fn.__name__: fn for fn in stages}[name]()
