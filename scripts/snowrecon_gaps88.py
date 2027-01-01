"""Report-only county parcel checks after the four-state comparison."""

import json
import re
import subprocess
from collections import Counter, defaultdict
from functools import lru_cache
from unittest.mock import patch

import snowrecon_floor86 as f
import snowrecon_id83 as prev
from shapely.geometry.polygon import orient
from snowrecon_dd_mt import classify
from snowrecon_floor86 import ROOT, W, b, c, edge, gate, m, read, save, sh, transform

D = f.D.parent / "gaps88"
BON = "RP57N03W011502A+RP57N03W017200A+RP57N03W020301A"


def guard():
    free = (
        int(subprocess.check_output(["df", "-k", str(W)]).splitlines()[-1].split()[3])
        * 1024
    )
    if free < 6 * 2**30:
        raise SystemExit("disk stop")
    with (W / "disk").open("a") as h:
        print(free, file=h)
    return free


def setup():
    W.mkdir(exist_ok=True, parents=True)
    b.rb.disk = m.u.disk_sample = b.n.guard = c.a.e.guard = guard
    guard()
    c.init()
    m.W = W


def get(url, **params):
    r = b.rb.checked(url, params={"f": "json", **params}, timeout=18)
    r.raise_for_status()
    x = r.json()
    if (
        "error" in x
        or x.get("exceededTransferLimit")
        or x.get("properties", {}).get("exceededTransferLimit")
    ):
        raise ValueError("service error or truncated response")
    return x


def controls():
    # The guarded acquisition meter lives at the work root. CAL reads it in cal/.
    (W / "cal").mkdir(exist_ok=True)
    for name in ("bytes", "disk"):
        path = W / "cal" / name
        if not path.exists():
            path.symlink_to(W / name)
    c.DOC = D
    c.controls()


SERV = {
    "Bonner": (m.source("Bonner")[0], "pin", "owner1,owner2", "lastasmvalue", ""),
    "Boundary": (m.source("Boundary")[0], "parcel_id", "owner_1", "", ""),
    "Benewah": (m.source("Benewah")[0], "Parcel", "DisplayNam", "", "Improvemen"),
}


def same(t, u):
    return bool(t and t == u)


def improved(v):
    if isinstance(v, str) and v.lower() in ("improved", "unimproved"):
        return v.lower() == "improved"
    return float(v) > 0 if v is not None else None


def rows(county, **kw):
    url, field, names, total, imp = SERV[county]
    fields = ",".join(x for x in (field, names, total, imp) if x)
    with patch.object(m.u, "disk_sample", guard):
        d = m.post(
            url,
            outFields=fields,
            f="geojson",
            outSR=4326,
            geometryPrecision=9,
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            **kw,
        )
    if d.get("properties", {}).get("exceededTransferLimit"):
        raise ValueError("truncated")
    parts = defaultdict(list)
    for feature in d["features"]:
        if not feature["geometry"]:
            continue
        v = feature["properties"]
        k = str(v[field] or "").strip()
        if not re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9. -]{3,45}", k):
            raise ValueError("missing parcel key")
        p = sh.make_valid(sh.geometry.shape(feature["geometry"]))
        t = tuple(
            x for key in names.split(",") if (x := edge.ob.normalize(v.get(key) or ""))
        )
        public = bool(t and m.adapter.PUBLIC.search(" ".join(t)))
        flag = {
            "recorded_class": classify(" ".join(t)) if t else "unknown",
            "public": public,
            "high_value": float(v[total]) >= 1e6 if v.get(total) is not None else None,
            "improved": improved(v.get(imp)),
        }
        parts[k].append((p, t if not public else (), flag))
    return {
        k: (
            sh.union_all([x[0] for x in group]),
            group[0][1] if len({x[1] for x in group}) == 1 else (),
            group[0][2],
        )
        for k, group in parts.items()
    }


@lru_cache(None)
def ski():
    result = {}
    for line in next(
        (c.Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson")
    ).open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        x = json.loads(line.strip().rstrip(b","))
        v = x["properties"]
        if (
            v["status"] != "operating"
            or not v.get("name")
            or x["geometry"]["type"] not in ("Polygon", "MultiPolygon")
        ):
            continue
        p = sh.make_valid(sh.geometry.shape(x["geometry"]))
        if sh.box(-125, 45, -115, 50).intersects(p):
            result[v["name"]] = p
    return result


@lru_cache(None)
def exempt(state):
    import csv
    import hashlib
    import io

    url = prev.cats.ut.IRS.replace("_ut.", "_" + state + ".")
    r = b.rb.checked(url, timeout=45)
    r.raise_for_status()
    items = list(csv.DictReader(io.StringIO(r.content.decode("latin1"))))
    save(
        D / (state + "-source.json"),
        {
            "url": url,
            "rows": len(items),
            "sha256": hashlib.sha256(r.content).hexdigest(),
        },
    )
    return prev.cats.exempt_index(items, prev.cats.operating())["ski_or_club"][0]


@lru_cache(None)
def operating():
    return prev.cats.operating()


def screen(county, lots, refs):
    maps = m.operating({k: g for k, (g, _, _) in lots.items()})
    results = {}
    for k, (p, t, flags) in lots.items():
        proj = b.n.w.projector(p.centroid.x)[0]
        q = transform(proj, p)
        areas = {
            name: q.distance(transform(proj, g))
            for name, g in ski().items()
            if g.distance(p) < 2
        }
        direct = any(gap <= 5 for gap in areas.values())
        match = bool(t and t in refs)
        operator = bool(set(t) & operating())
        club = bool(
            set(t)
            & exempt("id" if county in ("Bonner", "Benewah", "Boundary") else "wa")
        )
        land = gate.land_status(
            inside=direct,
            affiliated=operator or match,
            near=maps[k]["trigger"],
            irs_category="ski_or_club" if club else None,
        )
        results[k] = dict(
            flags,
            map=maps[k],
            polygon_m={
                name: gap
                for name, gap in areas.items()
                if name
                in (
                    "Schweitzer Mountain Resort",
                    "Crystal Mountain",
                    "Stevens Pass",
                    "Mission Ridge",
                    "Summit West",
                    "Summit East",
                    "Summit Central",
                    "Alpental",
                )
            },
            inside_or_5m=direct,
            operating_name=operator,
            record_match=match,
            irs_club=club,
            land=land,
        )
    return results


def roots(county, ids):
    data = rows(
        county, where=SERV[county][1] + " IN (" + ",".join(map(repr, ids)) + ")"
    )
    if set(data) != set(ids):
        raise ValueError("missing root")
    return data


def contacts(county, data):
    ledger = {}
    more = {}
    for i, (p, t, _) in data.items():
        nearby = rows(
            county,
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, p.buffer(0.00012).bounds)),
        )
        if i not in nearby:
            raise ValueError("root missing")
        links = []
        a = transform(edge.xy, p)
        for j, (g, u, flags) in nearby.items():
            if i == j:
                continue
            y = transform(edge.xy, g)
            gap = a.distance(y)
            if gap > 5:
                continue
            length = a.boundary.intersection(y.boundary).length
            area = a.intersection(y).area
            kind = (
                "overlap"
                if area
                else "edge"
                if length
                else "point"
                if gap == 0
                else "gap"
            )
            links.append(
                dict(
                    lot=j,
                    kind=kind,
                    shared_m=length,
                    gap_m=gap,
                    overlap_m2=area,
                    same_record=same(t, u) if t and u else None,
                    **flags,
                )
            )
            if length > 0 and same(t, u):
                more[j] = nearby[j]
        ledger[i] = links
    return ledger, {k: v for k, v in more.items() if k not in data}


def idaho():
    gaps = read(f.D / "gaps.json")
    results = read(D / "idaho.json") if (D / "idaho.json").exists() else {}
    for k in [BON] + [
        i
        for i, x in gaps.items()
        if x["state"] == "ID" and "R1" in x["evidence"] and "R1" in x["gaps"]
    ]:
        if k in results:
            continue
        county = f.audit()[k]["county"]
        data = roots(county, k.split("+"))
        refs = set()
        if k == BON:
            area = ski()["Schweitzer Mountain Resort"]
            for p in sh.get_parts(area):
                group = rows(
                    county,
                    geometryType="esriGeometryPolygon",
                    geometry=json.dumps(
                        {"rings": [list(orient(p, sign=-1).exterior.coords)]}
                    ),
                )
                refs.update(
                    t
                    for g, t, _ in group.values()
                    if t and g.intersection(area).area > 0
                )
        checks = screen(county, data, refs)
        print(county, len(refs), [(i, x["land"]) for i, x in checks.items()])
        ledger, more = contacts(county, data)
        checks.update(screen(county, more, refs) if more else {})
        allrows = {**data, **more}
        groups = {}
        for i, (g, t, _) in allrows.items():
            groups[i] = sorted(j for j, (_, u, _) in allrows.items() if same(t, u))
        results[k] = {
            "county": county,
            "url": SERV[county][0],
            "screen": checks,
            "reference_groups": len(refs),
            "contacts": ledger,
            "groups": groups,
        }
        print(k, groups)
        save(
            W / (county + "-" + k),
            {i: sh.geometry.mapping(g) for i, (g, t, _) in allrows.items()},
        )
        save(D / "idaho.json", results)


def idclip():
    geo = {
        i: transform(edge.xy, sh.geometry.shape(g))
        for k, v in read(D / "idaho.json").items()
        for i, g in read(W / (v["county"] + "-" + k)).items()
    }
    prev.clip(geo)


SERV.update(
    {
        "Snohomish": (
            "https://services6.arcgis.com/z6WYi9VRHfgwgtyW/arcgis/rest/services/Parcels/FeatureServer/0",
            "PARCEL_ID",
            "OWNERNAME",
            "MKTTL",
            "MKIMP",
        ),
        "Pierce": (
            "https://services2.arcgis.com/1UvBaQ5y1ubjUPmd/arcgis/rest/services/Tax_Parcels/FeatureServer/0",
            "TaxParcelNumber",
            "",
            "Taxable_Value",
            "Improvement_Value",
        ),
        "Skagit": (
            "https://services7.arcgis.com/XXjVYS79YSu2RDpt/arcgis/rest/services/SkagitCounty_EAST_ParcelsTaxrollJoined/FeatureServer/0",
            "Parcel_Number",
            "Owner_Name",
            "Total_Market_Value",
            "Building_Value",
        ),
        "Yakima": (
            "https://services1.arcgis.com/y3YDrZ7YIj6QCKR0/arcgis/rest/services/Yakima_County_Parcels_2024/FeatureServer/0",
            "ASSESSOR_N",
            "",
            "",
            "",
        ),
        "Klickitat": (
            "https://services9.arcgis.com/jOyAPi8TFd9XL78l/arcgis/rest/services/KlickitatParcels_2026/FeatureServer/0",
            "PARCEL_NUM",
            "NAME",
            "TOTAL_AV",
            "IMPRV",
        ),
        "Cowlitz": (
            "https://services8.arcgis.com/UzhZJGK6vTdDwKdX/arcgis/rest/services/Tax_Parcels_Cowlitz/FeatureServer/0",
            "",
            "",
            "",
            "",
        ),
        "Lewis": ("https://maps.lewiscountywa.gov/", "", "", "", ""),
        "Kittitas": (
            "https://gis.co.kittitas.wa.us/kcgis/rest/services/OpenData/Parcels/MapServer/1",
            "",
            "",
            "",
            "",
        ),
        "Chelan": (
            "https://atlas.co.chelan.wa.us/arcgis/rest/services/ParcelsWithOwners/MapServer/0",
            "",
            "",
            "",
            "",
        ),
    }
)
CODES = {
    "47": "Okanogan",
    "61": "Snohomish",
    "53": "Pierce",
    "41": "Lewis",
    "15": "Cowlitz",
    "39": "Klickitat",
    "57": "Skagit",
    "77": "Yakima",
    "37": "Kittitas",
    "7": "Chelan",
    "33": "King",
}


def priority():
    data = f.audit()
    led = read(f.D / "adjacency.json")
    keys = [
        k
        for k, v in read(f.D / "gaps.json").items()
        if v["state"] == "WA" and "R1" in v["gaps"] and "R1" in v["evidence"]
    ]
    return {
        k: {
            "rank": min(data[k]["ranks"] or [None]),
            "county": CODES.get(
                led[k.split("+")[0]]["county"], led[k.split("+")[0]]["county"]
            ),
            "travel": data[k]["travel"],
        }
        for k in sorted(
            keys, key=lambda k: (min(data[k]["ranks"] or [float("inf")]), k)
        )
    }


def wa():
    from concurrent.futures import ThreadPoolExecutor

    top = priority()
    assert len(top) == 443
    save(
        D / "pending.json",
        {k: dict(top[k], status="adjacency_pending") for k in list(top)[30:]},
    )

    def one(county):
        keys = [k for k in list(top)[:30] if top[k]["county"] == county]
        url, field, *_ = SERV[county]
        dest = W / ("wa-" + county)
        out = read(dest) if dest.exists() else {}
        for k in keys:
            if k in out:
                continue
            v = dict(top[k], source=url)
            try:
                if not field:
                    get(url)
                    raise ValueError("no verified key")
                group = roots(county, k.split("+"))
                ledger, extra = contacts(county, group)
                allrows = {**group, **extra}
                v.update(
                    status="checked",
                    contacts=ledger,
                    groups={
                        i: sorted(j for j, (_, u, _) in allrows.items() if same(t, u))
                        for i, (_, t, _) in allrows.items()
                    },
                    screen=screen(county, allrows, set()),
                )
                save(
                    W / ("geometry-" + k),
                    {i: sh.geometry.mapping(p) for i, (p, t, _) in allrows.items()},
                )
            except (OSError, ValueError, KeyError, AssertionError) as exc:
                v.update(status="adjacency_pending", reason=type(exc).__name__)
            print(v["rank"], county, v["status"], len(v.get("groups", {})), flush=True)
            out[k] = v
            save(dest, out)
            if not field:
                for alt in keys[1:]:
                    out[alt] = dict(
                        top[alt],
                        source=url,
                        status="adjacency_pending",
                        reason=v["reason"],
                    )
                save(dest, out)
                break
        return out

    exempt("wa")
    operating()
    ski()
    with ThreadPoolExecutor(3) as ex:
        out = {
            k: v
            for d in ex.map(one, sorted({top[k]["county"] for k in list(top)[:30]}))
            for k, v in d.items()
        }
    save(D / "wa.json", {k: out[k] for k in list(top)[:30]})


def statewide():
    wa = read(D / "wa.json")
    native = read(f.D / "summary.json")["native"]
    keys = {i for k in list(wa) + list(native) for i in k.split("+")}
    geo = {}
    for i in range(0, len(keys), 10):
        d = m.post(
            f.URL,
            where="ORIG_PARCEL_ID IN ("
            + ",".join(map(repr, sorted(keys)[i : i + 10]))
            + ")",
            outFields="ORIG_PARCEL_ID,COUNTY_NM,VALUE_BLDG,VALUE_LAND",
            geometryPrecision=9,
            f="geojson",
            outSR=4326,
        )
        for r in d["features"]:
            v = r["properties"]
            k = v[f.FIELD]
            if str(v["COUNTY_NM"]) != read(f.D / "adjacency.json")[k]["county"]:
                continue
            geo[k] = r
    print("missing", keys - set(geo))
    save(W / "state", geo)
    jobs = {
        k: b.n.row(
            k,
            sh.union_all(
                [
                    sh.make_valid(sh.geometry.shape(geo[i]["geometry"]))
                    for i in k.split("+")
                ]
            ),
        )
        for k in native
    }
    save(W / "jobs", jobs)
    c.west.metadata()
    from datetime import date

    save(
        D / "tnm.json",
        {
            k: {
                "checked": date.today().isoformat(),
                "status": "pending_lidar",
                "products": read(W / (k + ".json")),
                "new": sorted(
                    set(read(W / (k + ".json"))) - {r["url"] for r in v["windows"]}
                ),
            }
            for k, v in native.items()
        },
    )


def waclip():
    import snowrecon_windows76 as v
    from snowrecon_inholdings70 import m

    fee, _ = v.c.fees("WA")
    for k, r in read(D / "wa.json").items():
        if not any(r.get("groups", {}).values()):
            continue
        for i, g in read(W / ("geometry-" + k)).items():
            dest = W / (i + ".land")
            if dest.exists():
                continue
            p = sh.geometry.shape(g)
            bounds = p.buffer(0.001).bounds
            with patch.object(
                v.nw, "fetch", lambda w, url, params, *a: get(url, **params)
            ):
                sma = sh.union_all([a for _, a in v.agency(W, bounds, i)])
            pad = sh.clip_by_rect(
                transform(v.c.inverse, v.c.local(fee, transform(v.c.project, p))),
                *bounds,
            )
            q = transform(edge.xy, p)
            layers = {}
            private = q
            for name, x in [("pad", pad), ("sma", sma)]:
                public = transform(edge.xy, sh.make_valid(x))
                cut = q.intersection(public)
                layers[name] = dict(
                    **v.c.depth(q, public), width_m=m.width(cut) if cut.area else 0
                )
                private = private.difference(public)
            save(dest, {"sources": layers, "private": private.wkb_hex})
            print(i, private.area)


def lot(i):
    return read(W / ("ID.work" if i.startswith("RP") else "") / (i + ".land"))


def grid():
    ids = read(D / "idaho.json")["RP46N01E044800"]["groups"]
    area = transform(
        edge.ll, sh.union_all([sh.from_wkb(lot(i)["private"]) for i in ids])
    )
    label = "Benewah"
    save(W / "jobs", {label: b.n.row(label, area)})
    c.west.metadata()
    c.native()


def blocks(k, v):
    from itertools import combinations

    base = set(k.split("+"))
    ids = v["groups"]
    shapes = read(
        W / (v["county"] + "-" + k if k.startswith("RP") else "geometry-" + k)
    )
    geom = {i: sh.geometry.shape(x) for i, x in shapes.items()}
    links = {
        i: {
            "neighbours": [
                {
                    "lot": j,
                    "county": v["county"],
                    "edge_m": g.boundary.intersection(geom[j].boundary).length,
                }
                for j in ids[i]
                if i != j
            ],
            "county": v["county"],
        }
        for i, g in geom.items()
    }
    for n in range(1, 6):
        for combo in combinations(sorted(ids), n):
            if (
                base.intersection(combo)
                and set(combo) <= set(ids[combo[0]])
                and f.connected(combo, links)
            ):
                yield combo


def plan():
    archive = read(ROOT / "data/snowrecon_us_blocks_ut_nv_id/layouts.json")
    layouts = {}
    shapes = {}
    layers = {}
    for k, v in {**read(D / "idaho.json"), **read(D / "wa.json")}.items():
        if not any(v.get("groups", {}).values()):
            continue
        for ids in blocks(k, v):
            key = "+".join(ids)
            for i in ids:
                layers[i] = lot(i)["sources"]
            area = sh.union_all([sh.from_wkb(lot(i)["private"]) for i in ids])
            parts = [p for p in sh.get_parts(area) if p.area]
            private = max(parts, key=lambda p: p.area) if parts else None
            geo = transform(edge.ll, private) if private else None
            fit = f.fit(geo) if geo else None
            land = (
                gate.EXCLUDED
                if any(v["screen"][i]["land"] == gate.EXCLUDED for i in ids)
                else "unresolved"
            )
            r = layouts[key] = {
                "parent": k,
                "fit": fit,
                "land": land,
                "private_m2": area.area,
                "detached_m2": area.area - private.area if private else 0,
            }
            if geo:
                shapes[key] = sh.geometry.mapping(geo)
            if land == gate.EXCLUDED:
                r["status"] = land
            elif not geo or any(
                max(x["width_m"], x["depth_m"]) > 5
                for i in ids
                for x in layers[i].values()
            ):
                r["status"] = "boundary review"
            elif fit["status"] != "qualified":
                r["status"] = fit["status"]
            elif len(parts) > 1 and not all(
                sh.from_wkb(lot(i)["private"]).intersection(private).area for i in ids
            ):
                r["status"] = "disconnected after clipping"
            elif key in archive and str(fit["floor_m"]) in archive[key]["fits"]:
                x = archive[key]["fits"][str(fit["floor_m"])]
                r.update(
                    source="#430",
                    terrain=x,
                    status=gate.decision(
                        f.inputs(x),
                        fit,
                        native_verified=True,
                        lots=[layers[i] for i in ids],
                        cat_clear=x["cat_clear"],
                        descent_clear=x["return_clear"],
                        land=land,
                    ),
                )
            elif not k.startswith("RP") and set(ids) <= set(k.split("+")):
                r.update(status="original footprint subset", source="#613")
            else:
                r.update(
                    status="queued",
                    grid="Benewah" if k.startswith("RP") else "WA" + str(v["rank"]),
                )
    save(W / "plans", layouts)
    save(W / "footprints", shapes)
    save(D / "layers.json", layers)
    print(Counter(r.get("grid", r["status"]) for r in layouts.values()))


def wag():
    shapes = read(W / "footprints")
    groups = defaultdict(list)
    for k, r in read(W / "plans").items():
        if r.get("grid", "").startswith("WA"):
            groups[r["grid"]].append(sh.geometry.shape(shapes[k]))
    save(W / "jobs", {i: b.n.row(i, sh.union_all(gs)) for i, gs in groups.items()})
    c.west.metadata()
    c.native()


def measure(prefix=""):
    import hashlib
    import tempfile

    import numpy as np
    from affine import Affine

    shapes = read(W / "footprints")
    layouts = read(W / "plans")
    for label in sorted({r["grid"] for r in layouts.values() if "grid" in r}):
        if not label.startswith(prefix):
            continue
        if all(
            (W / (k + ".result")).exists()
            for k, r in layouts.items()
            if r.get("grid") == label
        ):
            continue
        d = W / label
        if not (d / "block.info").exists():
            raise FileNotFoundError(d / "block.info")
        info = read(d / "block.info")
        z, t = c.a.m.raster(d)
        assert hashlib.sha256(z.tobytes()).hexdigest() == info["sha256"]
        checks = (
            read(W / (label + ".identity"))
            if (W / (label + ".identity")).exists()
            else []
        )
        assert all(x["different"] == 0 and x["resolution_m"] == 1 for x in checks)
        cases = {
            k: sh.geometry.shape(shapes[k])
            for k, r in layouts.items()
            if r.get("grid") == label
        }
        area = sh.union_all(list(cases.values()))
        roads = b.n.roads(area, area.centroid.x)
        if roads is None:
            with tempfile.TemporaryDirectory(dir=W) as folder:
                for code, (_, q) in b.n.county_shapes().items():
                    if not q.intersects(area.envelope.buffer(0.025)):
                        continue
                    file = f"tl_2025_{code}_roads.zip"
                    dst = c.Path(folder) / file
                    if (b.n.w.CACHE / file).exists():
                        dst.symlink_to(b.n.w.CACHE / file)
                    else:
                        r = b.rb.checked(
                            "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + file,
                            timeout=45,
                        )
                        r.raise_for_status()
                        dst.write_bytes(r.content)
                with patch.object(b.n.w, "CACHE", c.Path(folder)):
                    roads = b.n.roads(area, area.centroid.x)
        assert roads is not None
        for k, g in cases.items():
            dest = W / (k + ".result")
            if dest.exists():
                continue
            epsg, p, _ = gate.rt.project(b.n.row(k, g))
            assert epsg == info["epsg"]
            x, y, X, Y = p.buffer(55).bounds
            i = max(0, int((t.f - Y) // 3) * 3)
            j = max(0, int((x - t.c) // 3) * 3)
            sub = z[
                i : int(np.ceil((t.f - y) / 3)) * 3, j : int(np.ceil((X - t.c) / 3)) * 3
            ]
            q = c.a.m.nw.measure(d, k, g, sub, t * Affine.translation(j, i), roads)
            assert q["fit"]["floor_m"] == layouts[k]["fit"]["floor_m"]
            assert q["missing"] or checks
            print(k, q["missing"], q.get("return_m"), flush=True)
            save(dest, q)


def fallback():
    geo = read(W / "state")
    led = read(f.D / "adjacency.json")
    wa = read(D / "wa.json")
    lots = {}
    for k, v in wa.items():
        if v["status"] == "checked":
            continue
        for i in k.split("+"):
            r = geo[i]
            a = r["properties"]
            imp = a["VALUE_BLDG"]
            val = a["VALUE_LAND"]
            flags = {
                "improved": improved(imp),
                "high_value": imp + val >= 1e6 if None not in (val, imp) else None,
                "recorded_class": "unknown",
                "public": None,
            }
            lots[i] = (sh.make_valid(sh.geometry.shape(r["geometry"])), (), flags)
    screens = screen("WA", lots, set())
    for k, v in wa.items():
        if v["status"] == "checked":
            continue
        v.update(
            screen={i: screens[i] for i in k.split("+")},
            state_only={i: led[i]["neighbours"] for i in k.split("+")},
        )
    save(D / "wa.json", wa)


def publish():
    layouts = read(W / "plans")
    shapes = read(W / "footprints")
    layers = read(D / "layers.json")
    travel = prev.travel({k: sh.geometry.shape(g) for k, g in shapes.items()})
    audit = f.audit()
    grids = {}
    for k, r in layouts.items():
        r["travel"] = travel[k] if k in travel else audit[k]["travel"]
        if r["status"] != "queued":
            continue
        label = r["grid"]
        grids[label] = {
            "info": read(W / (label + ".info")),
            "identity": read(W / (label + ".identity")),
        }
        x = read(W / (k + ".result"))
        r["terrain"] = x
        r["status"] = "pending_lidar"
        if x["missing"]:
            continue
        x.update(
            cat_clear=x["routes"]["cat"]["clear"],
            return_clear=x["routes"]["return"]["clear"],
        )
        r["status"] = gate.decision(
            f.inputs(x),
            r["fit"],
            native_verified=True,
            lots=[layers[i] for i in k.split("+")],
            cat_clear=x["cat_clear"],
            descent_clear=x["return_clear"],
            land=r["land"],
        )
    idaho = read(D / "idaho.json")
    wa = read(D / "wa.json")
    state = read(W / "state")
    for k, v in wa.items():
        for i, flags in v["screen"].items():
            if i not in state:
                continue
            a = state[i]["properties"]
            imp, val = a["VALUE_BLDG"], a["VALUE_LAND"]
            if flags["high_value"] is None and None not in (imp, val):
                flags["high_value"] = imp + val >= 1e6
            if flags["improved"] is None:
                flags["improved"] = improved(imp)
    save(D / "wa.json", wa)
    sites = {}
    for k, v in {**idaho, **wa}.items():
        group = v.get("groups", {})
        ids = k.split("+")
        known = all(group.get(i) for i in ids)
        mixed = known and not set(ids) <= set(group[ids[0]])
        result = (
            "multi_owner_assemblage"
            if mixed
            else "same record"
            if known
            else "unverified"
        )
        outcomes = Counter(x["status"] for x in layouts.values() if x["parent"] == k)
        sites[k] = {
            "county": v["county"],
            "rank": v.get("rank") if k in wa else (113 if k == BON else None),
            "record": result,
            "ledger": v.get("status", "checked"),
            "travel": v["travel"] if k in wa else audit[k]["travel"],
            "checks": v["screen"],
            "outcomes": outcomes,
        }
    assert sites[BON]["record"] == "multi_owner_assemblage"
    prior = read(ROOT / "data/snowrecon_us_blocks_ut_nv_id/layouts.json")
    sites[BON]["comparison"] = prior[BON]["fits"]["1346.1471695281373"]
    # Compare only independent same-record alternatives, keeping smaller blocks on ties.
    viable = {
        k: r["terrain"]
        for k, r in layouts.items()
        if r["parent"] == BON and r["status"] == "near"
    }
    sites[BON]["best"] = max(
        viable, key=lambda k: (viable[k]["return_m"], viable[k]["days"], -k.count("+"))
    )
    controls = read(f.D / "summary.json")["controls"]
    controls.insert(
        3,
        {
            "label": "Weber 220060005",
            "lots": ["220060005"],
            "land": gate.EXCLUDED,
            "source": "069d64d9/data/ut85/README.md",
        },
    )
    log = [int(x) for p in (W / "ctrl/disk", W / "disk") for x in p.read_text().split()]
    total = int((W / "bytes").read_text()) + read(D / "calibration.json")["meter"]
    assert min(log) >= 6 * 2**30 and total <= 2**31
    save(D / "layouts.json", layouts)
    save(D / "sites.json", sites)
    save(
        D / "summary.json",
        {
            "sha256": c.SHA,
            "operating_sources": read(W / "pins"),
            "grids": grids,
            "bytes": total,
            "free_bytes": log,
            "controls": controls,
            "outcomes": Counter(x["status"] for x in layouts.values()),
        },
    )
    print(total, min(log), Counter(x["status"] for x in layouts.values()))


if __name__ == "__main__":
    import sys

    D.mkdir(exist_ok=True)
    setup()
    actions = {
        fn.__name__: fn
        for fn in (
            controls,
            m.footprints,
            idaho,
            idclip,
            wa,
            statewide,
            waclip,
            fallback,
            plan,
            grid,
            wag,
            measure,
            publish,
        )
    }
    for op in sys.argv[1:]:
        actions[op]()
