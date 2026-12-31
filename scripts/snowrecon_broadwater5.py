"""Broadwater one-ring comparisons. No published decisions or reservations."""

from pathlib import Path
import sys, hashlib, re, json
from unittest.mock import patch
from multiprocessing import get_context
import requests
import numpy as np
from shapely.ops import transform
import snowrecon_exposure as e
import snowrecon_mt_fs_blocks as mt
from snowrecon_exposure import a, n, sh, read, save, guard
from snowrecon_ut_blocks_finish import contact, connection

W = e.ROOT / ".west/bw47"
OUT = e.D / "snowrecon_us_broadwater5"
CARD = e.DOC / "broadwater5.json"
e.WORK = W
PID = "MT-24AF4791F228FF97"
ROOT = "43169520101010000"
EAST = "43169521302010000"
PAIR = n.key([ROOT, EAST])
REF = read(e.DOC / "broadwater/audit.json")
BASE = read(
    e.D
    / ("snowrecon_us_due_diligence/MB-" + PAIR.replace("+", "-") + ".neighbours.json")
)["neighbour_evidence"]
FLOOR = BASE["floor_m"]
URL = n.ob.co.DNRC


def init():
    e.setup()
    W.mkdir(exist_ok=True, parents=True)
    if not (W / "bytes").exists():
        save(W / "start", guard())
        (W / "bytes").write_text("0")
    guard()


def neighbours():
    def fetch(where="1=1", box=None):
        for prop, g in n.w.raw(URL, ["PARCELID", "OwnerName"], where, box):
            key = prop["PARCELID"]
            assert re.fullmatch("[0-9]{17}", key)
            yield key, g, n.ob.normalize(prop["OwnerName"])

    with patch.object(requests, "get", mt.metered):
        anchors = list(fetch("PARCELID IN ('" + ROOT + "','" + EAST + "')"))
        assert len(anchors) == 2 and anchors[0][2] and anchors[0][2] == anchors[1][2]
        area = sh.union_all([p for _, p, _ in anchors])
        fwd = n.w.projector(area.centroid.x)[0]
        ledger = {}
        geo = {}
        for i, p, token in fetch(box=area.buffer(0.0001).bounds):
            if not p.intersects(area):
                continue
            assert i not in ledger
            links = {}
            for j, q, _ in anchors:
                if j == i or not q.intersects(p):
                    continue
                v = contact(transform(fwd, p), transform(fwd, q))
                v["type"] = (
                    "overlap"
                    if v["overlap_m2"]
                    else "edge" if v["shared_m"] else "corner"
                )
                links[j] = v
            matched = token == anchors[0][2]
            reason = (
                "parent"
                if i == ROOT
                else (
                    "different or unknown ownership"
                    if not matched
                    else (
                        "eligible"
                        if any(v["connected"] for v in links.values())
                        else (
                            "corner only"
                            if all(v["type"] == "corner" for v in links.values())
                            else "overlap exceeds 5 m"
                        )
                    )
                )
            )
            ledger[i] = dict(
                block=PID if matched else None, contacts=links, reason=reason
            )
            if reason in ("parent", "eligible"):
                geo[i] = sh.geometry.mapping(p)
    save(W / "ledger", ledger)
    save(W / "geo", geo)
    print([(k, x["reason"]) for k, x in ledger.items()])


def geometry():
    return {k: sh.geometry.shape(v) for k, v in read(W / "geo").items()}


def acquire():
    assert read(n.CLAIMS)
    dem = REF["dem"]
    epsg = dem["epsg"]
    x, y, X, Y = dem["bounds"]
    p = sh.union_all(list(geometry().values()))
    footprint = a.route.project(n.row(PID, p))[1]
    print(footprint.bounds, dem["bounds"], flush=True)
    original = X
    X += 1500
    assert sh.box(x, y, X, Y).covers(footprint.buffer(60))
    urls = [v["url"] for v in dem["windows"]]
    assert all(v["cog"] for v in dem["windows"])
    ctx = get_context("spawn")
    rx, tx = ctx.Pipe(False)
    proc = ctx.Process(target=e.server, args=(tx, urls))
    proc.start()
    grids = {
        step: np.full(((Y - y) // step, (X - x) // step), np.nan, "float32")
        for step in [1, 3]
    }
    try:
        assert rx.poll(40)
        port = rx.recv()
        for rec in dem["windows"]:
            guard()
            with a.rio.Env(
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                GDAL_HTTP_MULTIRANGE="YES",
                GDAL_CACHEMAX=32000000,
            ), a.rio.open(
                f"/vsicurl/http://127.0.0.1:{port}" + e.path(rec["url"])
            ) as src:
                assert src.tags(ns="IMAGE_STRUCTURE").get(
                    "LAYOUT"
                ) == "COG" and src.res == (1, 1)
                win = a.rio.windows.Window(*rec["window"])
                if win.col_off + win.width < src.width:
                    win = a.rio.windows.Window(
                        win.col_off, win.row_off, win.width + 1500, win.height
                    )
                rec["expanded"] = list(win.flatten())
                raw = src.read(1, window=win, masked=True).filled(np.nan)
                for step, z in grids.items():
                    tmp = np.full_like(z, np.nan)
                    width = (original - x) // step
                    e.reproject(
                        raw,
                        tmp,
                        src_transform=src.window_transform(win),
                        src_crs=src.crs,
                        dst_transform=a.Affine(step, 0, x, 0, -step, Y),
                        dst_crs=epsg,
                        src_nodata=np.nan,
                        dst_nodata=np.nan,
                        resampling=(
                            e.Resampling.bilinear if step == 3 else e.Resampling.nearest
                        ),
                    )
                    if step == 3:
                        prior = np.full_like(tmp[:, :width], np.nan)
                        e.reproject(
                            raw[:, : rec["window"][2]],
                            prior,
                            src_transform=src.window_transform(win),
                            src_crs=src.crs,
                            dst_transform=a.Affine(step, 0, x, 0, -step, Y),
                            dst_crs=epsg,
                            src_nodata=np.nan,
                            dst_nodata=np.nan,
                            resampling=e.Resampling.bilinear,
                        )
                        tmp[:, :width] = prior
                    np.copyto(z, tmp, where=np.isnan(z))
                    del tmp
                print(rec["url"].split("/")[-1], (W / "bytes").read_text(), flush=True)
    finally:
        proc.terminate()
        proc.join()
    for step, z in grids.items():
        folder = W / str(step)
        folder.mkdir(exist_ok=True)
        assert guard() - z.nbytes > 5 * 2**30
        np.save(folder / "block.npy", z)
        save(
            folder / "block.info",
            dict(
                epsg=epsg,
                bounds=[x, y, X, Y],
                windows=dem["windows"],
                grid_m=step,
                sha256=hashlib.sha256(z.tobytes()).hexdigest(),
                free=guard(),
            ),
        )


PAD = n.ob.mt.west.PAD
STATE = n.ob.mt.MT + "2"
DD = read(e.D / "snowrecon_us_due_diligence" / (PID + ".json"))


def land():
    box = sh.union_all(list(geometry().values())).envelope.buffer(0.006)
    for key, url, fields, where in [
        (
            "pad",
            PAD,
            "OBJECTID,Mang_Name,Unit_Nm",
            "Own_Type <> 'PVT' OR Own_Type IS NULL",
        ),
        ("state", STATE, "OBJECTID", "1=1"),
    ]:
        with patch.object(requests, "get", mt.metered):
            r = requests.get(
                url + "/query",
                params=dict(
                    f="geojson",
                    returnZ="false",
                    returnM="false",
                    where=where,
                    outFields=fields,
                    outSR=4326,
                    geometry=",".join(map(str, box.bounds)),
                    geometryType="esriGeometryEnvelope",
                    inSR=4326,
                    spatialRel="esriSpatialRelIntersects",
                ),
                timeout=50,
            )
            r.raise_for_status()
            data = r.json()
        assert not data.get("exceededTransferLimit") and not data.get(
            "properties", {}
        ).get("exceededTransferLimit")
        rows = []
        for f in data["features"]:
            props = f["properties"]
            if not f.get("geometry"):
                continue
            g = sh.make_valid(sh.from_geojson(json.dumps(f["geometry"]))).intersection(
                box
            )
            if g.is_empty:
                continue
            forest = props.get("Mang_Name") == "USFS"
            rows.append(
                dict(
                    geometry=sh.geometry.mapping(g),
                    forest=forest,
                    unit=props.get("Unit_Nm") if forest else None,
                )
            )
        print(key, len(rows), set(t["unit"] for t in rows if t["forest"]))
        save(W / key, rows)


def polygons():
    public = sh.union_all(
        [
            sh.geometry.shape(v["geometry"])
            for src in ("pad", "state")
            for v in read(W / src)
        ]
    )
    return {k: p.difference(public) for k, p in geometry().items()}


def enumerate_groups():
    from itertools import combinations

    geo = geometry()
    graph = {k: set() for k in geo}
    for i, j in combinations(geo, 2):
        if connection([i, j], geo)["connected"]:
            graph[i].add(j)
            graph[j].add(i)
    keys = sorted(
        (n.key(group) for group in n.ob.groups(graph)), key=lambda k: (k.count("+"), k)
    )
    assert set(BASE["layout_keys"]) <= set(keys)
    return keys


def joined(k, geo):
    return sh.union_all([geo[i] for i in k.split("+")])


def travel():
    geo = polygons()
    rows = [
        [k, None, None, sh.geometry.mapping(joined(k, geo))] for k in enumerate_groups()
    ]
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", rows)]
    )
    save(W / "travel", {k: n.travel(data, k) for k in data["plots"]})


def raster(step):
    folder = W / str(step)
    info = read(folder / "block.info")
    x, y, X, Y = info["bounds"]
    return np.load(folder / "block.npy", mmap_mode="r"), a.Affine(
        step, 0, x, 0, -step, Y
    )


def details():
    z, t = raster(1)
    geo = geometry()
    area = sh.union_all(list(geo.values()))
    fwd, inv, _ = n.w.projector(area.centroid.x)
    nf = transform(
        fwd,
        sh.union_all(
            [
                sh.geometry.shape(v["geometry"])
                for v in read(W / "pad")
                if v["forest"] and v["unit"] == "Helena National Forest"
            ]
        ),
    )
    assert not nf.is_empty
    roads = n.roads(area, area.centroid.x)
    approach = transform(
        fwd,
        sh.MultiLineString(
            [s["line"] for s in DD["winter_access"]["path"]["segments"]]
        ),
    )
    out = {}
    for i, g in polygons().items():
        p = transform(fwd, g)
        full = transform(fwd, geo[i])
        overlap = {}
        for src in ("pad", "state"):
            layer = sh.union_all(
                [sh.geometry.shape(v["geometry"]) for v in read(W / src)]
            )
            cut = transform(fwd, geo[i].intersection(layer))
            v = n.ob.overlap(full, cut)
            overlap[src] = dict(area_m2=cut.area, depth_m=v["max_depth_m"] if v else 0)
        info = dict(
            forest_distance_m=p.distance(nf),
            road_gap_m=p.distance(roads),
            approach_gap_m=p.distance(approach),
            public=overlap,
            high=None,
        )
        if p.distance(nf) <= 5:
            band = a.geometry_mask(
                [p.intersection(nf.buffer(5.01))], z.shape, t, invert=True
            )
            indices = np.flatnonzero(band & np.isfinite(z))
            for idx in indices[np.argsort(-z.flat[indices], kind="stable")]:
                y, x = divmod(int(idx), z.shape[1])
                point = sh.Point(t * (x + 0.5, y + 0.5))
                if p.covers(point) and nf.distance(point) <= 5:
                    ll = transform(inv, point)
                    info["high"] = dict(
                        lot=i,
                        lon=ll.x,
                        lat=ll.y,
                        elevation_m=float(z.flat[idx]),
                        distance_m=nf.distance(point),
                    )
                    break
        out[i] = info
    save(W / "details", out)
    print(out, flush=True)


def missing(job):
    _, p, _ = a.route.project(job)
    out = {}
    for step in (1, 3):
        z, t = raster(step)
        win = (
            a.rio.windows.from_bounds(*p.buffer(10).bounds, t)
            .round_offsets()
            .round_lengths()
        )
        view = z[win.toslices()]
        m = a.geometry_mask(
            [p.buffer(5)], view.shape, a.rio.windows.transform(win, t), invert=True
        )
        out[str(step)] = dict(
            missing=int(np.isnan(view[m]).sum()), required=int(m.sum())
        )
    return out


def measure():
    n.WORK = W / "3"
    geo = polygons()
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    assert roads is not None
    prior = read(n.OUT / "layouts.json")
    retry = [
        k
        for k in BASE["layout_keys"]
        if prior[k]["fits"][str(FLOOR)]["status"] != "measured"
    ]
    assert len(retry) == BASE["pending"] == 8
    save(W / "retry", retry)
    keys = enumerate_groups()
    for key in [ROOT, PAIR] + [k for k in keys if k not in (ROOT, PAIR)]:
        guard()
        target = W / (key + ".result")
        if target.exists() or (key.count("+") >= 3 and key not in retry):
            continue
        polygon = joined(key, geo)
        job = dict(n.row(key, polygon), floor_m=FLOOR)
        cells = missing(job)
        if any(v["missing"] for v in cells.values()):
            save(
                target,
                dict(
                    status="pending",
                    reason="missing lidar on footprint plus 5 m",
                    cells=cells,
                ),
            )
            print(key, cells, flush=True)
            continue
        raw = {}
        analyse = a.analyse

        def capture(*args):
            raw.update(analyse(*args))
            return raw

        with patch.object(n, "roads", return_value=roads), patch.object(
            a, "analyse", capture
        ):
            r = n.evaluate(job)
        assert r["status"] == "measured"
        line = raw["return_line"]
        r.update(
            cells=cells,
            return_margin_m=r["return_m"] - 150,
            steep_pct=raw["pct_35p"],
            cat=raw["cat"],
            descent=line,
        )
        if r["cat"]:
            summit = sh.Point(r["cat"]["polyline"][-1])
            r["summit_lot"] = next(i for i in key.split("+") if geo[i].covers(summit))
            highs = [
                v["high"]
                for i, v in read(W / "details").items()
                if i in key.split("+") and v["high"]
            ]
            if highs:
                h = max(highs, key=lambda x: x["elevation_m"])
                fwd = n.w.projector(job["lon"])[0]
                r["summit_to_edge_cell_m"] = transform(fwd, summit).distance(
                    transform(fwd, sh.Point(h["lon"], h["lat"]))
                )
        if line:
            base = sh.Point(line["polyline"][-1])
            r["base_lot"] = next(i for i in key.split("+") if geo[i].covers(base))
            rec = e.measure("block", dict(job, line=line["polyline"]), W / "1")
            assert "avalanche_exposure" in rec, rec
            r["exposure"] = e.result(
                key, r["steep_max_run_m"], stored=dict(rec, grid="block")
            )
        else:
            r["exposure"] = dict(status="not_computed", reason="no mapped descent")
        print(key, r["return_m"], r["assessment"], flush=True)
        save(target, r)


def edge_route(key, r):
    """Additional route from the mapped base to the 3 m cell at the forest high point."""
    n.WORK = W / "3"
    job = n.row(key, joined(key, polygons()))
    _, p, inv = a.route.project(job)
    (z, t), _ = n.window(job)
    mask = a.geometry_mask([p], z.shape, t, invert=True)
    fwd = n.w.projector(job["lon"])[0]

    def index(ll):
        return np.ravel_multi_index(a.rio.transform.rowcol(t, *fwd(*ll)), z.shape)

    h = r["high"]
    dest = index((h["lon"], h["lat"]))
    base = index(r["descent"]["polyline"][-1])
    route = a.route.ascent(a.route.links(z, mask, p, t), z, base, dest, 25)
    if not route:
        return dict(connected=False)
    trace = a.route.describe(route, z, t, p, inv)
    steep = e.slope(z, 3) > 35
    _, sus = a.route.terrain.steep_runs(z, steep & mask, 3)
    return dict(
        connected=True,
        clear=n.clear(trace, sus, t, p, fwd),
        length_m=trace["length_m"],
        max_deg=trace["max_deg"],
        polyline=trace["polyline"],
        endpoint_gap_m=sh.Point(fwd(h["lon"], h["lat"])).distance(
            sh.Point(fwd(*trace["polyline"][-1]))
        ),
    )


def choice(rows, retain_parent=True):
    def qualifies(r):
        return (
            r["status"] == "measured"
            and r["assessment"] in ("pass", "steep terrain review")
            and r["cat_clear"]
            and r["return_clear"]
            and r["road_link"]["connected"]
            and r["high"]
            and r["public_depth_m"] <= 5
        )

    eligible = [
        k
        for k, r in rows.items()
        if (not retain_parent or ROOT in k.split("+")) and qualifies(r)
    ]
    return min(
        eligible,
        key=lambda k: (
            k.count("+"),
            -rows[k]["return_m"],
            rows[k]["approach_gap_m"],
            -rows[k]["days"],
            k,
        ),
        default=None,
    )


def line(k, r):
    if r["status"] == "reserve":
        return k + " · reserve · " + r["reason"]
    if r["status"] == "pending":
        return (
            k
            + " · pending · "
            + " · ".join(
                f"{v['missing']}/{v['required']} missing {s} m cells"
                for s, v in r["cells"].items()
            )
        )
    x = r["exposure"]
    label = "clears terrain checks" if r["assessment"] == "pass" else r["assessment"]
    link = (
        f"{r['road_link']['distance_m']} m"
        if r["road_link"]["connected"]
        else "unverified"
    )
    return (
        f"{k} · {label} · vertical above floor {r['vertical_m']} m · return {r['return_m']} m ({r['return_margin_m']:+} m vs 150 m) · cat {'clear' if r['cat_clear'] else 'not clear'} · descent {'clear' if r['return_clear'] else 'not clear'} · road gap {r['road_m']} m · mapped road link {link} · {r['days']} days · {r['steep_pct']}% above 35° · "
        + (e.display(x) if x["status"] == "computed" else x["reason"])
    )


def reconcile():
    """Join #313 by the exact set and preserve its published verdict on both cards."""
    info = read(OUT / "comparison.json")
    handoff = read(OUT / "handoff.json")
    cards = read(CARD)
    audit = read(OUT / "window-check.json")
    verdicts = {
        r["id"]: r for r in read(e.D / "snowrecon_us_lead_verdicts.json")["sites"]
    }
    published = {
        r["snowrecon_id"]: r for r in read(e.DOC / "owner-blocks/layouts.json")["rows"]
    }
    notes = {}
    for k, control in audit["checks"].items():
        pid = "MB-" + k.replace("+", "-")
        prior = published[pid]
        assert prior["parcel"].split(" + ") == k.split("+")
        current = info["layouts"][k]
        fields = ("return_m", "vertical_m", "steep_max_run_m")
        old = {f: prior[f] for f in fields}
        new = {f: current[f] for f in fields}
        assert (
            old == control["published_window"] and new == control["comparison_window"]
        )
        delta = {f: new[f] - old[f] for f in fields}
        current["published_lead"] = dict(
            id=pid,
            verdict=verdicts[pid]["verdict"],
            lidar=verdicts[pid]["lidar"],
            published=old,
            comparison=new,
            change_m=delta,
            reason="Source window used for bilinear resampling. See window-check.json.",
        )
        notes[pid] = (
            f"{pid} · existing lidar-confirmed lead with open items. Published #313 → comparison · return {old['return_m']} → {new['return_m']} m ({delta['return_m']:+} m) · vertical {old['vertical_m']} → {new['vertical_m']} m ({delta['vertical_m']:+} m) · longest steep run {old['steep_max_run_m']} → {new['steep_max_run_m']} m ({delta['steep_max_run_m']:+} m)."
        )
    explanation = "The published lead keeps #313’s figures. This comparison uses the common Broadwater grid. Changing the resampling window alone reproduced the difference with the same parcel geometry, floor and evaluator."
    east = next(r for r in REF["layouts"] if r["site"] == PID and r["best"])
    values = {
        name: {f: east[name][f] for f in ("return_m", "vertical_m")}
        for name in ("measurement", "reference")
    }
    assert all(info["layouts"][PAIR][f] == v for f, v in values["measurement"].items())
    info["layouts"][PAIR]["audit_414"] = values
    east_note = "Eastern pair · matches #414’s common-window measurement (287.39208984375 m return, 362.1197147717585 m vertical). Its separate reference records 287.665283203125 m return and 362.0977421155085 m vertical."
    cards.update(published=notes, explanation=explanation, eastern=east_note)
    for row in (info, handoff):
        if "owner_class" in row:
            row["owner_type"] = dict(
                value="private", classification=row.pop("owner_class")
            )
    handoff["published_lead"] = info["layouts"][info["best"]]["published_lead"]
    save(OUT / "comparison.json", info)
    save(OUT / "handoff.json", handoff)
    save(CARD, cards)


def publish():
    OUT.mkdir(exist_ok=True)
    details = read(W / "details")
    retry = read(W / "retry")
    travel_data = read(W / "travel")
    rows = {}
    for k in enumerate_groups():
        path = W / (k + ".result")
        members = [details[i] for i in k.split("+")]
        high = max(
            (v["high"] for v in members if v["high"]),
            key=lambda x: x["elevation_m"],
            default=None,
        )
        r = (
            read(path)
            if path.exists()
            else dict(
                status="reserve",
                reason="A smaller layout clears terrain and reaches the forest edge",
            )
        )
        if r["status"] == "reserve":
            assert k.count("+") >= 3 and k not in retry
        r.update(
            high=high,
            approach_gap_m=min(v["approach_gap_m"] for v in members),
            public_depth_m=max(
                x["depth_m"] for v in members for x in v["public"].values()
            ),
            getting_there_km=travel_data[k],
            retry_416=k in retry,
        )
        rows[k] = r
    best = choice(rows)
    assert best and best.count("+") < 3
    assert rows[PAIR]["return_m"] == 287.39208984375
    smallest = choice(rows, False)
    chosen = rows[best]
    triple = n.key([ROOT, EAST, chosen["high"]["lot"]])
    for k in {best, smallest, triple}:
        rows[k]["edge_route"] = edge_route(k, rows[k])
    high = chosen["high"]
    dd = DD["winter_road_evidence"]
    assert dd["segments"][-1]["route"]["ROUTE_ID"] == "C000014E"
    match = "MB-" + best.replace("+", "-")
    screen = (e.DOC / "land-screen.js").read_text()
    club = (
        "no resort or club evidence"
        if f'["{match}", "no resort or club evidence", false]' in screen
        else "unresolved"
    )
    info = dict(
        existing_screen=dict(
            layout=match if club != "unresolved" else None, result=club
        ),
        site=PID,
        block=PID,
        owner_class=DD["owner_type"]["result"],
        floor_m=FLOOR,
        ledger=read(W / "ledger"),
        lots=details,
        layouts=rows,
        best=best,
        fewest_terrain_lots=smallest,
        both_corners=triple,
        approach_unverified_m=dd["unknown_km"] * 1000,
    )
    save(OUT / "comparison.json", info)
    save(
        OUT / "handoff.json",
        dict(
            site=PID,
            layout=best,
            added_lots=sorted(set(best.split("+")) - {ROOT}),
            owner_class=info["owner_class"],
            getting_there_km=chosen["getting_there_km"],
            review=[
                "grant and deed limits",
                "easements",
                "winter road and legal access",
                "listing",
                "resort or club",
                "buildings and assessed value",
            ],
            status="comparison only · checks pending",
        ),
    )
    save(
        OUT / "sources.json",
        dict(
            start_free=read(W / "start"),
            end_free=guard(),
            meter=int((W / "bytes").read_text()),
            limit=n.LIMIT,
            dnrc=URL,
            pad=PAD,
            state=STATE,
            forest="Helena National Forest",
            grids=[read(W / str(s) / "block.info") for s in (1, 3)],
        ),
    )
    edge = chosen["edge_route"]
    assert edge["connected"] and edge["clear"]
    lines = [
        f"{len(info['ledger'])-1} other parcels reviewed around the parent and eastern lot. {sum(r['status']=='measured' for r in rows.values())} measured layouts. {sum(r['status']=='pending' for r in rows.values())} pending. {sum(r['status']=='reserve' for r in rows.values())} reserves.",
        f"Smallest extension connecting the parent to the forest edge · {best} · terrain comparison only. Published results unchanged.",
        f"Highest private cell within 5 m of the forest · {high['lot']} · {high['elevation_m']} m elevation · {high['distance_m']} m from the PAD-US boundary. Cat summit on {chosen['summit_lot']}, {chosen['summit_to_edge_cell_m']} m from that cell. Return base on {chosen['base_lot']}.",
        f"Additional cat route from the base to within {edge['endpoint_gap_m']} m of the high cell · {edge['length_m']} m long · maximum grade {edge['max_deg']}° · clear of sustained steep cells.",
        f"Mapped approach to MDT C000014E · {chosen['approach_gap_m']} m gap to the route · {info['approach_unverified_m']} m before published winter service. Plowing and legal access unknown.",
        f"Ranch entity · existing screen · {club}. Buildings and assessed value unknown. No new lead.",
        "No mapped conservation easement in the earlier Broadwater check. Grant and deed terms, legal access and sale status unknown. Verify the small federal mineral intersection on 43169519101010000.",
        "Getting there · "
        + " · ".join(
            f"{name} {v} km"
            for name, v in zip(
                [
                    "airstrip",
                    "public airport",
                    "airline airport",
                    "major airport",
                    "town",
                    "city 50k",
                    "city 100k",
                ],
                chosen["getting_there_km"].values(),
            )
        ),
    ]
    for label, k in [
        ("Parent", ROOT),
        ("Known eastern pair", PAIR),
        (
            "Smallest terrain layout · "
            + str(rows[smallest]["approach_gap_m"])
            + " m to the parent approach",
            smallest,
        ),
        ("Forest-edge choice with parent", best),
        ("Western summit and eastern return base", triple),
    ]:
        lines.append(label + " · " + line(k, rows[k]))
    save(
        CARD,
        dict(site=PID, lines=lines, comparisons=[line(k, r) for k, r in rows.items()]),
    )
    reconcile()
    print(lines[:2])


if __name__ == "__main__":
    init()
    for cmd in sys.argv[1:]:
        {
            "neighbours": neighbours,
            "land": land,
            "acquire": acquire,
            "travel": travel,
            "details": details,
            "measure": measure,
            "publish": publish,
            "reconcile": reconcile,
        }[cmd]()
