"""Montana #706 remainder. Source records are compared in memory only."""

import hashlib
import json
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import numpy as np
import snowrecon_mtaccess111 as access
import snowrecon_mtmeasure111 as mt
import snowrecon_mtqueue111 as q
import snowrecon_queue112 as old
from affine import Affine
from rasterio.features import geometry_mask
from snowrecon_queue112 import W, data, idaho, prev, read, save, scan, sh, transform

D = old.D.parent / "queue113"
TEMP = W / "stage"
PARENT = data("queue112/montana")
ROWS = {v["rank"]: v for v in PARENT if v["status"] == "queued"}
SOURCES = {v["rank"]: v for v in data("mtqueue111/queue") if v["rank"] in ROWS}
CORRIDOR = set(data("mtqueue111/extra/retained"))
EXCLUDED = {i for i, x in SOURCES.items() if set(x["lots"]) & CORRIDOR}
assert len(ROWS) == 42 and list(ROWS) == list(SOURCES)


def region(i):
    if 5 <= i <= 10:
        return "south"
    if 11 <= i <= 17:
        return "central"
    if 30 <= i <= 33:
        return "north"
    if 35 <= i <= 46:
        return "west"
    if i in (75, 86):
        return "ridge"
    return "unit" + str(i)


def groups():
    result = {}
    for i, v in SOURCES.items():
        if i not in EXCLUDED:
            result.setdefault(region(i), set()).update(v["lots"])
    return result


def init():
    TEMP.mkdir(exist_ok=True)
    q.D = access.D = TEMP
    q.W = access.W = W / "work"
    q.W.mkdir(exist_ok=True)


def records():
    init()
    access.stage("individual")
    keys = sorted(set.union(*groups().values()))
    identities = {}
    flags = {}
    shapes = {}
    operators = access.r.idaho.old.operating()
    for i in keys:
        rec = access.lookup(i)
        if rec:
            identity, geo, marker = rec
            flags[i] = dict(
                marker,
                block=identities.setdefault(identity, "B" + str(len(identities) + 1))
                if all(identity)
                else None,
                operator=identity[0] in operators,
            )
            shapes[i] = geo
    print("verified", len(flags), len(keys), flush=True)
    save(TEMP / "flags.json", flags)
    for label, ids in groups().items():
        sub = TEMP / label
        sub.mkdir(exist_ok=True)
        save(
            sub / "upper-polygons.json",
            {i: shapes[i] for i in sorted(ids) if i in shapes},
        )
    access.clean("individual")


def masks():
    init()
    for label in groups():
        if not (TEMP / label / "retained.json").exists():
            print(label, flush=True)
            q.layers(label)


@lru_cache(None)
def source(name):
    return read(Path(name))


def frame(i):
    ref = SOURCES[i]["prior"][0]
    d = source(ref["source"])
    key = ref["path"].split("/")[-2]
    x = d.get("layouts", d).get(key, {})
    if 5 <= i <= 10:
        return source("data/snowrecon_us_exposure/sources.json")["grids"][
            "finish-FSE-12-MT-E0EBF246D0D6F66C"
        ]
    if 11 <= i <= 17:
        return d["grids"][x["grid"]]["info"]
    if i in (4, 74):
        return x["grid"]
    if 30 <= i <= 33:
        return x["native"]
    if 35 <= i <= 46:
        return source("data/snowrecon_us_ravalli75/run.json")["grids"][x["grid"]]
    if i == 29:
        return data("west79/run")["grids"][x["grid"]]
    if i in (75, 86):
        return d["MT-O19"]["grid"]
    raise ValueError(i)


def reader():
    path = W / "snowrecon_queue111a.py"
    path.write_bytes(
        subprocess.check_output(
            [
                "git",
                "show",
                "f261f057a65189bf1d5bc22da3ac1b006e70323f:scripts/snowrecon_queue111a.py",
            ]
        )
    )
    with patch.object(sys, "path", [str(W), *sys.path]):
        import snowrecon_queue111a as a
    a.W = W
    return a


def acquire():
    a = reader()
    frames = {frame(i)["sha256"]: frame(i) for i in ROWS if i not in EXCLUDED}
    for digest, g in frames.items():
        dest = W / (digest + ".check")
        if dest.exists():
            continue
        print(digest[:10], sum(x["bytes"] for x in a.records()), flush=True)
        if sum(x["bytes"] for x in a.records()) > 825 * 2**20:
            break
        try:
            z, _t = a.grid(g)
        except Exception:
            if a.records()[-1].get("http") != 504:
                raise
            z, _t = a.grid(g)
        actual = a.digest(z)
        print(actual == digest, actual[:10], flush=True)
        if actual == digest:
            np.save(W / (digest + ".npy"), z)
        save(
            dest,
            {
                "expected": digest,
                "actual": actual,
                "bounds": g["bounds"],
                "epsg": g["epsg"],
                "valid": int(np.isfinite(z).sum()),
            },
        )


def maps():
    with patch.object(idaho.r, "D", W):
        idaho.r.maps()


def geom(i):
    polys = source(TEMP / region(i) / "retained.json")
    return {k: sh.geometry.shape(polys[k]) for k in SOURCES[i]["lots"]}


def shapes(i):
    return transform(scan.edge.ll, sh.union_all(list(geom(i).values())))


def travel():
    sub = W / "travelwork"
    sub.mkdir(exist_ok=True)
    save(
        sub / "shapes",
        {str(i): sh.geometry.mapping(shapes(i)) for i in ROWS if i not in EXCLUDED},
    )
    with patch.object(prev.m.b, "W", sub):
        prev.m.b.travel()
    save(W / "travel", read(sub / "travel"))


def window(i, geo, sw):
    g = frame(i)
    job = prev.m.f.n.row(str(i), geo)
    epsg, p, inv = sw.rt.project(job)
    if 6 <= i <= 9:
        proof = read(W / "south.check")
        assert proof["expected"] == proof["actual"]
        g = proof
    x, y, X, Y = g["bounds"]
    envelope = sh.box(x, y, X, Y)
    assert epsg == g["epsg"]
    if not envelope.covers(p.buffer(5)):
        return None
    digest = g.get("native_sha256") or g["sha256"]
    Z = np.load(W / ("south.npy" if 6 <= i <= 9 else digest + ".npy"), mmap_mode="r")
    assert hashlib.sha256(Z.tobytes()).hexdigest() == digest
    l, b, r, t = [
        int(fn(c / 3)) * 3
        for c, fn in zip(p.buffer(55).bounds, [np.floor, np.floor, np.ceil, np.ceil])
    ]
    l, b, r, t = max(x, l), max(y, b), min(X, r), min(Y, t)
    z = Z[Y - t : Y - b, l - x : r - x]
    tr = Affine(1, 0, l, 0, -1, t)
    mask = geometry_mask([p.buffer(5)], z.shape, tr, invert=True)
    assert np.isfinite(z[mask]).all()
    return z, tr, job, p, inv


def verified_analysis(sw, win, proof, labels, fit, travel):
    """Pass the exact archived analysis cells to #689 and #701 without a second resampling."""
    z, t, job, p, inv = win
    full = np.load(W / "south3.npy")
    assert hashlib.sha256(full.tobytes()).hexdigest() == proof["expected"]
    x, _, _, Y = proof["bounds"]
    # 9 m omitted at the top and left, 12 m at bottom and right.
    y0 = max(0, int(Y - 9 - t.f))
    x0 = max(0, int(t.c - x - 9))
    j = max(0, int(x + 9 - t.c))
    b = max(0, int(t.f - Y + 9))
    raw = z[b:, j:]
    z3 = full[
        y0 // 3 : y0 // 3 + raw.shape[0] // 3, x0 // 3 : x0 // 3 + raw.shape[1] // 3
    ]
    raw = raw[: 3 * z3.shape[0], : 3 * z3.shape[1]]
    tr = t * Affine.translation(j, b)
    assert sh.box(tr.c, tr.f - raw.shape[0], tr.c + raw.shape[1], tr.f).covers(
        p.buffer(5)
    )
    assert np.isfinite(z3).all()
    sub = raw, tr, job, p, inv
    key = "+".join(labels)
    option = {"lots": labels, "fit": fit, "travel_km": travel}

    def load_grid(src, dst, **kwargs):
        assert kwargs["dst_transform"] == tr * Affine.scale(3)
        np.copyto(dst, z3)

    with patch.multiple(
        sw, window=lambda _: sub, options={key: option}, W=W, reproject=load_grid
    ):
        sweep = sw.screen(0, key)
    with patch.object(
        mt.loop, "smaller", return_value=(z3.astype(float), tr * Affine.scale(3))
    ):
        terrain = mt.terrain(sub, sweep)
        route = paths(sub, sweep)
    return sweep, terrain, route


def evaluate(i, sw):
    flags = source(TEMP / "flags.json")
    polys = geom(i)
    ids = list(polys)
    labels = ROWS[i]["lots"]
    code = dict(zip(ids, labels))
    edges = {
        k: {
            j: polys[k].boundary.intersection(polys[j].boundary).length
            for j in ids
            if k != j
        }
        for k in ids
    }
    geo = shapes(i)
    fit = scan.gate.site_fit(geo)
    blocks = {flags[k]["block"] for k in ids}
    operating = idaho.r.checkmap(geo)
    cuts = source(TEMP / region(i) / "upper-boundary.json")
    g = frame(i)
    proof = read(W / (g["sha256"] + ".check"))
    if 6 <= i <= 9:
        proof = read(W / "south.check")
    row = dict(
        ROWS[i],
        fit=fit,
        travel=read(W / "travel")[str(i)],
        operating=operating,
        records={code[k]: dict(flags[k], sources=cuts[k]["sources"]) for k in ids},
        edges={code[k]: {code[j]: m for j, m in e.items()} for k, e in edges.items()},
        grid=proof,
    )
    if any(flags[k]["operator"] for k in ids) or operating["inside_or_5m"]:
        return dict(row, status="excluded", reason="not a lead: resort or club land")
    if len(blocks) != 1 or None in blocks:
        return dict(
            row,
            status="queued",
            reason="Different or unresolved recorded blocks. No combined site.",
        )
    if geo.geom_type != "Polygon" or not idaho.connected(
        ids, {k: {j for j, m in v.items() if m > 0} for k, v in edges.items()}
    ):
        return dict(
            row,
            status="queued",
            reason="No continuous shared edge after permitted trims",
        )
    if proof["actual"] != proof["expected"]:
        return dict(row, status="queued", reason="Grid hash mismatch")
    win = window(i, geo, sw)
    if win is None:
        return dict(
            row,
            status="queued",
            reason="Verified grid does not cover this footprint and its 5 m buffer",
        )
    z, tr, _job, _p, _inv = win
    # Like #703, disable the above-floor gate for a diagnostic without R0.
    unavailable = fit["floor_m"] is None
    payload = dict(fit, floor_m=np.inf) if unavailable else fit
    if 6 <= i <= 9:
        sweep, terrain, routes = verified_analysis(
            sw, win, proof, labels, fit, row["travel"]
        )
    else:
        sweep = prev.sweep(sw, "+".join(labels), geo, payload, row["travel"], z, tr)
        routes = paths(win, sweep)
    sweep["fit"] = fit
    if unavailable:
        sweep["above_within"] = None
        with patch.object(mt, "trigger", return_value=None):
            terrain = mt.terrain(win, sweep)
    elif not 6 <= i <= 9:
        terrain = mt.terrain(win, sweep)
    pick = sweep["best"] or sweep["longest"]
    terrain.update(
        start_m=pick["start_m"],
        above_floor_m=None if unavailable else pick["start_m"] - fit["floor_m"],
    )
    return dict(
        row,
        status="done",
        reason=reason(terrain, sweep, routes),
        sweep=sweep,
        terrain=terrain,
        routes=routes,
    )


def reason(t, s, route):
    if t["vertical_m"] is None:
        return (
            "No qualified R0 floor. Vertical and capacity unresolved. Return gap "
            + str(150 - t["return_m"])
            + " m."
        )
    misses = []
    for k in ("return_m", "vertical_m", "relief_m"):
        if t[k] < 150:
            misses.append(k + " short by " + str(150 - t[k]) + " m")
    if t["road_m"] > 1000:
        misses.append("road over by " + str(t["road_m"] - 1000) + " m")
    if t["days"] < 3:
        misses.append("capacity short by " + str(3 - t["days"]) + " days")
    if not t["peak_reachable"]:
        misses.append("peak connection unresolved")
    if t["above_floor_m"] < 0:
        misses.append("start below floor by " + str(-t["above_floor_m"]) + " m")
    if not all(route["clear"].values()):
        misses.append("steep route review")
    return " · ".join(misses) or "Terrain checks met, held for review"


def paths(win, sweep):
    import snowrecon_exposure as ex

    raw, base, job, p, inv = win
    z, t = mt.loop.smaller(raw, base)
    project = mt.f.n.w.projector(job["lon"])[0]
    mask = geometry_mask([p], z.shape, t, invert=True)
    slope = mt.sweep.base_angle(z)
    _, steep = mt.rt.terrain.steep_runs(z, mask & (slope > 35), 3)
    pick = sweep["best"] or sweep["longest"]
    tip, foot = [
        int(np.ravel_multi_index(mt.loop.rowcol(t, *project(*pick[i])), z.shape))
        for i in ("head", "bottom")
    ]
    for band in [mask & ~steep, mask]:
        try:
            paths = mt.loop.linework(
                z, t, p, inv, mt.rt.links(z, band, p, t), tip, foot
            )
        except (AssertionError, IndexError):
            continue
        if paths["descent"]:
            break
    assert paths["descent"]["vertical_m"] == pick["drop_m"]
    clear = {
        k: bool(v and mt.f.n.clear(v, steep, t, p, project)) for k, v in paths.items()
    }
    line = transform(project, sh.LineString(paths["descent"]["polyline"]))
    exposure = ex.exposure(
        raw, base, geometry_mask([p], raw.shape, base, invert=True), line
    )
    return {"paths": paths, "clear": clear, "exposure": exposure}


def run():
    sw = prev.pinned()
    count = sum(read(p)["status"] == "done" for p in W.glob("*.result"))
    for i in ROWS:
        if i in EXCLUDED:
            continue
        dest = W / f"{i}.result"
        if dest.exists():
            continue
        if count >= 30 or not (W / (frame(i)["sha256"] + ".check")).exists():
            break
        row = evaluate(i, sw)
        print(i, row["status"], row["reason"], flush=True)
        save(dest, row)
        count += row["status"] == "done"


def southern():
    """Rebuild the original overlapping 3 m analysis window from its 1 m tiles."""
    import rasterio as rio

    a = reader()
    g = data("fs-edge/mt/report")["sources"]["FSE-12-MT-608EC5FC3880B611"]
    records = []
    for tile in g["tiles"]:
        with rio.open(W / Path(tile["url"]).name) as ds:
            w = ds.window(*tile["bounds"]).round_lengths()
            records.append({"url": tile["url"], "window": list(w.flatten())})
    meta = dict(g, windows=records)
    for rec in records:
        x, y, w, h = rec["window"]
        a.tile(dict(rec, window=[int(x), int(y), int(w) + 1, int(h) + 1]))

    def cached(rec):
        return W / Path(rec["url"]).name

    with patch.object(a, "tile", cached):
        z, _t = a.grid(meta, 3)
        raw, _tr = a.grid(meta)
    # Original 24 m acquisition vs 15 m analysis. Offsets floored, lengths rounded.
    z = z[3:-4, 3:-4].copy()
    if a.digest(z) != g["sha256"]:
        save(
            W / "south.check",
            {
                "expected": g["sha256"],
                "actual": a.digest(z),
                "bounds": g["bounds"],
                "epsg": g["epsg"],
                "analysis_m": 3,
            },
        )
        return
    np.save(W / "south.npy", raw)
    np.save(W / "south3.npy", z)
    save(
        W / "south.check",
        {
            "expected": g["sha256"],
            "actual": a.digest(z),
            "bounds": g["bounds"],
            "epsg": g["epsg"],
            "native_sha256": a.digest(raw),
            "analysis_m": 3,
            "valid": int(np.isfinite(raw).sum()),
        },
    )


def trigger(t):
    """Only a single near miss can trigger an expansion."""
    if t["above_floor_m"] is None or t["above_floor_m"] < 0:
        return None
    return mt.trigger(t)


def disposition(x):
    t = x["terrain"]
    if t["vertical_m"] is None:
        return "diagnostic only"
    if t["above_floor_m"] < 0:
        return "below floor"
    return "short" if t["return_m"] < 150 else "review"


def publish():
    from collections import Counter

    rows = []
    reports = {}
    search = []
    for i, original in ROWS.items():
        if i in EXCLUDED:
            rows.append(
                dict(
                    original,
                    status="excluded",
                    reason="Ravalli Q6 corridor · assigned separately by parcel ID",
                )
            )
            continue
        if not (W / f"{i}.result").exists():
            rows.append(
                dict(original, status="queued", reason="Native replay or transfer cap")
            )
            continue
        row = read(W / f"{i}.result")
        row["reason"] = (
            row["reason"]
            .replace("return_m", "Return")
            .replace("vertical_m", "supported vertical")
            .replace("relief_m", "relief")
        )
        if i in (31, 32, 33):
            row["reason"] = "Two distinct recorded blocks. No combined site."

        for record in row["records"].values():
            record["resort_match"] = bool(record.pop("operator"))
        if i == 5:
            g = read(W / "south.check")
            p = mt.rt.project(prev.m.f.n.row(str(i), shapes(i)))[1]
            row["uncovered_m2"] = p.buffer(5).difference(sh.box(*g["bounds"])).area
            row["reason"] = (
                "Neither grid covers the layout. The buffered footprint extends "
                + str(row["uncovered_m2"])
                + " m² beyond the larger window."
            )
        if i in (16, 17):
            k, j = "M11", "M33"
            assert row["edges"][k][j] == 0
            p = dict(zip(row["lots"], geom(i).values()))
            row["overlap_m2"] = p[k].intersection(p[j]).area
            row["reason"] = (
                f"{k} and {j} share 0 m of edge with {row['overlap_m2']} m² overlap. Outlines retained."
            )
        if i == 4:
            geo = shapes(i)
            tree, refs = idaho.r.se.previous.operating_shapes()
            project = prev.m.f.n.w.projector(geo.centroid.x)[0]
            p = transform(project, geo)
            row["run_or_lift_m"] = min(
                p.distance(transform(project, tree.geometries[j]))
                for j in tree.query(geo.envelope.buffer(0.002))
                if refs[j]["kind"] in ("runs", "lifts")
            )
        if row["status"] == "done":
            row["disposition"] = disposition(row)
            row["terrain"]["trigger"] = trigger(row["terrain"])
            search.append(
                {
                    "rank": i,
                    "trigger": row["terrain"]["trigger"],
                    "reason": row["reason"],
                }
            )
            reports[i] = {k: row.pop(k) for k in ("sweep", "routes")}
        rows.append(row)
    assert len(rows) == 42 and len(reports) <= 30
    assert not any(x["trigger"] for x in search)
    save(D / "queue.json", rows)
    save(D / "routes.json", reports)
    save(D / "blocks.json", search)
    print(
        Counter(x["status"] for x in rows),
        sum(x["sweep"]["endpoints"] for x in reports.values()),
    )
    logs = [json.loads(line) for line in (W / "meter").read_text().splitlines()]
    stages = [read(p) for p in TEMP.glob("*-requests.json")]
    req = [x for v in stages for x in v["requests"]]
    control = prev.folder("mt")
    total = (
        sum(v["reserved"] for v in stages)
        + sum(v["bytes"] for v in logs)
        + int((control / "bytes").read_text())
    )
    minimum = min(
        [x["free_bytes"] for x in req]
        + [x["before"] for x in logs]
        + list(map(int, (control / "disk").read_text().split()))
    )
    assert total < 2**30 and minimum >= 6 * 2**30
    assert read(W / "controls.json") == data("idwa110/controls")
    ravalli = data("mtqueue111/stop-105")["best"]
    assert (
        ravalli["drop_m"] == 163.6060791015625
        and ravalli["road_m"] == 359.27110475571095
    )
    save(
        D / "audit.json",
        {
            "bytes": total,
            "minimum_free": minimum,
            "range_requests": len(logs),
            "public_requests": len(req),
            "http": Counter([x["http"] for x in logs + req]),
            "grids": [read(p) for p in sorted(W.glob("*.check"))],
            "maps": read(W / "pins"),
            "controls": "Reproduced idwa110/controls.json · Ravalli reference checked from mtqueue111/stop-105.json",
            "stop": prev.PIN,
        },
    )
    print(total, minimum)


if __name__ == "__main__":
    D.mkdir(exist_ok=True)
    for step in sys.argv[1:]:
        globals()[step]()
