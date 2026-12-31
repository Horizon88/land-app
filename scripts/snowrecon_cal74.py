"""Calibration and pinned replay inputs for SEARCH-GATE-2."""

from unittest.mock import patch
from pathlib import Path
import subprocess, sys
import snowrecon_sweetgrass as sg
from snowrecon_inholdings70 import read, save, edge, rb, old, sh, transform, n

W = edge.ROOT / ".west/g74"
DOC = edge.ROOT / "docs/snowrecon_us/gate74"


def init():
    W.mkdir(parents=True, exist_ok=True)
    DOC.mkdir(exist_ok=True)
    sg.WORK = sg.audit.WORK = rb.W = W
    rb.disk()


def replay():
    ref = read(sg.OUT)
    assert (
        old.fit(sh.geometry.shape(ref["card"]["geometry"]))["floor_m"]
        == ref["rows"]["base-north-west"]["floor_m"]
    )

    def pinned(r):
        save(W / (r["snowrecon_id"] + ".json"), ref["source"]["products"])

    with patch.object(sg.audit, "metadata", pinned), patch.object(sg, "guard", rb.disk):
        if not (W / "grid.npz").exists():
            sg.acquire()
    assert read(W / "source.json") == ref["source"]
    with patch.object(sg, "GROUPS", [("base", "north", "west")]):
        sg.terrain()
    row = read(W / "base-north-west.clipped")
    for field in [
        "vertical_m",
        "return_m",
        "steep_max_run_m",
        "cat",
        "return_line",
        "failed",
        "days",
    ]:
        assert row[field] == ref["rows"]["base-north-west"][field], field
    print("replayed", row["return_m"], row["vertical_m"], flush=True)


import snowrecon_inholdings70 as prev


def ground():
    prev.W = W / "coarse"
    prev.init()
    footprints = read(prev.OUT / "footprints.json")
    for st in prev.STATES:
        batch = {
            k: dict(private=transform(edge.xy, sh.geometry.shape(g)).wkb_hex)
            for k, g in footprints.items()
            if k.startswith(st)
        }
        if st == "MT":
            batch["benchmark"] = dict(
                private=transform(
                    edge.xy, sh.geometry.shape(read(sg.OUT)["card"]["geometry"])
                ).wkb_hex
            )
        save(prev.W / (st + ".geo"), batch)
    prev.ground()


import snowrecon_search_gate2 as gate
import numpy as np
from rasterio.features import geometry_mask
from affine import Affine


def terrain():
    edge.W = W / "coarse/height"
    ref = read(sg.OUT)
    grid = read(prev.OUT / "MT.json")
    area, halo = gate.search_hint(grid, edge.xy)
    g = sh.geometry.shape(ref["card"]["geometry"])
    assert area.covers(transform(edge.xy, g))
    save(W / "hint", dict(area_km2=area.area / 1e6, halo_km2=halo.area / 1e6))
    data = read(prev.DOC / "cards.json")["layouts"]
    rows = []
    for st in prev.STATES:
        for k, v in read(W / "coarse" / (st + ".geo")).items():
            q = sh.from_wkb(v["private"])
            geo = transform(edge.ll, q)
            z, t, p, mask, inv = edge.window(q, n.row(k, geo))
            # Matched-footprint comparison, no node mask and no floor cut.
            line = next(gate.paths(z, t, footprint=p), None)
            if not line:
                continue
            bench = k == "benchmark"
            lidar = (
                ref["rows"]["base-north-west"]["return_m"]
                if bench
                else data[k]["lidar"]["return_m"]
            )
            row = dict(
                id=k,
                proxy_m=line["drop_m"],
                lidar_m=lidar,
                ratio=lidar / line["drop_m"],
            )
            print(row, flush=True)
            if bench:
                xy = gate.rt.coords(t, line["cells"], z.shape)
                trace = sh.LineString([inv(*pt) for pt in xy])
                fit = gate.site_fit(g)
                save(
                    W / "sg10",
                    dict(
                        fit=fit,
                        top_m=line["top_m"],
                        bottom_m=line["bottom_m"],
                        drop_m=line["drop_m"],
                        line=sh.geometry.mapping(trace),
                        upper=gate.upper(z, t, line["cells"][0], fit["floor_m"]),
                        overlaps=[
                            v["parcel"]
                            for v in ref["lots"].values()
                            if trace.intersects(sh.geometry.shape(v["geometry"]))
                        ],
                    ),
                )
            rows.append(row)
    save(W / "ratios", rows)


def surface():
    import rasterio
    from rasterio.warp import reproject, Resampling

    ref = read(sg.OUT)
    g = sh.geometry.shape(ref["card"]["geometry"])
    fwd, inv, code = n.w.projector(g.centroid.x)
    p = transform(fwd, g)
    x, y, X, Y = [
        int(fn(v / 10)) * 10
        for fn, v in zip([np.floor, np.floor, np.ceil, np.ceil], p.buffer(1000).bounds)
    ]
    t = Affine(10, 0, x, 0, -10, Y)
    z = np.full(((Y - y) // 10, (X - x) // 10), np.nan)
    rb.disk()
    with rasterio.open(edge.mt.CACHE / "dem/USGS_13_n46w111.tif") as src:
        reproject(
            rasterio.band(src, 1),
            z,
            dst_crs=code,
            dst_transform=t,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
    fit = gate.site_fit(g)
    controls = read(W / "ratios")
    peak = next(gate.paths(z, t, footprint=p))
    row = next(v for v in controls if v["id"] == "benchmark")
    row.update(proxy_m=peak["drop_m"], ratio=row["lidar_m"] / peak["drop_m"])
    cal = gate.ratios(controls, peak["drop_m"])
    print(cal, peak["drop_m"], flush=True)
    for j, r in enumerate(gate.paths(z, t, min_drop=150 / cal["p90"])):
        trace = sh.LineString(gate.rt.coords(t, r["cells"], z.shape))
        if (
            not p.covers(trace.interpolate(1, normalized=True))
            and trace.intersection(p).length < trace.length / 2
        ):
            continue
        u = gate.upper(z, t, r["cells"][0], fit["floor_m"])
        if j % 10 == 0:
            print(j, r["drop_m"], u["upper_m"], flush=True)
        if not u["keep"]:
            continue
        line = transform(inv, trace)
        hits = [
            v["parcel"]
            for v in ref["lots"].values()
            if line.intersects(sh.geometry.shape(v["geometry"]))
        ]
        print(j, hits, r["drop_m"], u, flush=True)
        save(
            W / "surface",
            dict(
                fit=fit,
                top_m=r["top_m"],
                bottom_m=r["bottom_m"],
                drop_m=r["drop_m"],
                line=sh.geometry.mapping(line),
                upper=u,
                overlaps=hits,
                ratios=controls,
                calibration=cal,
                **gate.shortlist(r["drop_m"], cal)
            ),
        )
        return
    raise ValueError("no corridor")


YC = ["25033610101010000", "25033611101010000", "25033614101010000"]


def combinations():
    d = read(edge.ob.OUT)
    geo = {
        k: transform(edge.mt.project, sh.geometry.shape(v))
        for k, v in d["benchmark_parcels"].items()
    }
    blocks = {k: next(i + 1 for i, v in enumerate(d["blocks"]) if k in v) for k in geo}
    return gate.same_owner(edge.ob.edges(geo), blocks, {sg.IDS["base"]})


def report():
    sg10 = read(W / "surface")
    ref = read(sg.OUT)
    row = read(W / "base-north-west.clipped")
    trio = sorted(row["parcels"])
    opts = combinations()
    assert (
        tuple(trio) in opts and tuple(sorted([sg.IDS["base"], sg.IDS["east"]])) in opts
    )
    assert sg10["keep"] and sg10["upper"]["keep"]
    parts = []
    for i in ("base", "north", "west"):
        strips = ref["lots"][i]["strips"]
        parts.append(
            dict(
                pad=dict(
                    depth_m=max(s["max_depth_m"] for s in strips),
                    width_m=max(
                        prev.m.width(sg.projected(s["geometry"])) for s in strips
                    ),
                )
            )
        )
    z, t = sg.grid()
    inside = geometry_mask(
        [sh.union_all([sg.eligible()[i] for i in ("base", "north", "west")])],
        z.shape,
        t,
        invert=True,
    )
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    run, sustained = sg.route.terrain.steep_runs(z, inside & (slope > 35), t.a)
    hits = {}
    for k in ["cat", "return_line"]:
        trace = transform(sg.co.mt.project, sh.LineString(row[k]["polyline"]))
        hits[k] = int(
            (
                geometry_mask([trace], z.shape, t, invert=True, all_touched=True)
                & sustained
            ).sum()
        )
    inputs = dict(
        drop=row["high_m"] - row["low_m"],
        road_m=row["road_m"],
        steep_sustained=run >= 100,
        return_15_25_m=row["return_m"],
        transport=bool(row["cat"]),
        vert_above_floor_m=row["vertical_m"],
        ski_ac_above_floor=row["reachable_ac"],
        models=gate.us.capacity(row["reachable_ac"], row["reachable_vertical_m"]),
    )
    assert gate.us.evaluate(inputs)["gates"] == row["gates"]
    decision = gate.decision(
        inputs,
        sg10["fit"],
        native_verified=True,
        lots=parts,
        cat_clear=not hits["cat"],
        descent_clear=not hits["return_line"],
        land="unresolved",
    )
    assert decision == "steep terrain review"
    yc = read(prev.OUT / "rule10.json")["cadastral"]["lots"]
    status = gate.land_status(inside=all(yc[i]["inside"] for i in YC))
    ranks = sorted(
        [
            dict(lots=YC, land=status, rank_m=None),
            dict(lots=trio, land="unresolved", rank_m=sg10["rank_m"], result=decision),
        ],
        key=gate.sort_key,
    )
    rb.disk()
    meter = sum(int((p / "bytes").read_text()) for p in (W, W / "coarse"))
    log = [int(i) for p in (W, W / "coarse") for i in (p / "disk").read_text().split()]
    save(
        DOC / "calibration.json",
        dict(
            search=read(W / "hint"),
            corridor=sg10,
            options=opts,
            ranking=ranks,
            lidar=dict(
                inputs=inputs,
                hits=hits,
                parts=parts,
                run_m=run,
                source=read(W / "source.json"),
            ),
            meter=meter,
            free_bytes=log,
        ),
    )
    print(ranks, meter, flush=True)


if __name__ == "__main__":
    init()
    for arg in sys.argv[1:]:
        globals()[arg]()
