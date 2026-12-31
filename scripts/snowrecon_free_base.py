"""Run 140: require the continuous return to reach the proposed lift start."""

import argparse, collections, csv, os, pickle
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from unittest.mock import patch
import numpy as np
import shapely as sh

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr140")
import snowrecon_tbar_road as prev
from snowrecon_tbar_road import s, core, lidar, belt, r, T, lift
import snowrecon_crb_sites as sites

NAME = "snowrecon_free_base"
CAP = 200


def targets(d):
    return [
        (j, a)
        for j, a in enumerate(d["rows"])
        if a["binding"] in ("conditional", "T-bar and vertical misses")
    ]


def geometry(a, parts):
    g = prev.union(a["lots"], parts)
    assert r.gid(g) == a["shape"]
    return g


def surface(g, a):
    src = lidar.surface(g)
    assert src[2] == 1 and src[4] == a["surface"], a["shape"]
    return src


def lift_search(g, src, p):
    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    access = np.asarray(core.transformer(4326, crs)(*p))
    grid, tf, _ = lidar.resample(g, *src[:2], 3)

    def height(xy):
        x, y = (~tf) * (xy[..., 0], xy[..., 1])
        return lift.map_coordinates(grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)

    best, diag = lift.search(local, height, access, fixed_base=False, diagnose="pairs")
    pairs = diag.pop("pairs")

    def profile(seq):
        a, b = np.array([(i[1], i[2]) for i in seq]).transpose(1, 0, 2)
        length = np.linalg.norm(b - a, axis=1)
        n = np.ceil(length / lift.SAMPLE).astype(int)
        pts = (
            a[:, None]
            + (b - a)[:, None]
            * np.minimum(np.arange(n.max() + 1) / n[:, None], 1)[..., None]
        )
        z = height(pts)
        side = (b - a)[:, ::-1] * [-1, 1] * (lift.CLEARANCE / length[:, None])
        pitch = np.degrees(np.arctan(np.diff(z) * (n / length)[:, None]))
        cross = np.degrees(
            np.arctan(
                np.abs(height(pts + side[:, None]) - height(pts - side[:, None]))
                / (2 * lift.CLEARANCE)
            )
        )
        return length, z[:, 0], z[:, -1], pitch.min(1), pitch.max(1), cross.max(1)

    def describe(row, vals):
        length, lo, hi, low, peak, cross = map(float, vals)
        xy = np.stack(row[1:3])
        coords = np.column_stack(core.transformer(crs, 4326)(*xy.T)).tolist()
        return dict(
            line=coords,
            length_m=length,
            gain_m=hi - lo,
            base_m=lo,
            avg_deg=float(np.degrees(np.arctan2(hi - lo, length))),
            min_deg=low,
            max_deg=peak,
            cross_deg=cross,
            clearance_m=local.boundary.distance(sh.LineString(xy)),
            shift_m=float(np.linalg.norm(xy[0] - access)),
        )

    fits = [row for row in pairs if row[-1] is None]
    result = dict(profiled=len(pairs), fit_count=len(fits), capped=len(fits) > CAP)
    if fits:
        assert best and np.array_equal(best[1], np.stack(fits[0][1:3]))
        selected = fits[:CAP]
        return dict(
            result,
            lines=[
                describe(row, vals)
                for row, vals in zip(selected, zip(*profile(selected)))
            ],
        )
    for why in ("cross", "pitch", "clearance"):
        pool = [row for row in pairs if row[-1] == why]
        if not pool:
            continue
        choices = []
        for i in range(0, len(pool), 512):
            chunk = pool[i : i + 512]
            vals = profile(chunk)
            if why == "cross":
                gap = vals[-1] - lift.TBAR_MAX_CROSS
            elif why == "pitch":
                gap = np.maximum(-vals[3], vals[4] - lift.TBAR_MAX_PITCH)
            else:
                lines = sh.linestrings(np.array([t[1:3] for t in chunk]))
                gap = lift.CLEARANCE - sh.distance(local.boundary, lines)
            idx = np.nanargmin(gap)
            choices.append((float(gap[idx]), chunk[idx], [v[idx] for v in vals]))
        margin, row, vals = min(choices, key=lambda t: t[0])
        details = describe(row, vals)
        return dict(
            result,
            reason="land" if why == "clearance" else why,
            margin=margin,
            attempt={
                k: v if k == "line" or np.isfinite(v) else None
                for k, v in details.items()
            },
        )
    assert diag["reason"] == "short"
    row = (None, *diag["xy"])
    return dict(
        result,
        reason="land",
        constraint="short",
        margin=lift.TBAR_MIN_LEN - diag["length"],
        attempt=describe(row, next(zip(*profile([row])))),
    )


def controls(d, parts):
    date = next(a for j, a in targets(d) if a["shape"].startswith("142aa46bd546"))
    g = geometry(date, parts)
    line = lift_search(g, surface(g, date), prev.point(date))["lines"][0]
    assert (round(line["length_m"], 2), round(line["gain_m"], 2)) == (
        322.82,
        136.31,
    ), line
    b = next(a for j, a in targets(d) if a["shape"].startswith("b611f24a"))
    fixed = prev.diagnose(geometry(b, parts), prev.point(b), b["surface"])
    assert (fixed["length_m"], fixed["gain_m"]) == (
        491.0025284127241,
        150.5350269591135,
    )
    hb = d["controls"]["HB-035"]
    g = belt.shape(hb["geometry"])
    src = lidar.surface(g)
    assert src[4] == hb["surface"]
    q = belt.station_measurer(g, src)(hb["recorded"]["point"])
    assert q["estimates"] == hb["recorded"]["estimates"] and not s.diagnostics(
        d["controls"]
    )
    print(
        "controls",
        line["length_m"],
        line["gain_m"],
        fixed["length_m"],
        fixed["gain_m"],
        q["median"],
        q["p25"],
        flush=True,
    )
    return dict(date=line, biei=fixed, hb=q["estimates"])


def measure_shape(task):
    g, a = task
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        src = surface(g, a)
        out = lift_search(g, src, prev.point(a))
        if out.get("lines"):
            measure = belt.station_measurer(g, src)
            stations = []
            for line in out["lines"]:
                p = line["line"][0]
                if any(t["point"] == p for t in stations):
                    continue
                v = measure(p)
                assert "estimates" in v, v
                stations.append(
                    dict(
                        point=p,
                        votes=s.crb_station_votes(v),
                        return_status=s.crb.verdict(
                            "lidar_search", v["median"], v["p25"]
                        ),
                        **{k: v[k] for k in ("estimates", "median", "p25", "reference")}
                    )
                )
            out["stations"] = stations
        return out


def job(task):
    _, a = task
    out = measure_shape(task)
    r.save(T / a["shape"], out)
    return (
        a["town"],
        a["shape"][:12],
        out["fit_count"],
        len(out.get("stations", [])),
        max([v["median"] for v in out.get("stations", [])] or [0]),
        out.get("reason"),
    )


def sweep(d, parts, limit):
    prev.phase("controls")
    rows = targets(d)
    assert len(rows) == 708

    def rank(a):
        w = {"壮瞥町": 0, "小樽市": 1, "伊達市": 2, "仁木町": 3, "美瑛町": 4}
        return w.get(a["town"], 5), min(a["km"].values()), a["shape"]

    unique = {a["shape"]: a for _, a in rows}
    tasks = [(geometry(a, parts), a) for a in sorted(unique.values(), key=rank)]
    assert not belt.reserve(set().union(*(r.keys(g, 17) for g, a in tasks)), limit)
    check = controls(d, parts)
    prev.phase("free bases")
    with ProcessPoolExecutor(4) as pool:
        for j, res in enumerate(
            pool.map(job, [(g, a) for g, a in tasks if not (T / a["shape"]).exists()])
        ):
            if j < 30 or res[2] or j % 50 == 0:
                print(j, res, flush=True)
            if j % 25 == 0:
                belt.guard()
    return check


def inventory(d, parts):
    path = T / "pistes"
    if not path.exists():
        path.write_bytes(pickle.dumps(r.b.ski_index()))
    pistes = pickle.loads(path.read_bytes())
    items = [
        dict(row=dict(town=a["town"]), g=geometry(a, parts))
        for _, a in targets(d)
        if a["town"] in ("壮瞥町", "小樽市")
    ]
    s.archives(items)
    env, osm = s.layers()
    return pistes, env, osm


def candidates(a, x, report, roads, snow):
    """One return per distinct base. Preserve gain order and every measured deficit."""
    access = s.road_index(roads)
    for t in report["stations"]:
        p = t["point"]
        choice = s.select(x, dict(trials=[t]), access)
        detail = r.b.access(p, roads, details=True)
        t.update(choice)
        t.update(
            road_source=detail.get("road_src") if detail else None,
            snow=snow(a["town"], p),
            short_m=[max(0, 150 - t["median"]), max(0, 135 - t["p25"])],
        )
        t["line_index"] = next(
            i for i, v in enumerate(report["lines"]) if v["line"][0] == p
        )

    def rank(t):
        return (
            t["gate"] != "eligible",
            {"pass": 0, "discretion": 1, "fail": 2}[t["return_status"]],
            t["snow"]["G02-12"]["v1"]["verdict"] != "pass",
            -t["median"] if t["return_status"] == "fail" else 0,
            t["line_index"],
        )

    return sorted(
        range(len(report["stations"])), key=lambda i: rank(report["stations"][i])
    )


def terrain(job):
    g, t = job
    if not s.terrain_path(g, t).exists():
        s.terrain_task((g, t))


def routes(work, limit):
    import snowrecon_bst as bst

    todo = {}
    for x, t in work:
        crs = core.local_crs(x["g"])
        for pair in s.route_pairs(x["g"], t):
            path = s.cat_path(pair, crs)
            if not path.exists():
                todo[path] = (pair, crs)
    ready = []
    for path, (pair, crs) in todo.items():
        missing = belt.reserve(r.keys(bst.cat_window(*pair, crs), 17), limit)
        if missing:
            r.save(path, dict(missing=missing))
        else:
            ready.append((pair, crs))
    print("sites", len(work), "new cat legs", len(ready), flush=True)
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(s.catworker, ready))
        list(
            pool.map(
                terrain,
                [
                    (x["g"], t)
                    for x, t in work
                    if not s.terrain_path(x["g"], t).exists()
                ],
            )
        )


def review(a, x, t, report, parts, records, snow, tracks, pistes, areas):
    g = x["g"]
    crs = core.local_crs(g)
    line = report["lines"][t["line_index"]]
    # The free search is definitive for the lift. Reuse Run 138's checks for both cat legs and the return.
    z = dict(
        shape=a["shape"],
        lots=a["lots"],
        town=a["town"],
        lot_count=a["lot_count"],
        relief=a["relief"],
        station=t,
        km=a["km"],
        travel=a["travel"],
    )
    s.review(x, z, parts, records, snow, tracks)
    if "tbar_flag" in z["needs"]:
        z["needs"].remove("tbar_flag")
    if "T-bar and vertical misses" in z["stops"]:
        z["stops"].remove("T-bar and vertical misses")
    z["lift"] = line
    z["terrain"].pop("lift")
    info = sites.detail(g, dict(reference=dict(path=line["line"], runout=[])))
    z["above_lift_m2"] = info["above_m2"]
    z["lift_overlay"] = s.overlay(info["steep"], info["above"], g)
    local = core.to_metres(g, crs)
    idx = areas.query(g, predicate="intersects")
    z["ski_overlap_m2"] = (
        core.to_metres(
            g.intersection(sh.union_all(areas.geometries.take(idx))), crs
        ).area
        if len(idx)
        else 0.0
    )
    z["piste_contact"] = bool(len(pistes.query(g, predicate="intersects")))
    z["piste_m"] = float(
        sh.distance(local, core.to_metres(pistes.geometries, crs)).min()
    )
    if z["ski_m"] <= 0 or z["piste_contact"]:
        z["stops"].insert(0, "not a lead: resort or club land")
    if t["gate"] != "eligible":
        z["stops"].append(t["gate"])
    if t["return_status"] == "fail":
        z["stops"].append("return-at-base")
    if t["return_status"] == "discretion" and z["needs"]:
        z["stops"].append("other gate unmet")
    if z.get("keys"):
        status = "pending"
    elif z["stops"]:
        status = "fail"
    elif z["needs"]:
        status = "conditional"
    else:
        status = t["return_status"]
    z.update(
        status=status,
        binding=(
            "cat coverage" if status == "pending" else next(iter(z["stops"]), status)
        ),
    )
    return z


def assess(d, parts, limit, subset=None):
    prev.phase("station checks")
    pistes, env, osm = inventory(d, parts)
    areas = sh.STRtree([g for _, g in osm["area"]])
    unique = {
        a["shape"]: a for _, a in targets(d) if subset is None or a["town"] in subset
    }
    reports = {k: r.cache(k) for k in unique}
    items = {
        k: dict(keys=a["lots"], g=geometry(a, parts), row=dict(town=a["town"]))
        for k, a in unique.items()
        if reports[k]["fit_count"]
    }
    archive = s.database()
    primary = [x for x in items.values() if x["row"]["town"] in ("壮瞥町", "小樽市")]
    checked = s.screen_lots(archive, primary, env, osm)
    for x in primary:
        assert all(
            parts[k][1:] == archive[k][1:] and parts[k][0].equals(archive[k][0])
            for k in x["keys"]
        )
        assert all(belt.clear(checked[k]) for k in x["keys"])
    allparts = {**parts, **archive}
    records = {**d["parcels"], **checked}
    codes = {
        r.p.climate.mesh_code(*t["point"][::-1])
        for k in items
        for t in reports[k]["stations"]
    }
    snow = r.p.mesh_rows(codes)
    queues = {}
    for k, x in items.items():
        a = unique[k]
        if "ring" not in x:
            x["ring"] = list(a["ring"])
        queues[k] = candidates(a, x, reports[k], env[3], snow)
    tracks = {}
    cards = {}
    while queues:
        batch = {k: reports[k]["stations"][q.pop(0)] for k, q in queues.items()}
        routes([(items[k], t) for k, t in batch.items()], limit)
        for k, t in batch.items():
            a = unique[k]
            z = review(
                a,
                items[k],
                t,
                reports[k],
                allparts,
                records,
                snow,
                tracks,
                pistes,
                areas,
            )
            t["checks"] = dict(status=z["status"], stops=z["stops"], needs=z["needs"])
            if k not in cards or z["status"] in ("pass", "discretion"):
                cards[k] = z
            q = queues[k]
            if (
                z["status"] == "pass"
                or not q
                or reports[k]["stations"][q[0]]["return_status"] == "fail"
                or (
                    z["status"] == "conditional"
                    and all(
                        reports[k]["stations"][i]["snow"]["G02-12"]["v1"]["verdict"]
                        != "pass"
                        for i in q
                    )
                )
            ):
                del queues[k]
    for k, x in cards.items():
        if x["status"] == "pass":
            if x["town"] in ("小樽市", "壮瞥町"):
                x["jma"] = prev.snow(x)
            x["notice"] = "gate pass, rule-10 registry check pending"
        if x["status"] in ("pass", "discretion"):
            print(x["town"], k[:12], x["status"], x["station"]["median"], flush=True)
    for k, q in reports.items():
        for t in q.get("stations", []):
            if t != cards[k]["station"]:
                t.pop("reference", None)
    return dict(
        reports=reports,
        cards=cards,
        tracks=tracks,
        parcels={
            k: records[k] for a in cards.values() for k in a["lots"] + list(a["ring"])
        },
    )


def aliases(d, parts, reports):
    """In the three repeated geometries with a different old approach, check tie order again."""
    last = {a["shape"]: a for j, a in targets(d)}
    for j, a in targets(d):
        k = a["shape"]
        if prev.point(a) == prev.point(last[k]):
            continue
        g = geometry(a, parts)
        alt = lift_search(g, surface(g, a), prev.point(a))
        assert [x["line"] for x in alt.get("lines", [])] == [
            x["line"] for x in reports[k].get("lines", [])
        ]


def summarize(d, report):
    rows = []
    parts = prev.parts_of(d)
    old = r.read("tbar_road")["lifts"]
    for j, a in targets(d):
        k = a["shape"]
        q = report["reports"][k]
        card = report["cards"].get(k)
        item = dict(
            source=j,
            shape=k,
            town=a["town"],
            lot_count=len(a["lots"]),
            single_need=a["needs"] == ["tbar_flag"] and a["status"] == "conditional",
            old_base=prev.point(a),
            old_clearance_m=old.get(str(j), {}).get("clearance_m"),
        )
        if item["old_clearance_m"] is None:
            g = geometry(a, parts)
            crs = core.local_crs(g)
            item["old_base_inset_m"] = core.to_metres(g, crs).boundary.distance(
                core.to_metres(sh.Point(prev.point(a)), crs)
            )
        if not card:
            item.update(status="fail", limit=q["reason"], margin=q["margin"])
        else:
            t = card["station"]
            p = sh.Point(t["point"])
            crs = core.local_crs(p)
            shift = core.to_metres(
                sh.LineString([prev.point(a), t["point"]]), crs
            ).length
            item.update(
                status=card["status"],
                limit="return-at-base" if t["return_status"] != "pass" else "fit",
                binding=card["binding"],
                margin=min(t["median"] - 150, t["p25"] - 135),
                shift_m=shift,
                median=t["median"],
                p25=t["p25"],
                short_m=t["short_m"],
                votes=t["votes"],
                road_m=t["road_m"],
                needs=card["needs"],
            )
        rows.append(item)
    return rows


def publish(d, parts, check, report):
    aliases(d, parts, report["reports"])
    # Ignore the zero padding used for shorter lines in vectorized pitch calculations.
    for q in report["reports"].values():
        for line in q.get("lines") or [q["attempt"]]:
            low = line.pop("min_deg")
            line["reverse_deg"] = max(0, -low) if low is not None else None
    report["rows"] = summarize(d, report)
    report["controls"] = check
    report["manifest"] = {
        f.name: r.view.digest(f) if f.stat().st_size else "404"
        for f in sorted(T.glob("dem1a_png-*.png"))
    }
    report["scope"] = (
        "Survey only. Resort and club ownership, improvements, assessment, winter rights and sale are unknown until a registry lookup. No owner grouping. 寿都町: outage, 147 pending MOJ. The 950 DEM holds remain pending."
    )
    report["method"] = (
        "Search in decreasing gain order, then distance to the old station. Test up to 200 fitting pairs per footprint. Reuse the same return for repeated lift starts. Require a downhill return to the actual lift start, 12 of 16 votes and 150 m median / 135 m lower quartile. A single miss up to 5 m requires all other gates."
    )
    report["counts"] = dict(collections.Counter(v["status"] for v in report["rows"]))
    metadata = {a["shape"]: a for _, a in targets(d)}
    report["order"] = sorted(
        report["reports"],
        key=lambda k: (
            report["cards"].get(k, {}).get("binding", "").startswith("not a lead"),
            {"pass": 0, "discretion": 1, "conditional": 2}.get(
                report["cards"].get(k, {}).get("status"), 3
            ),
            metadata[k]["lot_count"],
            min(metadata[k]["km"].values()),
            k,
        ),
    )
    with (r.ROOT / "data" / (NAME + ".csv")).open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "lot_count",
                "town",
                "shape",
                "所在",
                "地番",
                "station_lon",
                "station_lat",
                "median",
                "p25",
                "votes",
                "road_m",
                "status",
            ]
        )
        for k in report["order"]:
            a = report["cards"].get(k)
            if not a or a["status"] != "pass":
                continue
            t = a["station"]
            for l in a["lots"]:
                ref = report["parcels"][l]["ref"]
                w.writerow(
                    [
                        a["lot_count"],
                        a["town"],
                        k,
                        ref["所在"],
                        ref["地番"],
                        *t["point"],
                        t["median"],
                        t["p25"],
                        t["votes"],
                        t["road_m"],
                        a["notice"],
                    ]
                )
    r.save(r.D / (NAME + ".json"), r.inputs.stamped(r.inputs.FREE_BASE, report))
    print(report["counts"], len(report["cards"]), len(report["manifest"]), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-new-tiles", type=int, default=3000)
    limit = parser.parse_args().max_new_tiles
    assert 0 <= limit <= 3000
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        d = prev.source()
        parts = prev.parts_of(d)
        check = sweep(d, parts, limit)
        report = assess(d, parts, limit)
        publish(d, parts, check, report)


if __name__ == "__main__":
    main()
