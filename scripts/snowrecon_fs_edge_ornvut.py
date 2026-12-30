"""State adapters for the shared forest edge search. Run from repository root."""

import json, sys, math
from unittest.mock import patch
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import shapely as sh
from shapely.ops import transform
import fiona, pyogrio
import snowrecon_fs_edge_corners as e
import snowrecon_utah as ut, snowrecon_rich as rich, snowrecon_plateaus as pl
import snowrecon_pnw_sweep as pnw
from snowrecon_or_gaps import DOUGLAS_URL
from snowrecon_fs_edge_corners import W, ROOT, read, save, guard, xy, ll, mt, us, ob

DATA = ROOT / "data/snowrecon_fs_edge_ornvut"
NV = "https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers/County_Parcels_in_Nevada/MapServer/0"
NO = "contiguity (no owner field)"


def source(st, c):
    if st == "ut":
        return ut.SOURCE.format(c), "PARCEL_ID,OWN_TYPE,FIPS", []
    if st == "nv":
        return NV, "APN,Acres,County,PIN", []
    if c == "Douglas":
        return DOUGLAS_URL, "TAXID", []
    url, fields = pnw.SOURCES[c]
    meta = read(DATA / "or_fields.json").get(c, {})
    return url, fields, meta.get("comparison_fields", [])


def basis(st, c):
    return "same_owner" if source(st, c)[2] else NO


def grid(st):
    if st == "ut":
        for name, (c, b) in {
            **ut.WINDOWS,
            **pl.WINDOWS,
            **{k: (None, v) for k, v in rich.WINDOWS.items()},
        }.items():
            x, y, X, Y = b
            yield dict(
                cell=name,
                bounds=b,
                counties=[c] if c else list(rich.COUNTIES),
                floor_m=us.floor(round((y + Y) / 2, 6), round((x + X) / 2, 6))[
                    "floor_m"
                ],
                model="R0",
            )
    else:
        yield from west_grid(st)


@lru_cache(None)
def regions(st):
    with fiona.open("zip://" + str(mt.CACHE / "tl_2025_us_county.zip")) as src:
        return {
            f.properties["NAME"]: transform(xy, sh.geometry.shape(f.geometry))
            for f in src
            if f.properties["STATEFP"] == {"ut": "49", "or": "41", "nv": "32"}[st]
        }


@lru_cache(None)
def layers(st):
    guard()
    z = {
        "ut": W / "UT.zip",
        "nv": mt.CACHE / "truckee/NV.zip",
        "or": mt.CACHE / "wa-west/OR.zip",
    }[st]
    code = st.upper()
    meta, _, geoms, cols = pyogrio.raw.read(
        f"/vsizip/{z}/PADUS4_0_State{code}.gdb",
        layer=f"PADUS4_0Fee_State_{code}",
        columns=["Own_Type", "Mang_Name"],
    )
    assert "102039" in str(meta["crs"]) or "5070" in str(meta["crs"]), meta["crs"]
    d = dict(zip(meta["fields"], cols))
    g = sh.from_wkb(geoms)
    with fiona.open("zip://" + str(mt.CACHE / "tl_2025_us_aiannh.zip")) as src:
        tribe = sh.STRtree(
            [
                transform(xy, sh.geometry.shape(f.geometry))
                for f in src.filter(bbox=(-125, 35, -108, 47))
            ]
        )
    return (
        sh.STRtree(sh.get_parts(g[d["Own_Type"] != "PVT"])),
        sh.STRtree(sh.get_parts(g[d["Mang_Name"] == "USFS"])),
        tribe,
    )


def base(st, a, c):
    return W / st / (str(a["cell"]) + "-" + c)


def box(a):
    return transform(xy, sh.segmentize(sh.box(*a["bounds"]), 0.005))


def prepare(st):
    _, tree, _ = layers(st)
    for a in grid(st):
        if a["floor_m"] is None:
            continue
        b = box(a)
        ext = b.buffer(200).envelope
        forest = e.clip(tree, ext)
        line = forest.boundary.intersection(b) if forest.area else sh.LineString()
        for c in a["counties"]:
            p = base(st, a, c)
            p.parent.mkdir(parents=True, exist_ok=True)
            g = (
                line.intersection(regions(st)[c])
                if st != "nv"
                else line.intersection(sh.union_all(list(regions(st).values())))
            )
            p.with_suffix(".wkb").write_bytes(g.wkb)
            print(p.name, g.length, flush=True)


def query(st, c, **kw):
    key = st + c
    e.SRC[key] = (None, *source(st, c))
    return e.query(key, **kw)


def run(st, a, c):
    p = base(st, a, c)
    if p.with_suffix(".class").exists():
        return
    guard()
    g = sh.from_wkb(p.with_suffix(".wkb").read_bytes())
    if g.length and st == "or" and c != "Douglas" and c not in pnw.SOURCES:
        raise ValueError("no adapter")
    records = []
    for i, paths in enumerate(e.batches(g, 2000)):
        f = p.with_suffix(".batch" + str(i))
        if not f.exists():
            geom = json.dumps(
                dict(paths=paths, spatialReference=dict(wkid=5070)),
                separators=(",", ":"),
            )
            args = dict(
                geometry=geom,
                geometryType="esriGeometryPolyline",
                inSR=5070,
                distance=50,
                units="esriSRUnit_Meter",
                spatialRel="esriSpatialRelIntersects",
            )
            if c == "Union":
                buffer = transform(ll, sh.MultiLineString(paths).buffer(50))
                rings = [
                    list(r.coords)
                    for g in sh.get_parts(buffer)
                    for r in [g.exterior, *g.interiors]
                ]
                args = dict(
                    inSR=4326,
                    geometryType="esriGeometryPolygon",
                    geometry=json.dumps(
                        dict(rings=rings, spatialReference=dict(wkid=4326))
                    ),
                )
            save(f, inventory(st, c, args))
        records.append(read(f))
    ids = sorted({k for v in records for k in v["ids"]})
    save(p.with_suffix(".counts"), records)
    print(p.name, "inventory", len(ids), flush=True)
    rows = []
    for i in range(0, len(ids), 100):
        f = p.with_suffix(".page" + str(i))
        if not f.exists():
            save(f, [r for r, _ in parcel(st, c, ids[i : i + 100])])
        rows.extend(read(f))
    assert len(rows) == len(ids)
    save(p.with_suffix(".class"), rows)
    print(p.name, "lots", len(rows), flush=True)


def inventory(st, c, args):
    n = query(st, c, **args, returnCountOnly="true")["count"]
    ids = (
        sorted(query(st, c, **args, returnIdsOnly="true")["objectIds"] or [])
        if n
        else []
    )
    if n != len(set(ids)):
        raise ValueError("count mismatch")
    return dict(count=n, ids=ids)


def parcel(st, c, ids, compare=False):
    _, fields, names = source(st, c)
    allowed = fields.split(",") + (names if compare else [])
    for i in range(0, len(ids), 100):
        part = ids[i : i + 100]
        feats = query(
            st,
            c,
            f="geojson",
            objectIds=",".join(map(str, part)),
            outFields=",".join(allowed),
            outSR=4326,
            geometryPrecision=9,
        )["features"]
        if len(feats) != len(part):
            raise ValueError("partial page")
        for f in feats:
            d = f["properties"]
            if not set(d) <= set(allowed):
                raise ValueError("unrequested fields")
            private = st == "ut" and str(d.get("OWN_TYPE")).lower() == "private"
            pid = d.get({"ut": "PARCEL_ID", "nv": "APN"}.get(st, fields.split(",")[-1]))
            key = (
                tuple(str(d[k] or "").strip().casefold() for k in names)
                if compare
                else ()
            )
            yield dict(
                pid=str(pid or "").strip(),
                county=str(d.get("County", c)).title(),
                geometry=f["geometry"],
                public=st == "ut" and not private,
                comparable=True,
                private=private,
            ), (key if any(key) else ())


def tasks(st):
    return [
        (st, a, c) for a in grid(st) if a["floor_m"] is not None for c in a["counties"]
    ]


def jobs(st, fn):
    def work(t):
        try:
            fn(*t)
        except Exception as ex:
            if "disk guard" in str(ex):
                raise
            print(
                "ERROR", t[1]["cell"], t[2], type(ex).__name__, str(ex)[:70], flush=True
            )

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(work, tasks(st)))


def west_grid(st):
    import snowrecon_carson as carson

    deck = "pnw" if st == "or" else "nv"
    shifted = {
        r["cell"]: r["floor_m"]
        for r in read(ROOT / "data/snowrecon_us_awdb_impact.json")[
            "nevada_existing_terrain"
        ]
    }
    for r in read(e.OUT.parent / (deck + "-sweep") / "fits.json")["rows"]:
        if not r.get("intersects", r["inside"]):
            continue
        b = pnw.sweep.bounds(r)
        counties = (
            [c for c, g in regions(st).items() if box(dict(bounds=b)).intersects(g)]
            if st == "or"
            else ["NV"]
        )
        if not counties:
            continue
        floor = shifted.get(r["cell"], r["floor_m"]) if st == "nv" else r["floor_m"]
        if floor is not None:
            yield dict(
                cell=r["cell"],
                bounds=b,
                counties=counties,
                floor_m=floor,
                model="R0 #288" if st == "nv" and r["cell"] in shifted else "R0",
            )
    if st == "nv":
        anchor = carson.snow.fit(
            read(ROOT / "data/snowrecon_snowline.json")["regions"]["McCall"]["stations"]
        )
        sites = carson.weather()
        for k in ("Mount Rose", "Spooner", "Kingsbury"):
            _, b = carson.WINDOWS[k]
            x, y, X, Y = b
            fit = carson.floor_for(((y + Y) / 2, (x + X) / 2), sites, anchor)
            yield dict(
                cell=k,
                bounds=b,
                counties=["NV"],
                floor_m=fit["floor_m"],
                model="Sierra #173",
            )


def inspect(v, trees):
    r = e.inspect_lot(v, trees)
    if r.get("overlap", {}).get("status") == "strip" and not v["private"]:
        r.pop("shape", None)
        r.update(outcome="overlap_strip")
    return r


def screen(st, a, c):
    p = base(st, a, c)
    if not p.with_suffix(".class").exists() or p.with_suffix(".land").exists():
        return
    rows = read(p.with_suffix(".class"))
    b = box(a).buffer(200).envelope
    fee, forest, tribe = layers(st)
    local = tuple(sh.STRtree(sh.get_parts(e.clip(t, b))) for t in (fee, forest)) + (
        tribe,
    )
    out = []
    for v in rows:
        use = (
            local
            if v["geometry"]
            and b.contains(transform(xy, sh.geometry.shape(v["geometry"])).envelope)
            else layers(st)
        )
        r = inspect(v, use)
        if "shape" in r and r["contact_m"] < 10:
            r.pop("shape")
            r["outcome"] = "contact_under_10m"
        out.append(r)
    save(p.with_suffix(".land"), out)
    print(p.name, len(rows), sum("shape" in r for r in out), flush=True)


def heights(st, a, c):
    p = base(st, a, c)
    if not p.with_suffix(".land").exists():
        return
    rows = read(p.with_suffix(".land"))
    for r in rows:
        r["threshold_m"] = a["floor_m"] + us.CFG["minimum_vertical_m"]
        if "shape" not in r:
            continue
        g = sh.from_wkb(r["shape"])
        try:
            z, t = e.elevation(g)
            inside = e.geometry_mask([transform(ll, g)], z.shape, t, invert=True)
            if not inside.any():
                r.update(outcome="no_pixel", area_m2=g.area)
                continue
            if not e.np.isfinite(z[inside]).all():
                raise ValueError
        except (ValueError, IndexError):
            r.update(outcome="incomplete_dem")
            continue
        r["max_z"] = float(z[inside].max())
        r["outcome"] = (
            "high_corner" if r["max_z"] >= r["threshold_m"] else "below_floor_plus_150"
        )
    save(p.with_suffix(".high"), rows)
    print(p.name, Counter(r["outcome"] for r in rows), flush=True)


def main(st, commands):
    for cmd in commands:
        if cmd == "prep":
            prepare(st)
        elif cmd == "run":
            jobs(st, run)
        elif cmd == "screen":
            layers(st)
            jobs(st, screen)
        elif cmd == "ground":
            e.ground()
            e.mosaics.cache_clear()
        elif cmd == "heights":
            e.mosaics()
            jobs(st, heights)


def key(v):
    return v["county"] + ":" + v["pid"]


def rings(st, a, c):
    p = base(st, a, c)
    if p.with_suffix(".blocks").exists() or not p.with_suffix(".high").exists():
        return
    roots = {
        key(v): v for v in read(p.with_suffix(".high")) if v["outcome"] == "high_corner"
    }
    if not roots:
        save(p.with_suffix(".blocks"), [])
        return
    compare = basis(st, c) == "same_owner"
    todo = [transform(ll, sh.from_wkb(v["shape"])) for v in roots.values()]
    geom = {}
    names = {}
    raw = {}
    seen = set()
    checked = {}
    parity = []
    dupes = set()
    # Four adjoining rings reach every lot in a connected five-lot layout.
    for depth in range(4):
        if not todo:
            break
        guard()
        ids = set()
        areas = sh.union_all([g.envelope.buffer(0.00012, quad_segs=1) for g in todo])
        for area in sh.get_parts(areas):
            args = dict(
                inSR=4326,
                geometryType="esriGeometryEnvelope",
                geometry=",".join(map(str, area.bounds)),
            )
            batch = inventory(st, c, args)
            parity.append(batch["count"])
            ids.update(batch["ids"])
        for v, name in parcel(st, c, sorted(ids - seen), compare):
            if not v["pid"] or not v["geometry"] or v["public"]:
                continue
            k = key(v)
            if k in raw:
                dupes.add(k)
                continue
            raw[k] = v
            names[k] = name
            geom[k] = e.polygon(sh.geometry.shape(v["geometry"]))
        seen.update(ids)
        graph = ob.edges(geom)
        todo = []
        active = set(roots) & set(geom)
        for level in range(depth + 2):
            for k in sorted(active - checked.keys()):
                checked[k] = inspect(raw[k], layers(st))
            active = {k for k in active if "shape" in checked[k] and k not in dupes}
            if level == depth + 1 or level == 4:
                break
            more = {
                j
                for k in active
                for j in graph[k]
                if not compare or (names[k] and names[k] == names[j])
            }
            if level == depth:
                todo = [geom[k] for k in more - active]
            active.update(more)
        print(p.name, depth, len(seen), len(active), len(todo), flush=True)
    members = {}
    for k in active:
        members[k] = dict(
            checked[k],
            same=sorted(
                j
                for j in graph[k] & active
                if not compare or (names[k] and names[k] == names[j])
            ),
        )
    result = []
    pending = set(roots)
    while pending:
        k = min(pending)
        if k not in members:
            result.append(
                dict(
                    roots=[k],
                    reason=(
                        "duplicate_id"
                        if k in dupes
                        else checked.get(k, {}).get("outcome", "unresolved_id")
                    ),
                )
            )
            pending.remove(k)
            continue
        comp = ob.component(
            k,
            {i: set(v["same"]) for i, v in members.items()},
            dict.fromkeys(members, True),
        )
        result.append(
            dict(
                roots=sorted(comp & pending), lots={i: members[i] for i in sorted(comp)}
            )
        )
        pending -= comp
    save(
        p.with_suffix(".rings"),
        dict(
            counts=parity,
            unique=len(seen),
            excluded=[
                {k: v for k, v in r.items() if k != "shape"}
                for i, r in checked.items()
                if i not in members
            ],
        ),
    )
    save(p.with_suffix(".blocks"), result)


@lru_cache(None)
def counties():
    return [
        (k, transform(xy, g))
        for k, g in e.west.counties()
        if k[:2] in ("49", "32", "41", "16", "53")
    ]


def lotstats(p, floor):
    z, t = e.elevation(p)
    inside = e.geometry_mask([transform(ll, p)], z.shape, t, invert=True)
    if not inside.any():
        inside = e.geometry_mask(
            [transform(ll, p)], z.shape, t, invert=True, all_touched=True
        )
    if not inside.any() or not e.np.isfinite(z[inside]).all():
        raise ValueError("missing lot DEM")
    dy, dx = e.np.gradient(z)
    slope = e.np.degrees(
        e.np.arctan(
            e.np.hypot(
                dy / abs(t.e * 111132),
                dx / (t.a * 111320 * math.cos(math.radians(t.f))),
            )
        )
    )
    return dict(
        high=float(z[inside].max()),
        low=float(z[inside].min()),
        gentle=int((inside & (z >= floor) & (slope >= 15) & (slope <= 25)).sum()),
        steep=int((inside & (z >= floor) & (slope > 25) & (slope <= 35)).sum()),
        road_m=e.distance(p),
    )


def picks(b, stats, floor, maximum):
    # Rank connected layouts by road reach, snow-supported vertical and gentler return area.
    best = {}
    counts = Counter()
    for ids in e.active_groups(b):
        n = len(ids)
        if n > maximum:
            break
        if maximum > 3 and n <= 3:
            continue
        counts[n] += 1
        v = [stats[k] for k in ids]
        hi = max(vv["high"] for vv in v)
        lo = min(vv["low"] for vv in v)
        vert = max(0, hi - max(lo, floor))
        distance = min(vv["road_m"] for vv in v)
        gentle = sum(vv["gentle"] for vv in v)
        score = (
            distance > us.CFG["road_limit_m"],
            vert < us.screening_relief_m(),
            -gentle,
            -vert,
            -sum(vv["steep"] for vv in v),
            distance,
            ids,
        )
        for k in ids:
            if k in b["roots"] and ((k, n) not in best or score < best[k, n]):
                best[k, n] = score
    return sorted({v[-1] for v in best.values()}, key=lambda v: (len(v), v)), counts


def routes(st, a, c, expanded=False):
    p = base(st, a, c)
    dest = p.with_suffix(".expanded" if expanded else ".run")
    if not p.with_suffix(".blocks").exists() or dest.exists():
        return
    result = []
    for b in read(p.with_suffix(".blocks")):
        keys = b.get("lots", {})
        if not keys:
            result.append(dict(roots=b["roots"], reason=b["reason"]))
            continue
        geo = {k: sh.from_wkb(v["shape"]) for k, v in keys.items()}
        stats = {k: lotstats(g, a["floor_m"]) for k, g in geo.items()}
        props = {k: (g, stats[k]["road_m"]) for k, g in geo.items()}
        rows = []
        counts = Counter()
        for size in (3, 5):
            choices, nums = picks(b, stats, a["floor_m"], size)
            counts.update(nums)
            for ids in choices:
                r = e.site(
                    st, dict(a, cell=str(a["cell"]).replace(" ", "")), ids, props
                )
                rows.append(r["snowrecon_id"])

            def works(uid):
                f = W / (uid + ".result") if expanded else W / "sites" / (uid + ".json")
                return f.exists() and read(f)["tier"] in ("pass", "steep_review")

            if any(works(uid) for uid in rows):
                break
        result.append(dict(roots=b["roots"], stats=stats, counts=counts, ids=rows))
        print(p.name, len(rows), counts, flush=True)
    save(dest, result)


if __name__ == "__main__":
    st = sys.argv[1]
    W.mkdir(parents=True, exist_ok=True)
    guard()
    if not (W / "west-start").exists():
        save(W / "west-start", guard())
    if sys.argv[2] == "rings":
        layers(st)
        jobs(st, rings)
    elif sys.argv[2] in ("routes", "expand"):
        e.mosaics()
        counties()
        with patch.object(e, "counties", counties), ThreadPoolExecutor(3) as pool:
            list(
                pool.map(
                    lambda args: routes(*args, expanded=sys.argv[2] == "expand"),
                    tasks(st),
                )
            )
    else:
        main(st, sys.argv[2:])
