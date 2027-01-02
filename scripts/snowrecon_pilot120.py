"""Staged, byte-limited MT native replay and Kenai LAZ control pilot."""

import json, threading, requests
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse
import snowrecon_mt119 as old
from snowrecon_corners118 import read, save, US, sh, a, cache, GiB
import snowrecon_corners118 as desk
import snowrecon_remainder104 as q
import snowrecon_native97 as native
import snowrecon_stops110 as stops

D = Path("data/snowrecon_us_pilot120")
W = Path("/tmp/sra120-UsaA")
lock = threading.Lock()
reserved = 0
region = "MT"


def stage(label):
    if label == "start" and not W.exists():
        W.mkdir(mode=0o700)
        (W / desk.marker).write_text(desk.marker)
    with patch.object(desk, "D", D):
        desk.clean(W, label)


def log(**kw):
    with lock, patch.object(desk, "D", D):
        desk.log(**kw)


def guard():
    d = desk.df()
    if d["free"] < 6 * GiB:
        raise RuntimeError("disk stop")
    return d["free"]


def get(
    tag, url, params=None, headers=None, cap=4 * 2**20, expected=None, binary=False
):
    global reserved
    host = urlparse(url).hostname
    with lock:
        logs = [json.loads(l) for l in (D / "disk.jsonl").read_text().splitlines()]
        from datetime import datetime, timezone

        statuses = [r for r in logs if r.get("host") == host]
        if any(r["status"] in (401, 403) for r in statuses):
            raise RuntimeError("host stopped")
        limits = [r for r in statuses if r["status"] == 429]
        if limits and (
            len(limits) > 1
            or (
                datetime.now(timezone.utc) - datetime.fromisoformat(limits[0]["utc"])
            ).total_seconds()
            < max(120, limits[0].get("retry_after", 0))
        ):
            raise RuntimeError("rate limit")
        used = sum(r.get("bytes", 0) for r in logs if r.get("region") == region)
        if used + reserved + cap > GiB * (2 if region == "AK" else 1):
            raise RuntimeError("meter")
        item = dict(
            **desk.df(), kind=tag, region=region, host=host, bytes=0, status="error"
        )
        assert item["free"] >= 6 * GiB
        reserved += cap
    try:
        with requests.get(
            url,
            params=params,
            headers=headers or {"Accept-Encoding": "identity"},
            timeout=55,
            stream=True,
            allow_redirects=False,
        ) as r:
            item["status"] = r.status_code
            if r.status_code == 429:
                item["retry_after"] = int(r.headers.get("Retry-After", "120"))
            if r.status_code != (206 if headers else 200):
                raise OSError(f"HTTP {r.status_code}")
            if expected and r.headers.get("Content-Range") != expected:
                raise OSError("range")
            data = r.raw.read(cap)
            item["bytes"] = len(data)
            if headers:
                assert len(data) == cap
                return r.headers, data
            assert len(data) < cap
            if binary:
                return data
            result = json.loads(data)
            if "error" in result:
                raise OSError("service error " + str(result["error"].get("code")))
            return result
    finally:
        with lock:
            reserved -= cap
            with patch.object(desk, "D", D):
                desk.log(**item)


def chunk(method, url, headers, count, expected):
    assert method == "GET"
    return get("native range", url, headers=headers, cap=count, expected=expected)


def parcels(ids):
    d = get(
        "DNRC shapes",
        q.c.url,
        dict(
            where="PARCELID IN (" + ",".join(map(repr, sorted(ids))) + ")",
            outFields="PARCELID",
            outSR=4326,
            geometryPrecision=9,
            f="geojson",
        ),
    )
    roots = {v["properties"]["PARCELID"]: q.c.geometry(v) for v in d["features"]}
    assert roots.keys() == set(ids)
    return roots


def trial_fit(key):
    row = read(old.D / "extended.json")[key]
    return row.get("sensitivity", row)["fit"]


def separate_trial(key, v):
    row = read(old.D / "extended.json")[key]
    if row.get("status") != "floor_sensitive" or "sensitivity" in v:
        return
    assert v["fit"] == row["sensitivity"]["fit"]
    trial = {i: v.pop(i) for i in ("fit", "replay_fit", "measurement", "stops")}
    trial["added_proxy"] = v.pop("added")
    independent = {
        k: z
        for k, z in trial["measurement"].items()
        if k
        in (
            "return_m",
            "cat_clear",
            "return_line_clear",
            "steep_max_run_m",
            "pct_35p",
            "line",
            "required",
            "missing",
        )
    }
    v.update(
        status="floor_sensitive",
        route_lots=row["route_lots"],
        fit=row["fit"],
        measurement=independent,
        sensitivity=trial,
        discretion=False,
        lead=False,
    )


def part0():
    stage("start")
    changes = read(old.D / "extensions.json")
    terrain = read(old.D / "terrain.json")
    land = read(US / "corners104/land.json")
    bounds = read(US / "corners104/boundary.json")
    out = {}
    for root, r in changes.items():
        for k, c in r["extensions"].items():
            if c["status"] not in ("floor_via_extension", "floor_sensitive"):
                continue
            lots = k.split("+")
            t = terrain[k]
            record = out[k] = dict(
                lots=lots,
                original=root,
                added=c["roles"],
                fit=trial_fit(k),
                travel=read(old.D / "travel.json")[k],
                lead=False,
            )
            if t["kind"] == "archived native":
                record.update(
                    status="archived benchmark · steep review",
                    measurement=t["measurement"],
                    rule10="unresolved",
                    source="sweetgrass/sweetgrass.json",
                )
                continue
            checks = {i: land[i] for i in lots}
            assert all(x["land"] == "unresolved" for x in checks.values())
            record.update(
                rule10=checks,
                neighbours="corners104/neighbours.json",
                boundary={i: bounds[i]["sources"] for i in lots},
            )
            assert all(
                max(z["width_m"], z["depth_m"]) <= 5
                for b in record["boundary"].values()
                for z in b.values()
            )
    save(D / "finds.json", out)
    ids = {i for v in out.values() if "measurement" not in v for i in v["lots"]}
    shapes = parcels(ids)
    save(W / "part0", {i: g.wkb_hex for i, g in shapes.items()})


def setup():
    n = native
    n.b.W = n.b.idaho.b.W = n.b.rb.W = n.n.WORK = n.n.audit.WORK = n.a.e.WORK = W
    n.b.rb.disk = n.a.e.guard = n.n.guard = n.n.audit.guard = n.b.idaho.b.disk = guard
    (W / "results").mkdir(exist_ok=True)
    (W / "bytes").touch()
    if not (W / "bytes").read_text():
        (W / "bytes").write_text("0")


def catalog(bounds):
    for precision in (5, 8, 6):
        try:
            d = get(
                "TNM DEM",
                a.rt.TNM,
                dict(
                    bbox=",".join(format(x, f".{precision}f") for x in bounds),
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    max=500,
                    outputFormat="JSON",
                ),
            )
            break
        except OSError as e:
            if precision == 6 or str(e) not in ["HTTP 504", "HTTP 502", "HTTP 503"]:
                raise
    assert d["total"] == len(d["items"])
    return sorted({x["downloadURL"] for x in d["items"]})


def measure(label, g, v):
    setup()
    n = native
    job = n.n.row(label, g)
    epsg, p, inv = a.rt.project(job)
    with patch.object(old.gate.sl, "fetch", old.cached):
        fit = a.gate.site_fit(g)
    print(label, fit["n"], fit["floor_m"], g.centroid, v["fit"]["lat"], flush=True)
    assert all(fit[i] == v["fit"][i] for i in ["n", "r2", "floor_m"])
    v["replay_fit"] = fit
    if "urls" not in v:
        v["urls"] = catalog(a.transform(inv, p.buffer(500).envelope).bounds)
    print(label, len(v["urls"]), flush=True)
    if not v["urls"]:
        v.update(status="no_valid_product", valid=0)
        return
    save(W / "jobs", {label: job})
    save(W / (label + ".json"), v["urls"])
    if not (W / (label + ".identity")).exists():
        with patch.object(n, "chunk", chunk), patch.object(
            n.requests, "head", n.size
        ), patch.object(n.n.audit, "fetch_range", chunk):
            n.b.window(label)
    v["grid"] = info = read(W / (label + ".info"))
    v["identity"] = checks = read(W / (label + ".identity"))
    assert checks and all(
        t["different"] == 0 and t["resolution_m"] == 1 for t in checks
    )
    v["valid"] = sum(t["valid"] for t in checks)
    if info["missing"] or fit["floor_m"] is None:
        v["status"] = (
            "no_valid_product"
            if not v["valid"]
            else "partial coverage" if info["missing"] else "floor_near_miss"
        )
        return
    import shutil

    for code, (_, poly) in n.n.county_shapes().items():
        if not g.envelope.buffer(0.025).intersects(poly):
            continue
        name = f"tl_2025_{code}_roads.zip"
        dest = W / name
        if dest.exists():
            continue
        src = n.n.w.CACHE / name
        if src.exists():
            shutil.copyfile(src, dest)
        else:
            dest.write_bytes(
                get(
                    "Census roads",
                    "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + name,
                    cap=40 * 2**20,
                    binary=True,
                )
            )
    with patch.object(n.n.w, "CACHE", W):
        n.b.idaho.b.grid(label)
    n.b.idaho.b.replay(
        (label, dict(extension=False, county=label, fit=fit), job["geometry"])
    )
    raw = read(W / "results" / label)
    v["measurement"] = raw
    z, t, roads = n.b.idaho.b.grid(label)
    z3, t3 = stops.route_grid(z, t, epsg)
    v["stops"] = stops.stops(z3, t3, p, roads, fit["floor_m"])
    for name, hit in v["stops"].items():
        if isinstance(hit, dict) and "start_cell" in hit:
            hit["start_m"] = float(z3.flat[hit["start_cell"]])
            hit["floor_margin_m"] = hit["start_m"] - fit["floor_m"]
    if raw.get("line"):
        line = a.transform(n.n.w.projector(job["lon"])[0], sh.LineString(raw["line"]))
        v["exposure"] = n.a.e.exposure(
            z, t, n.n.audit.geometry_mask([p], z.shape, t, invert=True), line
        )
    v["status"] = "measured"
    print(label, v["stops"], flush=True)


def first():
    rows = read(D / "finds.json")
    geo = read(W / "part0")
    for i, (k, v) in enumerate(rows.items()):
        if "status" in v:
            continue
        g = a.transform(
            q.edge.ll, sh.union_all([sh.from_wkb(geo[j]) for j in v["lots"]])
        )
        try:
            measure("prior" + str(i), g, v)
        finally:
            save(D / "finds.json", rows)


def roles():
    setup()
    shapes = {i: sh.from_wkb(v) for i, v in read(W / "part0").items()}
    out = {}
    for j, (k, v) in enumerate(read(D / "finds.json").items()):
        if not k.startswith("180496"):
            continue
        trial = out[k] = {}
        grid = "prior" + str(j)
        save(
            W / "jobs",
            {
                grid: native.n.row(
                    grid,
                    a.transform(
                        q.edge.ll, sh.union_all([shapes[u] for u in v["lots"]])
                    ),
                )
            },
        )
        line = a.transform(q.edge.xy, sh.LineString(v["measurement"]["line"]))
        for i in v["lots"]:
            key = grid + "minus" + i
            g = a.transform(
                q.edge.ll, sh.union_all([shapes[u] for u in v["lots"] if u != i])
            )
            with patch.object(old.gate.sl, "fetch", old.cached):
                fit = a.gate.site_fit(g)
            native.b.idaho.b.replay(
                (
                    key,
                    dict(extension=False, county=grid, fit=v["fit"]),
                    sh.geometry.mapping(g),
                )
            )
            z = read(W / "results" / key)
            trial[i] = dict(
                return_on_lot_m=line.intersection(shapes[i]).length,
                remaining_fit=fit,
                diagnostic_only=True,
                held_floor_m=v["fit"]["floor_m"],
                without_days=z["days"],
                without_return_m=z["return_m"],
                capacity_delta=v["measurement"]["days"] - z["days"],
                without_vertical_m=z["vertical_m"],
            )
            print(
                i, trial[i]["capacity_delta"], trial[i]["return_on_lot_m"], flush=True
            )
            save(D / "roles.json", out)


def diligence():
    import snowrecon_sale_title as st
    import snowrecon_broadwater114 as roads

    shapes = {i: sh.from_wkb(v) for i, v in read(W / "part0").items()}
    g = a.transform(q.edge.ll, sh.union_all(list(shapes.values())))
    day = desk.df()["utc"][:10]
    dd = dict(
        checked=day,
        recorded_class=read(US / "corners104/layouts.json")["18049628101010000"][
            "recorded_class"
        ],
        deed_limits="unknown",
        exchange="unknown",
        winter_access="unknown",
        sale_status="unknown",
        affiliation="unresolved",
        lots={},
    )
    with patch.object(st, "DAY", day):
        sources, sales = st.sales(
            [
                dict(
                    id=i,
                    geometry=sh.geometry.mapping(a.transform(q.edge.ll, p)),
                    lots=[i],
                    state="MT",
                )
                for i, p in shapes.items()
            ]
        )
    dd["sale_sources"] = [
        dict(file=v["file"], refreshed=v["refreshed"]) for v in sources
    ]
    links = read(US / "corners104/neighbours.json")["18049628101010000"]
    with q.edge.fiona.open(
        "/vsizip/" + str(cache / "us/bigbelt-seam/mt.zip") + "/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Easement_State_MT",
        include_fields=["Des_Tp"],
    ) as src:
        for i, p in shapes.items():
            hits = [
                sh.geometry.shape(v.geometry).intersection(p)
                for v in src.filter(bbox=p.bounds)
            ]
            dd["lots"][i] = dict(
                neighbours=links[i],
                padus4_easement_m2=sh.union_all(hits).area,
                listed_count=sales[i]["listed_count"],
                nearby250=len(sales[i]["matches"]),
            )
    snow = roads.sources["roads"]["plow"]
    dd["winter_source"] = snow["source"]
    try:
        with patch.object(
            roads, "get", lambda url, params: get("MDT winter roads", url, params)
        ):
            parts = roads.query(
                snow["source"], g.envelope.buffer(0.12), "CC_LOS_ID", snow["where"]
            )
        dd["winter_lines"] = len(parts)
        if parts:
            for i, p in shapes.items():
                dd["lots"][i]["plow_distance_m"] = min(
                    a.transform(roads.f, a.transform(q.edge.ll, p)).distance(t)
                    for t, _ in parts
                )
    except (OSError, ValueError) as e:
        dd["winter_error"] = type(e).__name__
    save(D / "dd.json", dd)


def finish0():
    diligence()
    rows = read(D / "finds.json")
    for k, v in rows.items():
        if k.startswith("4011"):
            v.update(
                dd="sweetgrass-rule7/refresh.md",
                neighbours="sweetgrass/sweetgrass.json",
            )
            continue
        r = v["measurement"]
        r["legacy_status"] = r.pop("status", r.get("legacy_status"))
        assert v["stops"]["above_within"] and v["stops"]["best"]["floor_margin_m"] >= 0
        v["status"] = a.gate.decision(
            native.b.raw_inputs(r),
            v["fit"],
            native_verified=True,
            lots=list(v["boundary"].values()),
            cat_clear=r["cat_clear"],
            descent_clear=r["return_line_clear"],
            land="unresolved",
        )
        v["dd"] = "dd.json"
        trial = read(D / "roles.json")[k]
        v["native_roles"] = {
            i: (
                "return_lot"
                if t["return_on_lot_m"] > 0
                else "capacity_lot" if t["capacity_delta"] > 0 else "centroid_only"
            )
            for i, t in trial.items()
        }
        separate_trial(k, v)
    save(D / "finds.json", rows)
    stage("part0")


def ranks():
    path = D / "ranks.json"
    rows = read(path) if path.exists() else {}
    for n in [117, 118]:
        folder = D.parent / f"snowrecon_us_corners{n}"
        for r in read(folder / "screen.json"):
            rank = str(r["rank"])
            if r["rank"] not in [538, 540, 559, 578, 597, 603, 626] or rank in rows:
                continue
            v = next(
                x
                for x in r["layouts"]
                if x.get("tile") or (x.get("screen") or {}).get("best")
            )
            k = "+".join(v["lots"])
            rows[rank] = dict(
                lots=v["lots"],
                fit=v["fit"],
                travel=(
                    read(folder / "travel.json")[k]
                    if n == 118
                    else read(old.D / "travel.json")[k]
                ),
                flags={i: r["flags"][i] for i in v["lots"]},
                neighbours="corners" + str(n) + "/screen.json",
                lead=False,
            )
    save(path, rows)
    if not (W / "retained").exists():
        if not (W / "footprints").exists():
            shapes = parcels(
                [r["lots"][0] for r in rows.values() if r["fit"]["n"] >= 6]
            )
            save(W / "footprints", {i: g.wkb_hex for i, g in shapes.items()})
        with patch.object(desk, "W", W), patch.object(
            desk,
            "metadata",
            lambda tag, url, params, **kw: get(tag, url, params, cap=32 * 2**20),
        ):
            desk.public_ids()
            desk.recover_boundaries()
            guard()
            desk.local_layers()
    geo = read(W / "retained")
    from concurrent.futures import ThreadPoolExecutor

    def lookup(v):
        if "urls" in v:
            return
        if v["fit"]["n"] == 5:
            bounds = next(
                x["bbox"]
                for x in read(desk.prev.D / "shortlist.json")
                if x["lots"] == v["lots"]
            )
        else:
            g = a.transform(q.edge.ll, sh.from_wkb(geo[v["lots"][0]]["kept"]))
            epsg, p, inv = a.rt.project(native.n.row("rank", g))
            bounds = a.transform(inv, p.buffer(500).envelope).bounds
        try:
            v["urls"] = catalog(bounds)
        except OSError as e:
            v["catalog_error"] = str(e)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lookup, rows.values()))
    save(path, rows)
    for rank, v in rows.items():
        if "urls" not in v:
            continue
        if "status" in v:
            continue
        print("rank", rank, flush=True)
        try:
            if v["fit"]["n"] == 5:
                prior = next(
                    x
                    for x in read(desk.prev.D / "shortlist.json")
                    if str(x["rank"]) == rank
                )

                if v["urls"] == prior["urls"]:
                    v.update(
                        valid=0,
                        identity=prior.get("identity", []),
                        status="no_valid_product",
                        basis="same TNM URLs as #738",
                        station_gate="floor_near_miss",
                    )
                else:
                    v.update(status="floor_near_miss", valid=None)
            else:
                item = geo[v["lots"][0]]
                v["boundary"] = item["checks"]
                g = a.transform(q.edge.ll, sh.from_wkb(item["kept"]))
                measure("rank" + rank, g, v)
        finally:
            save(path, rows)


def finish_mt():
    rows = read(D / "ranks.json")
    geo = read(W / "retained")
    ids = {
        i
        for v in read(D / "finds.json").values()
        if "native_roles" in v
        for i in v["lots"]
    }
    shapes = parcels(ids)
    for v in rows.values():
        assert "status" in v
        if "catalog_error" in v:
            v["earlier_error"] = v.pop("catalog_error")
        if v["fit"]["n"] >= 6:
            i = v["lots"][0]
            shapes[i] = sh.from_wkb(geo[i]["kept"])
            assert v["stops"]["qualifying"] == 0
            v.update(reason="return under 150 m", discretion=False)
    save(D / "ranks.json", rows)
    save(
        D / "outlines.json",
        {i: sh.geometry.mapping(a.transform(q.edge.ll, p)) for i, p in shapes.items()},
    )
    stage("montana")


def select():
    import gzip

    root = D.parent / "snowrecon_us_mask70"
    fits = json.load(gzip.open("data/gate76d/kenai.json.gz"))
    triage = read(root / "AK-triage.json")
    classes = read(root / "kenai.json")
    assert len(fits) == 1281
    rows = {}
    for k, r in fits.items():
        f = r["fit"]
        v = triage[k]
        if f["n"] < 6 or f["r2"] < 0.4 or v["relief_m"] < 150:
            continue
        ids = k.split("+")
        if not all(classes[i]["category"] == "private" for i in ids):
            continue
        assert len(ids) == 1 and v["basis"] == "same_owner"
        rows[k] = dict(
            lots=ids,
            fit=f,
            proxy=v,
            travel=v["getting_there_km"],
            lead=False,
            method="laz_463_pilot",
        )
    assert 0 < len(rows) <= 3
    return rows


def kenai():
    global region
    region = "AK"
    import re
    from snowrecon_owner_blocks import normalize
    from pyproj import Transformer

    proj = Transformer.from_crs(4326, 3338, always_xy=True).transform
    rows = select()
    url = read(D.parent / "snowrecon_ak_blocks/sources.json")["kenai"]["url"] + "/query"

    def query(**kw):
        d = get(
            "KPB",
            url,
            dict(
                outFields="PARCEL_ID,OWNER,OWN_TYPE_1",
                outSR=4326,
                geometryPrecision=9,
                f="geojson",
                **kw,
            ),
        )
        assert not d.get("exceededTransferLimit") and len(d["features"]) < 1000
        out = {}
        for feature in d["features"]:
            p = feature["properties"]
            tag = normalize(p["OWNER"] or "")
            if re.search(
                "redact|unknown|withheld|unavailable|not available|confidential|opt.?out|suppress|restrict",
                tag or "",
                re.I,
            ):
                tag = None
            out[p["PARCEL_ID"]] = (
                sh.geometry.shape(feature["geometry"]),
                p["OWN_TYPE_1"],
                tag,
            )
        return out

    first = query(where="PARCEL_ID IN ('" + "','".join(rows) + "')")
    area = sh.union_all([p[0] for p in first.values()]).envelope.buffer(0.001)
    ring = query(
        geometry=",".join(map(str, area.bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        where="1=1",
    )
    for k, v in rows.items():
        g, c, tag = ring[k]
        assert c == "Private" and g.equals(first[k][0])
        p = a.transform(proj, g)
        near = []
        for i, (q0, cls, other) in ring.items():
            if i == k:
                continue
            q1 = a.transform(proj, q0)
            if p.distance(q1) > 5:
                continue
            near.append(
                dict(
                    parcel=i,
                    gap_m=p.distance(q1),
                    shared_m=p.boundary.intersection(q1.boundary).length,
                    private=cls == "Private",
                    same=bool(tag == other) if tag and other else None,
                )
            )
        v.update(
            geometry=sh.geometry.mapping(g),
            category=c,
            neighbors=near,
            center_offset_m=p.distance(
                a.transform(proj, sh.Point(v["fit"]["lon"], v["fit"]["lat"]))
            ),
        )
    save(D / "kenai.json", rows)


def inventory():
    global region
    region = "AK"
    from concurrent.futures import ThreadPoolExecutor

    rows = read(D / "kenai.json")

    def fetch(k):
        label = "LPC"
        g = sh.geometry.shape(rows[k]["geometry"])
        for precision in (7, 8, 9):
            try:
                d = get(
                    "TNM " + label,
                    a.rt.TNM,
                    dict(
                        bbox=",".join(format(x, f".{precision}f") for x in g.bounds),
                        datasets="Lidar Point Cloud (LPC)",
                        max=100,
                        outputFormat="JSON",
                    ),
                )
                assert d["total"] == len(d["items"]) and not d.get("errors")
                save(W / (k + label), d["items"])
                print(k, label, d["total"], flush=True)
                return
            except OSError as e:
                if str(e) not in ("HTTP 504", "HTTP 502", "HTTP 503") or precision == 9:
                    raise

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, rows))


def download(url):
    global region
    region = "AK"
    import subprocess, hashlib
    import snowrecon_jeff_lpc as j

    path = W / "tile.laz"
    guard()
    h, _ = get(
        "LAZ size",
        url,
        headers={"Range": "bytes=0-0", "Accept-Encoding": "identity"},
        cap=1,
    )
    n = int(h["Content-Range"].split("/")[1])
    assert n < GiB and not path.exists()
    guard()
    with path.open("xb") as f:
        for x in range(0, n, 4 * 2**20):
            end = min(n, x + 4 * 2**20)
            _, chunk = get(
                "LAZ",
                url,
                headers={"Range": f"bytes={x}-{end-1}", "Accept-Encoding": "identity"},
                cap=end - x,
                expected=f"bytes {x}-{end-1}/{n}",
            )
            f.write(chunk)
    assert path.stat().st_size == n
    meta = json.loads(subprocess.check_output([j.PDAL, "info", "--metadata", path]))[
        "metadata"
    ]
    print(
        meta["srs"]["proj4"],
        meta["srs"]["units"],
        meta["count"],
        meta["minz"],
        meta["maxz"],
        flush=True,
    )
    save(
        W / "metadata",
        dict(
            url=url,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            bytes=n,
            srs=meta["srs"]["proj4"],
            units=meta["srs"]["units"],
            count=meta["count"],
        ),
    )


def control_inventory():
    global region
    region = "AK"
    rows = read(D / "kenai.json")
    urls = catalog(
        sh.union_all([sh.geometry.shape(v["geometry"]) for v in rows.values()]).bounds
    )
    print(urls)
    assert not urls
    save(W / "controls", urls)


def analyze(v):
    import subprocess
    import numpy as np
    import snowrecon_jeff_lpc as j
    from pyproj import Transformer

    info = read(W / "metadata")
    assert info["url"] == v["url"] and "+vunits=us-ft" in info["srs"]
    p = a.transform(
        Transformer.from_crs(4326, 3338, always_xy=True).transform,
        sh.geometry.shape(v["geometry"]).intersection(sh.box(*v["bounds"])),
    )
    x, y, X, Y = p.bounds
    pts = (
        np.mgrid[np.floor(x / 3) : np.ceil(X / 3), np.floor(y / 3) : np.ceil(Y / 3)]
        .reshape(2, -1)
        .T
        * 3
        + 1.5
    )
    inside = pts[sh.contains_xy(p.buffer(-12), *pts.T)]
    assert len(inside) >= 14
    centers = inside[np.linspace(0, len(inside) - 1, 14, dtype=int)]
    target = W / "ground.csv"
    pipeline = [
        str(W / "tile.laz"),
        dict(type="filters.expression", expression="Classification == 2"),
        dict(type="filters.reprojection", out_srs="EPSG:3338"),
        dict(
            type="filters.crop",
            bounds=[f"([{x-11},{x+11}],[{y-11},{y+11}])" for x, y in centers],
        ),
        dict(
            type="writers.text",
            filename=str(target),
            order="X,Y,Z,Classification",
            keep_unspecified=False,
            precision=6,
        ),
    ]
    guard()
    subprocess.run(
        [j.PDAL, "pipeline", "--stdin"], input=json.dumps(pipeline).encode(), check=True
    )
    points = np.unique(
        np.loadtxt(target, delimiter=",", skiprows=1).reshape(-1, 4), axis=0
    )
    assert np.all(points[:, 3] == 2)
    points[:, 2] *= 1200 / 3937
    offsets = np.mgrid[-10:11, -10:11].reshape(2, -1).T
    heights, counts = j.idw(points, (centers[:, None, :] + offsets).reshape(-1, 2))
    supported = np.isfinite(heights.reshape(14, 441))
    c = counts.reshape(14, 441)[:, 220]
    assert v["native_products"] == 0
    result = j.gate(c, [])
    assert not result
    v.update(
        tile=info,
        classification=2,
        unique_ground=len(points),
        centers_3338=centers.tolist(),
        support=c.tolist(),
        supported=int((c > 0).sum()),
        valid=int(supported.sum()),
        sampled=int(supported.size),
        native_comparisons=0,
        aligned_comparisons=0,
        max_error_m=None,
        gate=result,
        status="unresolved",
        reason="No independent 1 m controls"
        + (" and incomplete ground support" if min(c) == 0 else ""),
        solver_run=False,
    )
    print(info["url"], len(points), c, v["valid"], flush=True)


def pilot():
    rows = read(D / "kenai.json")
    if not (W / "controls").exists():
        control_inventory()
    assert read(W / "controls") == []
    for k, v in rows.items():
        g = sh.geometry.shape(v["geometry"])
        products = read(W / (k + "LPC"))

        def bounds(t):
            b = t["boundingBox"]
            return [b["minX"], b["minY"], b["maxX"], b["maxY"]]

        t = max(products, key=lambda x: g.intersection(sh.box(*bounds(x))).area)
        v.update(
            url=t["downloadURL"],
            bounds=bounds(t),
            lpc_products=len(products),
            native_products=0,
        )
    save(D / "kenai.json", rows)
    process_tiles()


def process_tiles():
    rows = read(D / "kenai.json")
    for k, v in rows.items():
        if v.get("deleted"):
            continue
        try:
            download(v["url"])
            analyze(v)
            v["processed"] = True
        except OSError as e:
            if str(e) != "HTTP 429":
                raise
            v.update(
                gate=False,
                status="unresolved",
                reason="HTTP 429, no independent controls",
                processed=False,
                solver_run=False,
                supported=None,
            )
        finally:
            stage("tile " + k)
        v["deleted"] = not (W / "tile.laz").exists()
        save(D / "kenai.json", rows)


def render():
    from snowrecon_dossiers import install, location_for
    import hashlib
    from html import escape

    directory = US / "pilot120"
    directory.mkdir(exist_ok=True)
    geometry = read(D / "outlines.json")
    points, archive, cards, summaries = {}, [], [], {}
    rows = [
        ("prior" if "native_roles" in v else "benchmark", None, v)
        for v in read(D / "finds.json").values()
    ]
    rows.extend(("rank", k, v) for k, v in read(D / "ranks.json").items())
    rows.extend(("pilot", k, v) for k, v in read(D / "kenai.json").items())
    extensions = read(old.D / "extensions.json")
    population = read(old.D / "population.json")
    extended = read(old.D / "extended.json")
    for state, num, v in rows:
        lots = v["lots"]
        k = "+".join(lots)
        label = " + ".join(lots)
        f = v["fit"]
        point = points[k] = dict(lots=lots, fit=f)
        if state == "pilot":
            point["outline"] = v["geometry"]
        elif all(i in geometry for i in lots):
            point["outlines"] = {i: geometry[i] for i in lots}
        uid = hashlib.sha256(("+map:" + k).encode()).hexdigest()[:16]
        archive.append(
            dict(id=uid, label=label, geometry=location_for("pilot120", point, None))
        )
        floor = "unresolved" if f["floor_m"] is None else f"{f['floor_m']:.3f} m"
        stats = f"{f['n']} stations · r² {f['r2']:.5f} · floor {floor}"
        if state in ["prior", "benchmark"]:
            z = v["measurement"]
            if state == "prior":
                title = "Floor-sensitive · no route floor"
                root = v["original"]
                info = extensions[root]["extensions"][k]
                stats = old.sensitivity_text(extended[k], population[root], info)
                road = v["sensitivity"]["stops"]["best"]["road_m"]
                detail = f"{z['return_m']:.3f} m return · {road:.3f} m to road. {z['pct_35p']:.3f}% over 35°, longest stretch {z['steep_max_run_m']:.2f} m. Cat route and descent clear. Overhead exposure {v['exposure']['area_m2']:,} m². Ranch entity. No mapped PAD-US easement, building or high-value flag. Deed, exchange, winter access and sale unknown. "
            else:
                title = "Sweet Grass · archived"
                detail = f"{z['return_m']:.3f} m return · {z['vertical_m']:.3f} m vertical · {z['road_m']:.3f} m to road · {z['days']:.3f} days. {z['pct_35p']:.3f}% over 35°, longest stretch {z['steep_max_run_m']:.2f} m. "
            detail += "Resort or club affiliation unresolved."
        elif state == "rank":
            title = "Montana · rank " + num
            detail = f"{len(v['urls'])} catalog products · {v['valid']:,} valid cells. "
            if v["valid"]:
                z = v["stops"]["longest"]
                detail += f"Longest return {z['drop_m']:.3f} m against 150 m required. Start relative to floor {z['floor_margin_m']:+.3f} m. Road {z['road_m']:.3f} m. No qualifying stop."
            else:
                detail += "No usable product. Five-station near miss."
        else:
            title = (
                "Kenai · control failed"
                if v["processed"]
                else "Kenai · download blocked"
            )
            detail = f"10 m proxy relief {v['proxy']['relief_m']:.3f} m. "
            if "tile" in v:
                detail += f"{v['supported']}/14 centers supported, {v['valid']:,}/{v['sampled']:,} grid samples. "
            detail += v["reason"] + ". Unresolved. No terrain decision."
        summaries[uid] = title + " · " + detail + " " + stats
        km = v["travel"]
        cards.append(
            f"""<article data-layout="{k}" data-state="{state}">
<small>{'AK' if state=='pilot' else 'MT'} · {len(lots)} lot(s)</small><h2>{title}</h2><div>{label}</div>
<p>{stats}</p><p>{escape(detail)}</p>
<details><summary>Getting there · straight-line km</summary>Airstrip {km['strip']} · public {km['public']} · airline {km['airline']} · major {km['major']}<br>Town {km['town']} · city 50k {km['city50k']} · city 100k {km['city100k']}</details><nav></nav></article>"""
        )
    save(D / "map.json", points)
    save(US.parent / "dossiers/us-pilot120.json", archive)
    save(directory / "cards.json", summaries)
    page = directory / "index.html"
    page.write_text(
        Path("scripts/pilot120.html.in")
        .read_text()
        .replace("<!--cards-->", "\n".join(cards))
    )
    install(page)


if __name__ == "__main__":
    render()
