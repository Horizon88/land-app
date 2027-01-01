"""King assessor fallback and southwest Idaho S4-first traversal."""

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from datetime import date
from unittest.mock import patch

import requests
import snowrecon_eor100 as e
import snowrecon_id98 as last
from snowrecon_id98 import (
    W,
    blocks,
    g,
    m,
    previous,
    r,
    read,
    save,
    scan,
    sh,
    transform,
    u,
)

D = last.D.parent / "king101"
GROUPS = {"Owyhee": ["Owyhee"], "Front": ["Ada", "Boise", "Gem", "Valley"]}
REC = "https://recordsearch.kingcounty.gov/LandmarkWeb/"
ASS = "https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr="


def setup():
    if W != e.W or not W.is_absolute():
        raise ValueError(
            "Set SNOW_NEIGHBOUR_WORK to a dedicated absolute scratch directory"
        )
    D.mkdir(exist_ok=True)
    W.mkdir(exist_ok=True)
    u.GROUPS = scan.GROUPS = blocks.GROUPS = previous.GROUPS = GROUPS
    blocks.D = scan.D = previous.D = D


def fetch(url, log):
    e.guard()
    with requests.get(url, timeout=35, allow_redirects=False) as res:
        p = W / "bytes"
        n = (int(p.read_text()) if p.exists() else 0) + len(res.content)
        p.write_text(str(n))
        assert n < 2**30
        log.append([res.status_code, len(res.content)])
        return res.text if res.status_code == 200 else ""


def classify(keys, contacts):
    return "contact_only" if all(contacts[k] for k in keys) else "not_checked"


def king():
    log = []
    terms = fetch(REC, log)
    assert "not to use high-volume, automated" in terms and "Parcel Id Search" in terms
    pending = read(e.D / "closure.json")["king"]
    contacts = {}
    for key in sorted(set("+".join(pending).split("+"))):
        try:
            page = fetch(ASS + key, log)
            data = page.partition("PARCEL DATA")[2].partition("LAND DATA")[0]
            cells = [
                re.sub("<[^>]*>", "", x).strip()
                for x in re.findall("<td[^>]*>(.*?)</td>", data, re.DOTALL)
            ]
            contacts[key] = (
                len(cells) >= 4
                and cells[1].replace("-", "") == key
                and cells[2] == "Name"
                and cells[3] not in ("", "&nbsp;")
            )
        except requests.RequestException:
            log.append(["unavailable", 0])
            contacts[key] = False
    rows = {
        k: {"status": classify(k.split("+"), contacts), "travel": v["travel"]}
        for k, v in pending.items()
    }
    save(
        D / "king.json",
        {
            "date": date.today().isoformat(),
            "recorder": REC,
            "reason": "Public parcel index prohibits bulk automated queries. No index queries.",
            "assessor": ASS,
            "network": log,
            "assessor_signal": contacts,
            "rows": rows,
            "Lewis": "pending_lidar_final",
            "Pierce": "pending_lidar_final",
        },
    )
    print(Counter(contacts.values()), flush=True)


def triage():
    for c, (_, p) in u.counties().items():
        if c == "Valley":
            p = p.intersection(sh.box(-118, 42, -114, 44.5))
        a, b, x, y = [int(q * 10 // 1) for q in p.bounds]
        rows = {}
        for i in range(a, x + 1):
            for j in range(b, y + 1):
                key = f"{i}_{j}"
                if p.intersects(last.box(key)):
                    rows[key] = r.f.fit(last.box(key))
        save(D / (c + ".json"), rows)
        print(c, len(rows), Counter(v["n"] for v in rows.values()), flush=True)


def eligible(c):
    return {k for k, v in read(D / (c + ".json")).items() if v["n"] >= 5}


def get_shapes(name, url, where, area, field):
    folder = W / name
    folder.mkdir(exist_ok=True)
    if not (folder / "ids").exists():
        d = e.get(
            url + "/query",
            where=where,
            geometry=",".join(map(str, area.bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            returnIdsOnly="true",
        )
        save(folder / "ids", sorted(d["objectIds"] or []))
    ids = read(folder / "ids")
    print(name, len(ids), flush=True)
    if (folder / "done").exists():
        return

    def part(i):
        path = folder / str(i)
        if path.exists():
            return
        batch = ids[i : i + 150]
        d = e.get(
            url + "/query",
            objectIds=",".join(map(str, batch)),
            outFields=field,
            outSR=4326,
            geometryPrecision=8,
            f="geojson",
        )
        assert len(d["features"]) == len(batch)
        path.write_bytes(
            sh.GeometryCollection(
                [
                    sh.geometry.shape(x["geometry"])
                    for x in d["features"]
                    if x["geometry"]
                ]
            ).wkb
        )

    with e.ThreadPoolExecutor(5) as pool:
        list(pool.map(part, range(0, len(ids), 150)))
    (folder / "done").touch()


def masks(region):
    counties = u.counties()
    active = [c for c in GROUPS[region] if eligible(c)]
    area = sh.union_all([last.box(k) for c in active for k in eligible(c)]).buffer(0.1)
    for prefix, url, sql in [
        ("idl", m.u.IDL, "MGMT_AGNCY='PRIVATE'"),
        ("sma", u.c.park.SMA, "ADMIN_AGENCY_CODE NOT IN ('PVT','UND','UNK')"),
    ]:
        get_shapes(prefix + "-" + region, url, sql, area, "OBJECTID")
    sma, idl = [
        sh.STRtree(u.valid(u.source(W / (p + "-" + region)))) for p in ("sma", "idl")
    ]
    for c in active:
        clip = counties[c][1].intersection(area)
        url = m.source(c)[0]
        get_shapes(
            "lots-" + c,
            url,
            "1=1" if c == "Owyhee" else f"County='{c}'",
            clip,
            "FID" if c == "Owyhee" else "OBJECTID",
        )
        trees = blocks.base(False)
        u.tiles(region, c, clip, trees["pad"], trees["tribal"], sma, idl)


def windows(region):
    return {
        p.name
        for c in GROUPS[region]
        for p in (W / ("union-" + c)).glob("*_*")
        if p.name in eligible(c)
    }


def ranges(region, boxes):
    todo = defaultdict(list)
    for x, y, X, Y in boxes:
        for lon in range(math.floor(x), math.ceil(X)):
            for lat in range(math.floor(y), math.ceil(Y)):
                k = f"n{lat + 1}w{-lon}"
                if region == "Oregon" and any(
                    k in path.name for path in e.mosaics()[0]
                ):
                    continue
                if not scan.dem(k) or scan.dem(k).parent == W:
                    todo[k].append((x, y, X, Y))
    log = W / (region + ".log")
    done = (
        {tuple(json.loads(l)[:3]) for l in log.read_text().splitlines()}
        if log.exists()
        else set()
    )

    def chunk(job):
        tile, a, b = job
        e.guard()
        url = scan.edge.mt.AWS + tile + "/USGS_13_" + tile + ".tif"
        with requests.get(
            url, headers={"Range": f"bytes={a}-{b}"}, stream=True, timeout=75
        ) as res:
            assert res.status_code == 206 and res.headers["Content-Range"].startswith(
                f"bytes {a}-{b}/"
            )
            buf = res.content
            assert len(buf) == b - a + 1
            with (W / (tile + ".tif")).open("r+b") as f:
                f.seek(a)
                f.write(buf)
                if not a:
                    f.truncate(int(res.headers["Content-Range"].split("/")[-1]))
            with e.lock, log.open("a") as out:
                print(
                    json.dumps([tile, a, b, hashlib.sha256(buf).hexdigest()]), file=out
                )

    jobs = []
    for tile, bs in sorted(todo.items()):
        path = W / (tile + ".tif")
        if not path.exists() or not path.stat().st_size:
            path.touch()
            chunk((tile, 0, 262143))
        with scan.rio.open(path) as src:
            assert src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG"
            h, w = src.block_shapes[0]
            parts = set()
            for box in bs:
                win = src.window(*box)
                for i in range(
                    max(0, math.floor(win.row_off / h)),
                    min(
                        math.ceil(src.height / h),
                        math.ceil((win.row_off + win.height) / h),
                    ),
                ):
                    for j in range(
                        max(0, math.floor(win.col_off / w)),
                        min(
                            math.ceil(src.width / w),
                            math.ceil((win.col_off + win.width) / w),
                        ),
                    ):
                        start = int(
                            src.get_tag_item(f"BLOCK_OFFSET_{j}_{i}", "TIFF", 1)
                        )
                        size = int(src.get_tag_item(f"BLOCK_SIZE_{j}_{i}", "TIFF", 1))
                        parts.add((start, start + size - 1))
            spans = []
            for a, b in sorted(parts):
                if spans and a - spans[-1][1] < 32768 and b - spans[-1][0] < 8000000:
                    spans[-1][1] = b
                else:
                    spans.append([a, b])
            jobs.extend((tile, a, b) for a, b in spans)
    total = sum(b - a + 1 for _, a, b in jobs) + 262144 * len(todo)
    print(region, len(jobs), total, flush=True)
    earlier = sum(
        sum(b - a + 1 for _, a, b, _ in read(p))
        for p in D.glob("*-ranges.json")
        if p.stem.split("-")[0] != region
        and (W / (p.stem.split("-")[0] + ".log")).exists()
    )
    assert total + earlier + int((W / "bytes").read_text()) < 2**30
    with e.ThreadPoolExecutor(6) as pool:
        list(pool.map(chunk, [j for j in jobs if j not in done]))
    save(
        D / (region + "-ranges.json"),
        sorted(json.loads(l) for l in log.read_text().splitlines()),
    )


def materialize(tile):
    src = W / (tile + ".tif")
    tmp = src.with_suffix(".new")
    intervals = [(i, j) for k, i, j, _ in read(D / "Front-ranges.json") if k == tile]
    with (
        scan.rio.open(src) as ds,
        scan.rio.open(
            tmp,
            "w",
            driver="GTiff",
            width=ds.width,
            height=ds.height,
            count=1,
            dtype=ds.dtypes[0],
            nodata=ds.nodata,
            transform=ds.transform,
            crs=ds.crs,
            tiled=True,
            compress="deflate",
            sparse_ok=True,
        ) as out,
    ):
        for (i, j), w in ds.block_windows(1):
            x = int(ds.get_tag_item(f"BLOCK_OFFSET_{j}_{i}", "TIFF", 1))
            if any(u <= x <= v for u, v in intervals):
                out.write(ds.read(1, window=w), 1, window=w)
    tmp.replace(src)


def terrain(region):
    keys = windows(region)
    ranges(region, [last.box(k).buffer(0.065).bounds for k in sorted(keys)])
    # GDAL can read past sparse blocks during a warp. Repack the two
    # partial source grids with explicit nodata before reprojecting.
    if region == "Front":
        for tile in ("n44w116", "n45w116"):
            if (W / (tile + ".tif")).exists():
                materialize(tile)

    class Windows(dict):
        def __iter__(self):
            return iter(sorted(tuple(map(int, k.split("_"))) for k in keys))

    original = scan.files
    with (
        patch.object(scan, "files", lambda label: Windows(original(label))),
        patch.object(scan, "polygon", previous.limited),
    ):
        previous.triage(region)


RESORTS = ("Bogus Basin", "Tamarack", "Brundage")


def operating():
    m.W = W
    if not (W / "shapes").exists():
        m.footprints()
    previous.TARGETS = RESORTS
    return previous.resorts()


def oregon_geometry():
    out = []
    for code in ["41023", "41059"]:
        source = e.read(e.D / "other.json")[code]
        missing = [x for x in source if x["status"] == "no_10m_window"]
        keys = sorted({x["lot"] for x in missing})
        url, oid, field = e.SRC[e.COUNTIES[code]["county"]]
        land = e.union(code)
        sh.prepare(land)
        for n in range(0, len(keys), 45):
            file = W / f"fill-{code}-{n}"
            if not file.exists():
                data = e.get(
                    url + "/query",
                    where=field + " IN (" + ",".join(map(repr, keys[n : n + 45])) + ")",
                    outFields=oid + "," + field,
                    outSR=5070,
                    geometryPrecision=2,
                    returnZ="false",
                    returnM="false",
                    f="geojson",
                )
                save(file, data["features"])
            for x in read(file):
                lot = x["properties"][field]
                hits = [v for v in missing if v["lot"] == lot]
                if not hits:
                    continue
                a = e.fs.polygon(sh.make_valid(sh.geometry.shape(x["geometry"])))
                clip = e.fs.polygon(sh.clip_by_rect(land, *a.buffer(1).bounds))
                p = e.fs.polygon(clip.intersection(a))
                if not p.area:
                    continue
                best = min(hits, key=lambda v: abs(v["area_m2"] - p.area))
                if abs(best["area_m2"] - p.area) > 0.01:
                    continue
                missing.remove(best)
                out.append(
                    {
                        "code": code,
                        "lot": lot,
                        "oid": x["properties"][oid],
                        "shape": p.wkb_hex,
                        "area_m2": p.area,
                    }
                )
        print(code, len(out), len(missing), flush=True)
        save(W / (code + "-left"), missing)
    assert len(out) == 558 and len({(x["code"], x["oid"]) for x in out}) == 558
    save(W / "fill", out)


def fill():
    from shapely.ops import transform

    old, _tree = e.mosaics()
    rows = read(W / "fill")
    boxes = [
        transform(e.fs.ll, sh.from_wkb(x["shape"]).envelope.buffer(1100)).bounds
        for x in rows
    ]
    ranges("Oregon", boxes)
    keys = sorted({x[0] for x in read(D / "Oregon-ranges.json")})
    paths = old + [W / (k + ".tif") for k in keys]
    polys = []
    for path in paths:
        with scan.rio.open(path) as src:
            polys.append(sh.box(*src.bounds))
    mosaic = (paths, sh.STRtree(polys))
    shapes = {}
    idx = e.operating_index()
    with (
        patch.object(e.fs, "mosaics", lambda: mosaic),
        patch.object(e, "mosaics", lambda: mosaic),
    ):
        for x in rows:
            p = sh.from_wkb(x.pop("shape"))
            x.update(e.summit(p))
            if "corner" in x:
                shapes[str(x["oid"]) + x["code"]] = transform(e.fs.ll, p)
                x.update(e.screen(p, idx))
                if x["fit"]["n"] >= 5:
                    f = r.f.fit(transform(e.fs.ll, p))
                    x["footprint"] = f
                    if f["floor_m"] is not None:
                        x["terrain"] = e.traversal(p, f)
    travel = r.g.prev.travel(shapes)
    for x in rows:
        if "corner" in x:
            x["travel"] = travel[str(x["oid"]) + x["code"]]
    save(D / "fill.json", rows)
    print(Counter(x["status"] for x in rows), flush=True)


def contacts(region, c):
    file = W / (c + ".evidence")
    if file.exists():
        return read(file)
    folder = W / ("lots-" + c)
    url = m.source(c)[0]
    checks = {}
    clubs = g.exempt("id")
    traces = {}
    geom = u.source(folder)
    ordered = read(folder / "ids")
    ids = [
        i
        for path in sorted(folder.glob("[0-9]*"))
        for i in ordered[int(path.name) : int(path.name) + 150]
    ]
    assert len(geom) == len(ids)
    tree = sh.STRtree(geom)
    anchors = set()
    for x in previous.corridor_rows(region):
        line = transform(scan.edge.ll, sh.LineString(x["line"]))
        share = {}
        for idx in tree.query(line):
            part = sh.make_valid(geom[idx]).intersection(line)
            if part.length > 0:
                share[int(idx)] = part.length / line.length
                anchors.add(int(idx))
        if share:
            traces[x["rank"]] = share
    print(c, "roots", len(anchors), flush=True)
    if not anchors:
        return {}
    records = {}

    def fetch(indices):
        pending = sorted(set(indices) - records.keys())
        for batch in r.c.a.chunks(pending, 100):
            data = e.get(
                url + "/query",
                objectIds=",".join(str(ids[i]) for i in batch),
                outFields="OBJECTID,PARCEL_ID,OWNER1,OWNER2,VAL_TOTAL,VAL_IMPVTS",
                outSR=4326,
                geometryPrecision=8,
                f="geojson",
            )
            lookup = {x["properties"]["OBJECTID"]: x for x in data["features"]}
            for j in batch:
                f = lookup[ids[j]]
                assert sh.geometry.shape(f["geometry"]).equals_exact(geom[j], 0)
                v = f["properties"]
                k = str(v["PARCEL_ID"] or "").strip()
                if not re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9. -]{3,45}", k):
                    k = None
                names = tuple(
                    scan.edge.ob.normalize(v.get(f) or "") or ""
                    for f in ("OWNER1", "OWNER2")
                )
                token = (
                    names
                    if names[0]
                    and names[0] not in {"UNKNOWN", "REDACTED", "PRIVATE", "WITHHELD"}
                    else None
                )
                pub = bool(token and m.adapter.PUBLIC.search(" ".join(token)))
                flags = {
                    "public": pub if token else None,
                    "recorded_class": g.classify(" ".join(token))
                    if token
                    else "unknown",
                    "improved": g.improved(v["VAL_IMPVTS"]),
                    "high_value": v["VAL_TOTAL"] >= 1e6
                    if v["VAL_TOTAL"] is not None
                    else None,
                }
                if i_check := token:
                    operator = any(n and n in g.operating() for n in i_check)
                    club = any(n and n in clubs for n in i_check)
                    checks[j] = (operator, club)
                records[j] = (k, token if not pub and k else None, flags)

    fetch(anchors)
    projected = {}

    def shape(j):
        if j not in projected:
            projected[j] = transform(scan.edge.xy, sh.make_valid(geom[j]))
        return projected[j]

    ledger = {}
    active = set(anchors)
    for depth in range(5):
        nearby = {}
        for i in sorted(active - ledger.keys()):
            a = shape(i)
            nearby[i] = [
                int(j)
                for j in tree.query(geom[i].envelope.buffer(0.00012))
                if i != j and a.distance(shape(int(j))) <= 5
            ]
        fetch({j for v in nearby.values() for j in v})
        for i, others in nearby.items():
            links = ledger[i] = []
            a = shape(i)
            for j in others:
                b = shape(j)
                k, t, flags = records[j]
                same = g.same(t, records[i][1]) if t and records[i][1] else None
                length = a.boundary.intersection(b.boundary).length
                links.append(
                    dict(
                        lot=k,
                        shared_m=length,
                        gap_m=a.distance(b),
                        overlap_m2=a.intersection(b).area,
                        same_record=same,
                        **flags,
                    )
                )
                if depth < 4 and same and length:
                    active.add(j)

    counts = Counter(v[0] for v in records.values())
    usable = {
        i: records[i][0] for i in active if records[i][0] and counts[records[i][0]] == 1
    }
    result = {
        "traces": {
            rank: {
                "share": {usable[i]: v for i, v in shares.items() if i in usable},
                "unkeyed": [v for i, v in shares.items() if i not in usable],
            }
            for rank, shares in traces.items()
        },
        "unkeyed_contacts": [ledger[i] for i in sorted(anchors) if i not in usable],
        "contacts": {k: ledger[i] for i, k in usable.items()},
        "flags": {k: records[i][2] for i, k in usable.items()},
        "groups": {
            k: sorted(
                l for j, l in usable.items() if g.same(records[i][1], records[j][1])
            )
            for i, k in usable.items()
        },
    }
    save(
        W / (c + ".geo91"),
        {k: sh.geometry.mapping(sh.make_valid(geom[i])) for i, k in usable.items()},
    )
    result["screen"] = {}
    for i, k in usable.items():
        z = previous.check(sh.make_valid(geom[i]), None, set())
        operator, club = checks.get(i, (None, None))
        z.update(
            operating_name=operator,
            irs_club=club,
            land=g.gate.land_status(
                inside=z["inside_or_5m"],
                affiliated=operator,
                near=z["run_or_lift_within_30m"],
                irs_category="ski_or_club" if club else None,
            ),
        )
        result["screen"][k] = z
    save(file, result)
    print(c, len(usable), sum(bool(v) for v in result["groups"].values()), flush=True)
    return result


def layout():
    r.setup()
    setup()
    g.D = D
    r.b.n.LIMIT = 2**30
    operating()
    region = "Front"
    data = {}
    for c in ["Boise", "Valley"]:
        d = contacts(region, c)
        if d:
            data[c] = d
    for label in GROUPS:
        root = blocks.where(label)
        save(root / "contacts.json", data if label == region else {})
        blocks.layers(label)
        blocks.layouts(label)
    for c, d in data.items():
        for key, v in read(W / (c + ".cuts")).items():
            d["flags"][key]["layers"] = v["layers"]
    save(D / "Front/contacts.json", data)
    previous.plan()
    print(Counter(v["status"] for v in read(W / "plans").values()), flush=True)


def native():
    r.setup()
    setup()
    g.D = D
    r.b.n.LIMIT = 2**30 - sum(
        sum(b - a + 1 for _, a, b, _ in read(p)) for p in D.glob("*-ranges.json")
    )
    rows = read(W / "plans")
    shapes = read(W / "footprints")
    chosen = list(shapes)[:10]
    jobs = defaultdict(list)
    for key in shapes:
        x = rows[key]
        if key not in chosen:
            x.pop("grid")
            x["status"] = "deferred"
            continue
        x["grid"] = x["grid"].replace("id95", "id101")
        jobs[x["grid"]].append(sh.geometry.shape(shapes[key]))
    save(W / "plans", rows)
    save(W / "footprints", {k: shapes[k] for k in chosen})
    save(W / "jobs", {j: r.b.n.row(j, sh.union_all(v)) for j, v in jobs.items()})
    previous.native()


def edges():
    """Measure the mapped public edge at corridor starts and on adjoining lots."""
    file = scan.edge.mt.CACHE / "payette/PADUS4_0_State_ID_GDB.zip"
    meta, _, geom, fields = scan.edge.pyogrio.raw.read(
        f"/vsizip/{file}/PADUS4_0_StateID.gdb",
        layer="PADUS4_0Fee_State_ID",
        columns=["Mang_Name"],
    )
    assert scan.pyproj.CRS(meta["crs"]).to_epsg() == 5070
    indexes = {
        name: sh.STRtree(sh.get_parts(sh.from_wkb(geom[fields[0] == name])))
        for name in ["USFS", "BLM"]
    }

    def gaps(p):
        return {
            name: float(p.distance(tree.geometries[tree.nearest(p)]))
            for name, tree in indexes.items()
        }

    parcels = {
        p.stem: {
            k: gaps(transform(scan.edge.xy, sh.geometry.shape(v)))
            for k, v in read(p).items()
        }
        for p in W.glob("*.geo91")
    }
    starts = {
        str(x["rank"]): gaps(sh.Point(x["top"]))
        for x in read(D / "Front/corridors.json")
    }
    save(D / "edges.json", {"starts": starts, "lots": parcels})


def citations():
    edges()
    geo = {k for p in W.glob("*.geo91") for k in read(p)}
    pattern = re.compile(
        rb"(?<![A-Z0-9])(?:"
        + b"|".join(re.escape(k.encode()) for k in sorted(geo))
        + rb")(?![A-Z0-9])"
    )
    refs = defaultdict(list)
    files = [
        *D.parent.rglob("*.json"),
        *(g.ROOT / "data").glob("snowrecon_us*.json"),
        *(g.ROOT / "data").glob("snowrecon_us*/*.json"),
    ]
    for path in sorted(files):
        if D in path.parents:
            continue
        for k in set(pattern.findall(path.read_bytes())):
            refs[k.decode()].append(str(path.relative_to(g.ROOT)))
    save(D / "prior.json", refs)


def cleanup():
    import shutil

    assert (W / "fill").is_file() and (W / "cal.log").exists()
    removed = {}
    for group, patterns in {
        "terrain": ["n4?w1??.tif", "Front", "Owyhee"],
        "calibration": ["cal"],
        "sources": [
            "fill-*",
            "lots-*",
            "union-*",
            "sma-*",
            "idl-*",
            "shapes",
            "fill",
            "k",
        ],
    }.items():
        size = 0
        for pattern in patterns:
            for path in W.glob(pattern):
                if path.is_dir():
                    size += sum(
                        v.stat().st_blocks * 512 for v in path.rglob("*") if v.is_file()
                    )
                    shutil.rmtree(path)
                else:
                    size += path.stat().st_blocks * 512
                    path.unlink()
        removed[group] = size
    save(W / "cleanup", {"removed_bytes": removed, "free": e.guard()})


def label_pending(rows, corridors):
    for row in rows.values():
        if row["status"] != "deferred":
            continue
        rank = row["complete_rank"]
        assert row["outside_m"][str(rank)] == 0
        row.update(
            status="pending_lidar",
            reason="Ten-layout native sample limit reached",
            coarse_return_m=corridors[rank - 1]["drop_m"],
        )


def report():
    rows = read(W / "plans")
    refs = read(D / "prior.json")
    for row in rows.values():
        row["previous"] = [i for i in row["ids"] if i in refs]
        row.pop("lot_checks")
    summary = {
        "cleanup": read(W / "cleanup"),
        "groups": {},
        "module": scan.PIN,
        "gate_sha256": r.c.SHA,
        "calibration": json.loads((W / "cal.log").read_text().splitlines()[-1]),
        "pins": read(W / "pins"),
    }
    assert summary["calibration"] == read(g.ROOT / "data/s2p90/control.json")
    polygons = {p.stem: read(p) for p in W.glob("*.geo91")}
    shapes = {
        k: sh.union_all([sh.geometry.shape(polygons[x["county"]][i]) for i in x["ids"]])
        for k, x in rows.items()
    }
    for region in GROUPS:
        for x in previous.corridor_rows(region):
            shapes[region + str(x["rank"])] = transform(
                scan.edge.ll, sh.LineString(x["line"])
            ).buffer(0.000001)
    travel = g.prev.travel(shapes)
    grids = {}
    sites = {}
    for region in GROUPS:
        root = blocks.where(region)
        records = read(root / "contacts.json")
        corr = previous.corridor_rows(region)
        layouts = {k: v for k, v in rows.items() if v["region"] == region}
        label_pending(layouts, corr)
        for k, x in layouts.items():
            x["travel"] = travel[k]
            if "grid" not in x:
                continue
            label = x["grid"]
            identity = W / (label + ".identity")
            checks = read(identity) if identity.exists() else []
            grids[label] = {"info": read(W / (label + ".info")), "identity": checks}
            t = x["terrain"] = read(W / (k + ".result"))
            if t["missing"]:
                x["status"] = "pending_lidar"
                continue
            assert checks and all(
                a["resolution_m"] == 1 and not a["different"] for a in checks
            )
            t.update(
                cat_clear=t["routes"]["cat"]["clear"],
                return_clear=t["routes"]["return"]["clear"],
                shortfall_m=150 - t["return_m"],
            )
            x["status"] = g.gate.decision(
                r.f.inputs(t),
                x["fit"],
                native_verified=True,
                lots=[records[x["county"]]["flags"][i]["layers"] for i in x["ids"]],
                cat_clear=t["cat_clear"],
                descent_clear=t["return_clear"],
                land=x["land"],
            )
            assert x["status"] != "pass"
        save(
            root / "layouts.json",
            dict(
                sorted(
                    layouts.items(), key=lambda item: item[1]["land"] == g.gate.EXCLUDED
                )
            ),
        )

        for row in corr:
            rank = row["rank"]
            key = region + str(rank)
            sites[key] = {
                "travel": travel[key],
                "status": previous.outcome(row, records),
                "rank": rank,
                "drop_m": row["drop_m"],
                "upper_m": row["upper"]["upper_m"],
                "outcomes": Counter(
                    x["status"] for x in layouts.values() if rank in x["ranks"]
                ),
            }
        summary["groups"][region] = Counter(x["status"] for x in layouts.values())
    for k, v in grids.items():
        v["products"] = read(W / (k + ".json"))
    save(D / "grids.json", grids)
    save(D / "sites.json", sites)
    save(D / "native.json", {k: x for k, x in rows.items() if "grid" in x})
    summary["transfers"] = {
        label: sum(j - i + 1 for _, i, j, _ in read(D / (label + "-ranges.json")))
        for label in ["Front", "Owyhee", "Oregon"]
    }
    summary["transfers"]["other"] = int((W / "bytes").read_text())
    summary["free_bytes"] = [int(x) for x in (W / "disk").read_text().splitlines()]
    assert (
        min(summary["free_bytes"]) >= 6 * 2**30
        and sum(summary["transfers"].values()) < 2**30
    )
    save(D / "summary.json", summary)


if __name__ == "__mp_main__":
    r.c.a.e.guard = r.guard
    r.c.a.e.WORK = W
if __name__ == "__main__":
    import sys

    setup()
    for step in sys.argv[1:]:
        if step in GROUPS:
            masks(step)
            terrain(step)
        else:
            {
                "king": king,
                "triage": triage,
                "operating": operating,
                "oregon_geometry": oregon_geometry,
                "fill": fill,
                "layout": layout,
                "native": native,
                "citations": citations,
                "cleanup": cleanup,
                "report": report,
            }[step]()
