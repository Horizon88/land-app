"""Idaho exact-lot M1 review. This module writes no claims or scores."""

import sys, json, gzip, subprocess, hashlib
from collections import defaultdict, Counter
from unittest.mock import patch
import snowrecon_id74 as a
from snowrecon_id74 import m, n, read, save, sh, transform, gate
from snowrecon_park77 import SMA

ROOT = n.ROOT
W = ROOT / ".west/id79"
DOC = ROOT / "docs/snowrecon_us/id79"
OUT = ROOT / "data/snowrecon_us_id79"
PIN = "3cdcbe4c0be0d69262c3729205bf7e9c6dbbbd24"
M1 = "discretion_with_steep_review"


def disk():
    value = (
        int(subprocess.check_output(["df", "-k", str(W)]).splitlines()[-1].split()[3])
        * 1024
    )
    if value < 5 * 2**30:
        raise RuntimeError("disk guard")
    with (W / "free").open("a") as f:
        print(value, file=f)


def init():
    for d in (W, DOC, OUT):
        d.mkdir(parents=True, exist_ok=True)
    disk()
    if not (W / "bytes").exists():
        (W / "bytes").write_text("0")
    a.W = m.W = m.u.W = n.WORK = W
    n.LIMIT = 2**31
    m.u.disk_sample = disk


def key(lots):
    return "+".join(sorted(i.split(":")[-1] for i in lots))


def queue():
    rows = defaultdict(list)
    other = []
    files = {}
    for rec in read(ROOT / "data/gate76d/comparison.json")["records"]:
        s = rec["source"]
        if (
            rec["new"] != M1
            or "gate74d" in s
            or "/ut" in s
            or "_ut_" in s
            or "weber" in s
        ):
            continue
        if s not in files:
            files[s] = (
                json.load(gzip.open(ROOT / s)) if s.endswith(".gz") else read(ROOT / s)
            )
        v = files[s]
        path = rec["path"]
        for k in path[:-1]:
            v = v[int(k)] if isinstance(v, list) else v[k]
        if "owner-blocks/" in s or "owner_blocks" in s:
            other.append(
                dict(
                    rec,
                    lots=v.get("parcels") or v["parcel"].split(" + "),
                    state="MT",
                    reason="Montana row outside Idaho scope",
                    return_m=v["return_m"],
                )
            )
            continue
        if "exposure" in s:
            ids = path[3].split("+")
        elif "neighbour" in s:
            ids = path[0].split("+")
        elif "follow" in s:
            ids = files[s]["rechecks"][path[1]]["lots"]
        else:
            ids = v["lots"]
        assert 150 - v["return_m"] == rec["shortfall_m"]
        rows[key(ids)].append(
            dict(
                rec,
                **{
                    k: v[k]
                    for k in [
                        "return_m",
                        "vertical_m",
                        "steep_max_run_m",
                        "days",
                        "gates",
                        "road_m",
                        "floor_m",
                        "window",
                        "snowrecon_id",
                        "cat_hits",
                        "return_hits",
                        "cat_clear",
                        "return_clear",
                        "assessment",
                        "tier",
                        "steep_pct",
                        "exposure",
                    ]
                    if k in v
                },
            )
        )
    print(
        len(rows),
        sum(map(len, rows.values())),
        Counter(len(k.split("+")) for k in rows),
    )
    save(W / "records", rows)
    save(OUT / "outside.json", other)
    src = "docs/snowrecon_us/id76/sites.json"
    raw = (ROOT / src).read_bytes()
    assert (
        hashlib.sha256(raw).hexdigest()
        == "fd826ea078f21b15d1c5a353628b1b7d2d27ecd34163bbe77c10265639b693ab"
    )
    c = json.loads(raw)
    print("Overlap", set(rows) & set(c["measured"]))
    save(
        OUT / "usac.json",
        dict(
            commit=PIN,
            source=src,
            sha256=hashlib.sha256(raw).hexdigest(),
            rows={
                k: dict(
                    queued=k in c["queued"],
                    **{
                        i: v[i]
                        for i in (
                            "return_m",
                            "margin_m",
                            "fit",
                            "clear",
                            "decision",
                            "missing",
                            "native",
                            "travel",
                        )
                    },
                )
                for k, v in c["measured"].items()
            },
        ),
    )


def lots(c):
    return sorted(
        {
            i
            for k in read(W / "records")
            for i in k.split("+")
            if i.startswith("RP") == (c == "Benewah")
        }
    )


COUNTIES = ["Shoshone", "Benewah"]


def parcels():
    for c in COUNTIES:
        ids = lots(c)
        print(c, len(ids), flush=True)
        url, fields = m.source(c)
        field = fields.split(",")[0]
        where = field + " IN (" + ",".join(map(repr, ids)) + ")"
        features = m.post(
            url,
            where=where,
            f="geojson",
            outFields=field,
            outSR=4326,
            geometryPrecision=9,
        )["features"]
        q = sh.union_all(
            [sh.make_valid(sh.geometry.shape(f["geometry"])) for f in features]
        )
        assert {f["properties"][field] for f in features} == set(ids)
        obj = m.post(
            url,
            geometry=",".join(map(str, q.buffer(0.00025).bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            returnIdsOnly="true",
        )["objectIds"]
        print(c, len(obj), flush=True)
        pieces = defaultdict(list)
        for r, t in m.object_rows(c, sorted(obj)):
            if r["geometry"]:
                p = sh.make_valid(sh.geometry.shape(r["geometry"]))
                if p.intersects(q):
                    pieces[r["pid"]].append((p, t))
        blocks = {}
        table = {}
        geo = {}
        for i, parts in sorted(pieces.items()):
            names = {t for p, t in parts}
            token = next(iter(names)) if len(names) == 1 and i else None
            geo[i] = m.edge.polygon(
                transform(m.edge.xy, sh.union_all([p for p, t in parts]))
            )
            table[i] = dict(
                block=blocks.setdefault(token, len(blocks) + 1) if token else None,
                kind=m.u.dd.classify(" ".join(token)) if token else "unknown or public",
            )
        for i in ids:
            contacts = {}
            for j, p in geo.items():
                if i == j or not p.intersects(geo[i]):
                    continue
                z = m.prev.contact(geo[i], p)
                same = bool(
                    table[i]["block"] and table[i]["block"] == table[j]["block"]
                )
                contacts[j or "unkeyed"] = dict(
                    z,
                    same=same,
                    reason=(
                        "other or unverified block"
                        if not same
                        else "connected" if z["connected"] else "no shared edge"
                    ),
                )
            table[i]["neighbours"] = contacts
        save(W / (c + ".geo"), {i: p.wkb_hex for i, p in geo.items()})
        save(W / (c + ".blocks"), table)
        print(c, Counter(table[i]["block"] for i in ids), flush=True)


def layers():
    g, o, z = m.edge.pad("id")
    a.fee = sh.STRtree(sh.get_parts(g[o != "PVT"]))
    a.forest = sh.STRtree(sh.get_parts(g[m.np.isin(z, ["BLM", "USFS"])]))
    for c in COUNTIES:
        geo = read(W / (c + ".geo"))
        ledger = read(W / (c + ".blocks"))
        pieces = {
            i: sh.from_wkb(geo[i])
            for i in geo
            if ledger[i]["block"] in {ledger[k]["block"] for k in lots(c)}
        }
        area = sh.union_all(list(pieces.values()))
        print(c, len(pieces), area.bounds, flush=True)
        with patch.object(m.u.dd.top, "SMA", SMA):
            cuts, edges = a.layer(area)
        public = sh.union_all(list(cuts.values()))
        rows = {}
        for i, p in pieces.items():
            row = a.check_lot(p, cuts, edges)
            for k, bound in cuts.items():
                q = p.intersection(bound)
                row["cuts"][k]["width_m"] = a.cal.prev.m.width(q) if q.area else 0
            row["private"] = m.edge.polygon(p.difference(public)).wkb_hex
            rows[i] = row
        save(W / (c + ".cuts"), rows)
        print(c, len(rows), flush=True)


def footprint(group, geo):
    pieces = sorted(
        sh.get_parts(sh.union_all([geo[i] for i in group])), key=lambda p: -p.area
    )
    p = pieces[0]
    ok = all(p.intersection(geo[i]).area > 0 for i in group)
    return (
        transform(m.edge.ll, p if ok else sh.union_all(pieces)),
        ok,
        [dict(area_m2=q.area, gap_m=q.distance(p)) for q in pieces[1:]],
    )


def plans():
    records = read(W / "records")
    plans = {}
    shapes = {}
    jobs = {}
    for c in COUNTIES:
        cuts = read(W / (c + ".cuts"))
        geo = {i: sh.from_wkb(v["private"]) for i, v in cuts.items()}
        graph = {
            i: {
                j
                for j, p in geo.items()
                if j != i and m.prev.contact(p, q)["connected"]
            }
            for i, q in geo.items()
        }
        blocks = read(W / (c + ".blocks"))
        groups = {k for k in records if k.split("+")[0] in geo}
        extras = {
            key(set(k.split("+")) | {j})
            for k in groups
            if len(k.split("+")) < 5
            for i in k.split("+")
            for j in graph[i]
        } - groups
        for step in range(2):
            extras.update(
                {
                    key(set(k.split("+")) | {j})
                    for k in extras
                    if len(k.split("+")) < 5
                    for i in k.split("+")
                    for j in graph[i]
                }
                - groups
            )
        assert not (groups | extras) & set(read(OUT / "usac.json")["rows"])
        print(c, len(groups), len(extras), flush=True)
        for k in sorted(groups | extras):
            ids = k.split("+")
            p, ok, fragments = footprint(ids, geo)
            fit = gate.site_fit(p)
            bad = [i for i in ids if not a.cal.prev.m.permitted(cuts[i]["cuts"])]
            bset = {blocks[i]["block"] for i in ids}
            plans[k] = dict(
                county=c,
                fit=fit,
                same_owner=None if None in bset else len(bset) == 1,
                block=blocks[ids[0]]["block"] if len(bset) == 1 else None,
                connected=ok,
                fragments=fragments,
                boundary_holds=bad,
                extension=k in extras,
            )
            shapes[k] = sh.geometry.mapping(p)
        print(
            Counter(
                (
                    v["extension"],
                    v["connected"],
                    not v["boundary_holds"],
                    v["fit"]["floor_m"],
                )
                for v in plans.values()
                if v["county"] == c
            ),
            flush=True,
        )
        jobs[c] = n.row(
            c,
            transform(
                m.edge.ll,
                sh.union_all(
                    [
                        p
                        for i, p in geo.items()
                        if i in lots(c)
                        or any(j in lots(c) for j in blocks[i]["neighbours"])
                        or a.cal.prev.m.permitted(cuts[i]["cuts"])
                    ]
                ),
            ),
        )
    assert set(records) <= set(plans)
    for k, v in [("plans", plans), ("shapes79", shapes), ("jobs", jobs)]:
        save(W / k, v)


def grids():
    import snowrecon_ravalli75 as prev

    prev.W = W
    prev.rb.W = prev.a.e.WORK = W
    files = read(ROOT / "docs/snowrecon_us/fs-edge/id-counties/report.json")["sources"]
    save(
        W / "Benewah.json",
        sorted(
            {
                u
                for k, v in files.items()
                if k.startswith("FSE-291-")
                for u in v["products"]
            }
        ),
    )
    win = read(ROOT / "data/snowrecon_us_neighbour_evidence/windows.json")["windows"]
    save(
        W / "Shoshone.json",
        sorted(
            {
                u
                for i in ["43N07E010200", "43N07E090200", "44N07E250200"]
                for u in win[i]["products"]
            }
        ),
    )
    accelerated()
    prev.acquire()


def rules():
    import snowrecon_us72 as old
    import re

    if not (W / "shapes").exists():
        m.footprints()
    names = old.operating()
    records, stamp = old.extract("ID")
    lookup = old.exempt_index(records, names)
    result = {}
    for c in COUNTIES:
        geo = read(W / (c + ".geo"))
        ids = sorted(read(W / (c + ".cuts")))
        op = m.operating({i: transform(m.edge.ll, sh.from_wkb(geo[i])) for i in ids})

        def rows(url, field, fields):
            expr = " IN (" + ",".join(map(repr, ids)) + ")"
            return [
                x["attributes"]
                for x in m.post(
                    url,
                    where=field + expr,
                    outFields=field + "," + fields,
                    returnGeometry="false",
                )["features"]
            ]

        url, field = m.source(c)
        pid = field.split(",")[0]
        shoshone = c == "Shoshone"
        county = rows(
            url,
            pid,
            (
                "Owner_Full,Zoning,SUBDIV_NAM"
                if shoshone
                else "DisplayNam,MailingAdd,AddlAddrLi,MailingC_1,MailingSta,MailingZip,MailingZ_1,DisplayDes,PropClassD,Improvemen,WorkValue_,WorkValue1,WorkValu_1"
            ),
        )
        state = rows(
            m.adapter.STATE[0],
            "PARCEL_ID",
            "OWNER1,OWNER2,MAIL_ADD1,MAIL_ADD2,MAIL_CITY,MAIL_STATE,MAIL_ZIP,VAL_IMPVTS,VAL_TOTAL,LGL_DESCR",
        )
        for i in ids:
            cc = [v for v in county if v[pid] == i]
            st = [v for v in state if v["PARCEL_ID"] == i]
            people = {
                n.ob.normalize(v[f])
                for vs, fs in [
                    (cc, ["Owner_Full" if shoshone else "DisplayNam"]),
                    (st, ["OWNER1", "OWNER2"]),
                ]
                for v in vs
                for f in fs
                if v[f]
            }
            units = [
                old.ut.tuple_key(
                    " ".join(filter(None, [v["MAIL_ADD1"], v["MAIL_ADD2"]])),
                    " ".join(filter(None, [v["MAIL_CITY"], v["MAIL_STATE"]])),
                    v["MAIL_ZIP"],
                )
                for v in st
            ]
            if not shoshone:
                units.extend(
                    old.ut.tuple_key(
                        " ".join(filter(None, [v["MailingAdd"], v["AddlAddrLi"]])),
                        " ".join(filter(None, [v["MailingC_1"], v["MailingSta"]])),
                        v["MailingZ_1"] or v["MailingZip"],
                    )
                    for v in cc
                )
            hits = [
                kind
                for kind, index in lookup.items()
                if any(old.matches(index, people, t) for t in units or [None])
            ]
            fields = (
                ["Zoning", "SUBDIV_NAM"] if shoshone else ["DisplayDes", "PropClassD"]
            )
            legal = any(
                re.search(
                    r"\b(SKI|RESORT|CLUB|SILVER MOUNTAIN|LOOKOUT PASS|SCHWEITZER|TAMARACK|SUN VALLEY)\b",
                    str(t),
                    re.I,
                )
                for t in [v["LGL_DESCR"] for v in st]
                + [v[k] for v in cc for k in fields]
            )
            value = max(
                [v["VAL_TOTAL"] for v in st if v["VAL_TOTAL"] is not None], default=None
            )
            built = {str(v.get("Improvemen")).strip().lower() for v in cc}
            land = gate.land_status(
                inside=op[i].get("overlap_m2", 0) > 0,
                near=op[i]["trigger"] or bool(people & names) or legal,
                irs_category="ski_or_club" if "ski_or_club" in hits else None,
            )
            result[i] = dict(
                operating=op[i],
                matched=bool(people & names),
                county_records=len(cc),
                state_records=len(st),
                tuple_checked=any(units),
                irs_categories=hits,
                legal_trigger=legal,
                zoning_checked=any(v.get("Zoning") for v in cc),
                subdivision_field=shoshone,
                subdivision_present=(
                    any(v.get("SUBDIV_NAM") for v in cc) if shoshone else None
                ),
                high_value=value >= 1000000 if value is not None else None,
                built=(
                    True
                    if any(v["VAL_IMPVTS"] for v in st)
                    or built & {"yes", "y", "improved"}
                    else (
                        False
                        if built and built <= {"no", "n", "vacant", "unimproved", "0"}
                        else None
                    )
                ),
                land=land,
            )
        print(
            c, len(cc), len(st), Counter(v["land"] for v in result.values()), flush=True
        )
    save(W / "checks", dict(pins=read(W / "pins"), irs_modified=stamp, lots=result))


def travel():
    items = read(W / "shapes79")
    data = n.access.build(
        m.Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[k, None, None, p] for k, p in items.items()])],
    )
    save(W / "travel", {k: n.travel(data, k) for k in items})


import numpy as np
import snowrecon_exposure as exp
from functools import lru_cache


@lru_cache(None)
def grid(c):
    meta = read(W / (c + ".info"))
    z = np.load(W / (c + ".npy"), mmap_mode="r")
    x, y, X, Y = meta["bounds"]
    t = n.audit.Affine(1, 0, x, 0, -1, Y)
    q = sh.geometry.shape(read(W / "jobs")[c]["geometry"])
    roads = n.roads(q, q.centroid.x)
    assert roads is not None
    return z, t, roads


def replay(item):
    k, v, g = item
    out = W / "results" / k
    if out.exists():
        return
    if v["extension"] and v["boundary_holds"]:
        save(out, dict(status="boundary review"))
        return
    disk()
    c = v["county"]
    z, t, roads = grid(c)
    q = sh.geometry.shape(g)
    job = n.row(k, q)
    epsg, p, _ = gate.rt.project(job)
    x, y, X, Y = p.buffer(55).bounds
    i = max(0, int((t.f - Y) // 3) * 3)
    j = max(0, int((x - t.c) // 3) * 3)
    sub = z[i : int(np.ceil((t.f - y) / 3)) * 3, j : int(np.ceil((X - t.c) / 3)) * 3]
    ts = t * n.audit.Affine.translation(j, i)
    need = n.audit.geometry_mask([p.buffer(5)], sub.shape, ts, invert=True)
    missing = int(np.count_nonzero(need & ~np.isfinite(sub)))
    if missing:
        save(
            out, dict(status="pending_lidar", missing=missing, required=int(need.sum()))
        )
        return
    small = np.empty((sub.shape[0] // 3, sub.shape[1] // 3), np.float32)
    t3 = ts * n.audit.Affine.scale(3)
    exp.reproject(
        sub,
        small,
        src_transform=ts,
        dst_transform=t3,
        src_crs=epsg,
        dst_crs=epsg,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=exp.Resampling.bilinear,
    )
    original = gate.rt.terrain.steep_runs
    held = []

    def capture(*args):
        run, cells = original(*args)
        held.append(cells)
        return run, cells

    road = p.distance(roads)
    with patch.object(gate.rt.terrain, "steep_runs", capture):
        raw = n.audit.analyse(
            dict(job, rule="R0", road_m=road, floor_m=v["fit"]["floor_m"]),
            (small.astype(float), t3),
        )
    fwd = n.w.projector(job["lon"])[0]
    for mode in ["cat", "return_line"]:
        raw[mode + "_clear"] = n.clear(raw[mode], held[0], t3, p, fwd)
    if raw["return_line"]:
        raw["base_road_m"] = transform(
            fwd, sh.Point(raw["return_line"]["polyline"][-1])
        ).distance(roads)
    save(
        out,
        dict(
            required=int(need.sum()),
            missing=0,
            road_m=road,
            **{
                k: raw[k]
                for k in [
                    "status",
                    "gates",
                    "return_line_clear",
                    "cat_clear",
                    "steep_max_run_m",
                    "pct_35p",
                    "return_m",
                    "vertical_m",
                    "days",
                ]
            },
            line=raw["return_line"]["polyline"] if raw["return_line"] else [],
            base_road_m=raw.get("base_road_m"),
        ),
    )
    print(k, raw["return_m"], flush=True)


def compute():
    from multiprocessing import get_context

    (W / "results").mkdir(exist_ok=True)
    shapes = read(W / "shapes79")
    records = read(W / "records")
    keys = sorted(
        read(W / "plans").items(),
        key=lambda x: (
            min((r["shortfall_m"] for r in records.get(x[0], [])), default=10),
            len(x[0]),
        ),
    )
    with get_context("spawn").Pool(4) as pool:
        list(
            pool.imap_unordered(
                replay,
                [
                    (k, v, shapes[k])
                    for k, v in keys
                    if (W / (v["county"] + ".info")).exists()
                    and not (W / "results" / k).exists()
                ],
            )
        )


def extra_rings():
    for c in COUNTIES:
        table = read(W / (c + ".blocks"))
        for i in read(W / (c + ".cuts")):
            if "neighbours" in table[i]:
                continue
            p = sh.from_wkb(read(W / (c + ".geo"))[i])
            box = transform(m.edge.ll, p).buffer(0.00025).bounds
            ids = m.post(
                m.source(c)[0],
                geometry=",".join(map(str, box)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnIdsOnly="true",
            )["objectIds"]
            records = list(m.object_rows(c, sorted(ids)))
            tokens = {t for r, t in records if r["pid"] == i}
            assert len(tokens) == 1 and None not in tokens
            contacts = {}
            for r, t in records:
                j = r["pid"]
                if j == i or not r["geometry"]:
                    continue
                q = m.edge.polygon(
                    transform(m.edge.xy, sh.geometry.shape(r["geometry"]))
                )
                if p.intersects(q):
                    z = m.prev.contact(p, q)
                    same = t in tokens
                    contacts[j or "unkeyed"] = dict(
                        z,
                        same=same,
                        reason=(
                            "other or unverified block"
                            if not same
                            else "connected" if z["connected"] else "no shared edge"
                        ),
                    )
            table[i]["neighbours"] = contacts
        save(W / (c + ".blocks"), table)


def native_hits(z, t, line):
    """Factor #453 D8 by measured line. The parcel mask only selects source cells."""
    target = n.audit.geometry_mask(
        [line.buffer(exp.PARAM["reach_m"], quad_segs=64)], z.shape, t, invert=True
    )
    dest = exp.flow(z, target)
    angle = exp.slope(z, 1)
    ix = np.flatnonzero(exp.band(angle) & target.ravel()[dest])
    end = dest.flat[ix]
    del dest
    idx, rev = np.unique(end, return_inverse=True)
    hy, hx = np.divmod(idx, z.shape[1])
    pts = sh.points(t.c + hx + 0.5, t.f - hy - 0.5)
    touch = sh.line_interpolate_point(line, sh.line_locate_point(line, pts))
    iy = np.floor(t.f - sh.get_y(touch)).astype(int)
    jx = np.floor(sh.get_x(touch) - t.c).astype(int)
    drop = z.flat[ix].astype(float) - z[iy, jx][rev]
    hit = drop > 0
    return ix[hit], angle.flat[ix[hit]], drop[hit]


def exposures():
    shapes = read(W / "shapes79")
    bucket = defaultdict(list)
    results = {}
    for k, v in read(W / "plans").items():
        p = W / "results" / k
        if not p.exists():
            continue
        r = read(p)
        if r.get("line"):
            bucket[v["county"], json.dumps(r["line"])].append(k)
    print("distinct routes", len(bucket), flush=True)
    for (c, trace), keys in bucket.items():
        z, t, _ = grid(c)
        line = transform(
            n.w.projector(read(W / "jobs")[c]["lon"])[0],
            sh.LineString(json.loads(trace)),
        )
        ix, angle, drop = native_hits(z, t, line)
        for index, k in enumerate(keys):
            q = sh.geometry.shape(shapes[k])
            _, p, _ = gate.rt.project(n.row(k, q))
            mask = n.audit.geometry_mask([p], z.shape, t, invert=True)
            use = mask.flat[ix]
            count = int(use.sum())
            size = int(mask.sum())
            out = dict(
                area_m2=count,
                share_pct=100 * count / size,
                footprint_cells=size,
                steepest_deg=float(angle[use].max()) if count else None,
                drop_m=float(drop[use][np.argmax(z.flat[ix[use]])]) if count else None,
                **exp.PARAM,
            )
            if not index:
                assert exp.exposure(z, t, mask, line) == out
            results[k] = out
        print(c, len(keys), len(results), flush=True)
        save(W / "exposure", results)


def second():
    # Only one new lot within five hops when extending the two counties' queued sets.
    c = "Shoshone"
    geo = read(W / (c + ".geo"))
    ledger = read(W / (c + ".blocks"))
    ids = {
        j
        for v in ledger.values()
        for j, z in v.get("neighbours", {}).items()
        if z["reason"] == "connected" and j not in geo
    }
    if not ids:
        return
    assert ids == {"44N07E330200"}
    j = next(iter(ids))
    url, pid = m.source(c)
    data = m.post(
        url,
        where=pid + "=" + repr(j),
        outFields=pid,
        f="geojson",
        outSR=4326,
        geometryPrecision=9,
    )
    (feature,) = data["features"]
    p = m.edge.polygon(transform(m.edge.xy, sh.geometry.shape(feature["geometry"])))
    geo[j] = p.wkb_hex
    i = next(
        i
        for i, v in ledger.items()
        if v.get("neighbours", {}).get(j, {}).get("reason") == "connected"
    )
    ledger[j] = dict(block=ledger[i]["block"], kind=ledger[i]["kind"])
    save(W / (c + ".geo"), geo)
    save(W / (c + ".blocks"), ledger)
    layers()
    extra_rings()


def accelerated():
    """Coalesce adjacent COG tile ranges, then use the same native window reader."""
    from concurrent.futures import ThreadPoolExecutor
    import os, requests, rasterio as rio
    import snowrecon_ravalli75 as prev

    c = "Benewah"
    folder = W / "local"
    folder.mkdir(exist_ok=True)
    job = read(W / "jobs")[c]
    epsg, p, _ = gate.rt.project(job)

    def collect(url):
        disk()
        file = folder / url.split("/")[-1]
        if file.exists():
            return
        tmp = file.with_suffix(".part")
        r = requests.head(url, timeout=45)
        r.raise_for_status()
        size = int(r.headers["Content-Length"])
        with tmp.open("wb") as f:
            f.truncate(size)

            def get(pair):
                l, h = pair
                disk()
                assert 0 <= l < h <= size and h - l < min(size, 16 * 2**20)
                _, body = n.audit.fetch_range(
                    "GET",
                    url,
                    dict(Range=f"bytes={l}-{h-1}", **{"Accept-Encoding": "identity"}),
                    h - l,
                    f"bytes {l}-{h-1}/{size}",
                )
                assert os.pwrite(f.fileno(), body, l) == len(body)

            get((0, 524288))
            spans = []
            with rio.open(tmp) as ds:
                assert ds.res == (1, 1)
                clip = ds.window(
                    *exp.transform_bounds(epsg, ds.crs, *p.buffer(75).bounds)
                )
                for (y, x), w in ds.block_windows(1):
                    if not rio.windows.intersect(w, clip):
                        continue
                    off = int(ds.get_tag_item(f"BLOCK_OFFSET_{x}_{y}", "TIFF", 1) or 0)
                    length = int(ds.get_tag_item(f"BLOCK_SIZE_{x}_{y}", "TIFF", 1) or 0)
                    if length:
                        spans.append((off, off + length))
            assert spans
            ranges = []
            for l, h in sorted(spans):
                if (
                    ranges
                    and l - ranges[-1][1] < 20000
                    and h - ranges[-1][0] < 8 * 2**20
                ):
                    ranges[-1] = (ranges[-1][0], h)
                else:
                    ranges.append((l, h))
            print(file.name, len(ranges), sum(h - l for l, h in ranges), flush=True)
            with ThreadPoolExecutor(6) as pool:
                list(pool.map(get, ranges))
        tmp.replace(file)

    prev.W = prev.rb.W = prev.a.e.WORK = W
    exp.setup()
    n.audit.guard = disk
    original = rio.open

    def local(path, *args, **kwargs):
        if str(path).startswith("/vsicurl/"):
            url = next(
                u for u in read(W / (c + ".json")) if path.endswith(u.split("/")[-1])
            )
            collect(url)
            path = folder / url.split("/")[-1]
        return original(path, *args, **kwargs)

    def jobs(path):
        if path == W / "jobs":
            return {c: job}
        return read(path)

    with patch.object(prev, "read", jobs), patch.object(rio, "open", local):
        prev.acquire()


TRAVEL = {"strip", "public", "airline", "major", "town", "city50k", "city100k"}


def criteria(v):
    return dict(
        native_1m=v["native_1m"],
        own_R0=gate.floor_status(v["fit"]) == "qualified",
        same_owner=v["same_owner"] is True,
        connected=v["connected"],
        boundary=not v["boundary_holds"],
        cat=v["cat_clear"],
        descent=v["return_line_clear"],
        rule10=v["land"] == "clear"
        or (v["land"] == "unresolved" and bool(v.get("unresolved_step"))),
        travel=set(v["travel"]) == TRAVEL
        and all(x is not None for x in v["travel"].values()),
        handoff=v["handoff"],
        M1=v["comparison"] == M1 and 0 < v["shortfall_m"] <= 5,
    )


def verdict(v):
    tests = criteria(v)
    if v["land"] == gate.EXCLUDED:
        return gate.EXCLUDED
    if v["same_owner"] is None:
        return "ownership_unverified"
    if not v["same_owner"]:
        return "multi_owner_assemblage"
    if all(tests.values()):
        return "discretion_candidate"
    if (
        all(t for k, t in tests.items() if k != "M1")
        and v["shortfall_m"] <= 0
        and v["comparison"] in ("pass", "review", "steep terrain review")
    ):
        return "raw_pass_candidate"
    return "held"


def raw_inputs(r):
    g = r["gates"]
    x = dict(
        drop=g["vertical"]["value"],
        road_m=r["road_m"],
        steep_sustained=r["steep_max_run_m"] >= gate.rt.terrain.SUSTAINED_M,
        return_15_25_m=r["return_m"],
        transport=bool(g["transport"]["value"]),
        vert_above_floor_m=r["vertical_m"],
        ski_ac_above_floor=g["floor"]["ski_ac"],
        models={gate.us.CFG["active"]: dict(days_without_refill=r["days"])},
    )
    assert gate.us.evaluate(x)["gates"] == g
    return x


def classify(v, r, layers):
    x = raw_inputs(r)
    v.update(raw=gate.us.evaluate(x)["tier"], shortfall_m=150 - r["return_m"])
    v["comparison"] = gate.decision(
        x,
        v["fit"],
        native_verified=v["native_1m"],
        lots=layers,
        cat_clear=r["cat_clear"],
        descent_clear=r["return_line_clear"],
        land=v["land"],
        discretion_with_steep_review=True,
    )
    v["criteria"] = criteria(v)
    v["failed"] = [
        k
        for k, passed in v["criteria"].items()
        if not passed and not (k == "M1" and v["comparison"] == "boundary review")
    ]
    v["outcome"] = verdict(v)


def recovery(k, rows):
    base = set(k.split("+"))
    more = sorted(j for j in rows if base < set(j.split("+")))
    usable = [
        j for j in more if all(t for f, t in rows[j]["criteria"].items() if f != "M1")
    ]
    best = min(
        usable,
        key=lambda j: (rows[j]["shortfall_m"], len(j.split("+")), j),
        default=None,
    )
    return dict(
        additions=more,
        best=best,
        shortfall_m=rows[best]["shortfall_m"] if best else None,
        reason=(
            "five-lot limit"
            if len(base) == 5
            else (
                "no qualifying extension"
                if not best
                else (
                    "return still short"
                    if rows[best]["shortfall_m"] > 0
                    else "return recovered"
                )
            )
        ),
    )


def resort_polygons(digest):
    source = m.Path.home() / ".cache/snowrecon/openskimap" / (digest + ".geojson")
    assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
    polygons = {}
    for f in read(source)["features"]:
        props = f["properties"]
        label = props.get("name")
        if (
            label in ("Silver Mountain Resort", "Lookout Pass")
            and props["status"] == "operating"
        ):
            polygons[label] = transform(
                m.edge.xy, sh.make_valid(sh.geometry.shape(f["geometry"]))
            )
    assert len(polygons) == 2
    return polygons


def publish():
    records = read(W / "records")
    plans = read(W / "plans")
    checks = read(W / "checks")
    travel = read(W / "travel")
    exposures = read(W / "exposure")
    dd = read(ROOT / "data/snowrecon_us_benewah_dd.json")["sites"]
    prior = {key(v["owner_type"]["query"]): i for i, v in dd.items()}
    handoff = {}
    ledger = {}
    traces = {}
    resorts = resort_polygons(checks["pins"]["ski_areas"])
    proof = {}
    for c in COUNTIES:
        blocks = read(W / (c + ".blocks"))
        original = read(W / (c + ".geo"))
        for i, x in read(W / (c + ".cuts")).items():
            del x["private"]
            parcel = sh.from_wkb(original[i])
            x["resort_gap_m"] = {
                label: parcel.distance(p) for label, p in resorts.items()
            }
            assert (
                min(x["resort_gap_m"].values()) > 5
                or checks["lots"][i]["operating"]["trigger"]
            )
            ledger[i] = dict(county=c, **x, **blocks[i], **checks["lots"][i])
        info = read(W / (c + ".info"))
        identity = read(W / (c + ".identity"))
        assert (
            info["missing"] == 0
            and len(identity) == len(info["windows"])
            and all(
                x["valid"] and not x["different"] and x["resolution_m"] == 1
                for x in identity
            )
        )
        proof[c] = dict(info, identity=identity)
    rows = {}
    for k, v in plans.items():
        ids = k.split("+")
        lots = [ledger[i] for i in ids]
        assert len(ids) <= 5 and all(x["neighbours"] for x in lots)
        step = (
            "Verify operating boundaries, subdivision build-out and parent or club affiliations. "
            + (
                "Verify affiliation through a cadastral mailing match. The county layer lacks this field."
                if v["county"] == "Shoshone"
                else "Check county zoning and subdivision plats."
            )
        )
        land = next(
            (
                status
                for status in [gate.EXCLUDED, "operating land review"]
                if any(x["land"] == status for x in lots)
            ),
            "unresolved",
        )
        h = dict(
            lots=ids,
            block=v["block"],
            recorded_class=lots[0]["kind"],
            deed_limits="unknown",
            land_swap="unknown",
            winter_access="unknown",
            legal_access="unknown",
            for_sale="unknown",
            easement="unknown",
            built=[x["built"] for x in lots],
            high_value=[x["high_value"] for x in lots],
            land=land,
            unresolved_step=step,
            travel=travel[k],
        )
        if k in prior:
            d = dd[prior[k]]
            h.update(
                prior_dd=prior[k],
                listing_search=d["sale"]["value"],
                pad_easement_pct=d["easement"]["easement_pct"],
                nced_overlap_m2=d["nced"]["overlap_m2"],
            )
        handoff[k] = h
        r = read(W / "results" / k)
        history = records.get(k, [])
        shorts = [x["shortfall_m"] for x in history]
        line = r.pop("line", [])
        if line:
            r["trace"] = hashlib.sha256(json.dumps(line).encode()).hexdigest()
            traces[r["trace"]] = line
        v.update(
            r,
            records=len(history),
            range_m=[min(shorts), max(shorts)] if shorts else None,
            travel=h["travel"],
            handoff=k in handoff,
            land=land,
            unresolved_step=step,
            native_1m=r.get("missing") == 0,
            exposure=exposures.get(k),
            recorded_class=h["recorded_class"],
            closest_operating_m=min(x["operating"]["gap_m"] for x in lots),
        )
        if v["native_1m"]:
            assert not line or v["exposure"]
            classify(v, r, [x["cuts"] for x in lots])
        else:
            assert v["extension"] and v["boundary_holds"]
            v.update(
                comparison="boundary review",
                shortfall_m=None,
                cat_clear=None,
                return_line_clear=None,
                outcome="held",
                failed=["boundary"],
            )
            v["criteria"] = criteria(v)
            for f in ["native_1m", "cat", "descent", "M1"]:
                v["criteria"][f] = None
        rows[k] = v
    for k in records:
        rows[k]["recovery"] = recovery(k, rows)
    ordered = sorted(
        rows,
        key=lambda k: (
            rows[k]["land"] == gate.EXCLUDED,
            rows[k]["extension"],
            (rows[k]["range_m"] or [999])[0],
            len(k.split("+")),
            k,
        ),
    )
    tables = {"discretion_candidates": [], "raw_pass_candidates": [], "rest": []}
    for k in ordered:
        t = rows[k]["outcome"] + "s"
        tables[t if t in tables else "rest"].append(k)
    print(
        Counter(
            (
                v["county"],
                v["extension"],
                v["outcome"],
                v.get("return_m"),
                tuple(v["failed"]),
            )
            for v in rows.values()
        )
    )
    disk()
    samples = [int(i) for f in ["free", "disk"] for i in (W / f).read_text().split()]
    audit = dict(
        bytes_used=int((W / "bytes").read_text()),
        disk_samples=len(samples),
        min_free_bytes=min(samples),
        windows=proof,
        irs_modified=checks["irs_modified"],
        pins=checks["pins"],
        module_blob=subprocess.check_output(
            ["git", "hash-object", gate.__file__], text=True
        ).strip(),
    )
    assert audit["min_free_bytes"] >= 5 * 2**30 and audit["bytes_used"] <= 2**31
    save(OUT / "records.json", records)
    save(OUT / "audit.json", audit)
    save(DOC / "handoff.json", handoff)
    save(DOC / "lots.json", ledger)
    save(DOC / "returns.json", traces)
    save(DOC / "review.json", dict(**tables, rows={k: rows[k] for k in ordered}))


if __name__ == "__mp_main__":
    import snowrecon_exposure as exp

    exp.WORK = n.WORK = W
    n.LIMIT = 2**31
if __name__ == "__main__":
    init()
    for step in sys.argv[1:]:
        globals()[step]()
