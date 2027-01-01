"""Geometric evidence. AMX is a separate historical crossing layer, never a current title."""

from snowrecon_hok_b71_r5 import *
import requests, hashlib
import snowrecon_honshu_amx as amx
from pmtiles.reader import Reader
from snowrecon_hok_b71_r5_sources import D as docs5


def restore():
    for key, pin in read(CENSUS)["sources"].items():
        if not key.startswith(("A12-", "A13-")):
            continue
        p = D5 / key
        if not p.exists():
            old.guard()
            with requests.get(pin["url"], stream=True, timeout=80) as res:
                res.raise_for_status()
                with p.open("wb") as f:
                    for chunk in res.iter_content(1024**2):
                        old.guard()
                        f.write(chunk)
        assert m.digest(p) == pin["sha256"]
        print(key, p.stat().st_size, flush=True)


@lru_cache(120)
def read5(offset, size):
    assert size < 16 * 1024**2
    for n in range(2):
        old.guard()
        try:
            with requests.get(
                amx.URL,
                headers={"Range": f"bytes={offset}-{offset+size-1}", "Accept-Encoding": "identity"},
                stream=True,
                timeout=30,
            ) as r:
                if r.status_code in (401, 403):
                    raise PermissionError(amx.URL)
                assert r.status_code == 206 and r.headers["Content-Range"].startswith(
                    f"bytes {offset}-{offset+size-1}/"
                )
                data = r.raw.read(size + 1)
                assert len(data) == size
                return data
        except requests.RequestException:
            if n:
                raise


def historic():
    group = read(T / "routed")[:3]
    q = sh.union_all([local(shape5(x)).union(access5(x)) for x in group]).buffer(8)
    parcels = amx.Parcels()
    reader = Reader(read5)
    w, s, e, n = geo(q).bounds
    i, j = core.tile_xy(n, w, 14)
    a, b = core.tile_xy(s, e, 14)
    with patch.object(amx, "ALLOW_RANGES", True), patch.object(amx, "reader", lambda: reader):
        for x in range(int(i), int(a) + 1):
            for y in range(int(j), int(b) + 1):
                parcels.load((x, y))
        raw = {}
        for key in list(parcels.parts):
            if any(p.intersects(geo(q)) for p in parcels.parts[key].values()):
                raw[key] = parcels.finish(key)
        print("AMX", len(raw), len(parcels.used), flush=True)
        save("historic", raw)
        dump(T / "amxpins", {f"{i}/{j}": m.digest(amx.mvt(i, j)) for i, j in sorted(parcels.used)})


def layers5():
    zone = sh.union_all([box5(x, 2000) for x in read(T / "routed")[:3]]).envelope
    sh.prepare(zone)
    A = D5
    for k in (
        "hoan",
        "kokuyu",
        "A45",
        "private_plan",
        "agriculture",
        "farmland",
        "A09",
        "A29",
        "A3325",
        "A30a5",
    ):
        if (T / k).exists():
            continue
        if k in ("hoan", "kokuyu", "private_plan"):
            parts = prior.load_kind(A / "A13-15_01_GML.zip", k, zone, simplify=False, windowed=True)
        elif k in ("agriculture", "farmland"):
            parts = list(
                vector(A / "A12-15_01_GML.zip", zone, "05.shp" if k == "agriculture" else "06.shp")
            )
        else:
            parts = list(
                (vector if k == "A45" else prior.layer)(
                    prior.D / ("A45shp.zip" if k == "A45" else k + ".zip"),
                    zone,
                    code="SectionofUnit" if k == "A45" else None,
                )
            )
        # Divide very large polygons into non-overlapping spatial index pieces.
        small = []
        for g in parts:
            if sh.get_num_coordinates(g) < 1000:
                small.append(g)
                continue
            x, y, u, v = g.bounds
            for a in np.arange(math.floor(x * 20), math.ceil(u * 20)):
                for b in np.arange(math.floor(y * 20), math.ceil(v * 20)):
                    q = sh.clip_by_rect(g, a / 20, b / 20, (a + 1) / 20, (b + 1) / 20)
                    if not q.is_empty:
                        small.append(q if q.is_valid else q.buffer(0))
        save(k, small)
        print(k, len(small), flush=True)


def holdout():
    c = read(C4)
    deferred = read(LEDGER4)["deferred"]
    assert len(deferred) == 2024
    return set(scope5["held"]) | {c["ids"][i] for b in deferred for i in c["groups"][int(b)]}


def view5():
    dump(
        T / "triples",
        [
            dict(base=list(local(sh.Point(x["point"])).coords[0]), z=x["trial"]["base"]["z"])
            for x in read(T / "routed")
        ],
    )
    h.views()


def parcels5():
    import csv, subprocess

    start5()
    data = read("docs/snowrecon_crb_station.json")["parcels"]
    census = read(CENSUS)["lots"]
    osm = load("local")
    roads = read(T / "roads5")
    streets = sh.STRtree([local(l) for _, t, l in osm if "highway" in t])
    gsi = sh.STRtree([g for k in roads["pins"] for g, kind in m.roads(k)])
    layers = {
        k: sh.STRtree(local(np.array(load(k), dtype=object)))
        for k in (
            "A3325",
            "A30a5",
            "hoan",
            "kokuyu",
            "A45",
            "private_plan",
            "agriculture",
            "farmland",
            "A09",
            "A29",
        )
    }
    layers["building"] = sh.STRtree(
        [
            local(sh.Polygon(l).buffer(0))
            for _, t, l in osm
            if l.is_ring and t.get("building") not in (None, "no")
        ]
    )
    ski = sh.STRtree([local(g) for name, g in resorts()])

    def overlap(g, k):
        tree = layers[k]
        return sh.union_all(sh.intersection(g, tree.geometries[tree.query(g)]))

    def area(g):
        return {k: overlap(g, k).area for k in layers}

    oldmap = load("historic")
    hist = {m.few.c.digest(g): (key, local(g)) for key, g in oldmap.items()}
    assert len(hist) == len(oldmap)
    plan = Path.home() / "snowrecon_private/b71_r5_plan.csv"
    subprocess.run(["git", "check-ignore", "-q", plan.name], check=True)
    plan.parent.mkdir(mode=0o700, exist_ok=True)
    rows = []
    reports = {}
    ban = holdout()
    for x in read(T / "routed")[:3]:
        sid = x["id"]
        site = local(shape5(x))
        lines = paths5(x)
        lines["cat"] = local(sh.LineString(read(T / ("haz-" + sid))["cat"]["path"]))
        route = lines["access"]
        assert circle().covers(geo(site.union(route)))
        supers = [y for y in parent["covers"] if set(x["lots"]) <= set(y["lots"])]
        possible = set.intersection(*(set(y["contacts"]) | set(y["lots"]) for y in supers))
        candidates = {}
        for i in sorted(possible):
            if i not in data:
                candidates[i] = dict(
                    parentOnly={y["id"]: y["contacts"][i] for y in supers},
                    blocks=census[i]["overlaps"],
                    kind=census[i]["stop"],
                )
                continue
            raw = sh.geometry.shape(data[i]["geometry"])
            assert m.few.c.digest(raw) == i
            g = local(raw)
            if g.distance(site) > 5:
                candidates[i] = dict(outsideM=g.distance(site))
                continue
            own = i in x["lots"]
            a = site.difference(g) if own else site
            roles = [n for n, l in lines.items() if g.intersects(l)]
            z = census[i].get("z", [])[:2]
            if not z and all(location5(k).exists() for k in tilekeys(raw)):
                src = source(raw, tilekeys(raw))
                raster, _, mask = r3.masked(raw, *src[:2], 3)
                if np.isfinite(raster[mask]).any():
                    z = [float(np.nanmin(raster[mask])), float(np.nanmax(raster[mask]))]
            inter = g.intersection(a)
            candidates[i] = dict(
                member=own,
                roles=roles,
                z=z or None,
                kind=census[i]["stop"] or "clearable",
                blocks=area(g),
                gap=g.distance(a),
                shared=g.boundary.intersection(a.boundary).length,
                overlap=inter.area,
                strip=bool(inter.area and inter.buffer(-2.5).is_empty),
                narrow=g.buffer(-2.5).is_empty,
                area=g.area,
                osmM=g.distance(streets.geometries[streets.nearest(g)]),
                publicM=g.distance(gsi.geometries[gsi.nearest(g)]),
                skiM=g.distance(ski.geometries[ski.nearest(g)]),
                geometry=data[i]["geometry"],
            )
        currentRoute = {}
        for i, v in data.items():
            raw = sh.geometry.shape(v["geometry"])
            if not geo(route).intersects(raw):
                continue
            assert m.few.c.digest(raw) == i and i not in ban
            g = local(raw)
            currentRoute[i] = dict(
                m=g.intersection(route).length,
                builtM2=overlap(g, "building").area,
                geometry=v["geometry"],
            )
        matched = {}
        current = set(x["lots"]) | set(currentRoute)
        for i in sorted(current):
            ref = data[i]["ref"]
            rows.append(
                [sid, i, "site 2026" if i in x["lots"] else "access 2026", ref["所在"], ref["地番"]]
            )
            g = local(sh.geometry.shape(data[i]["geometry"]))
            iou, k = max(
                (g.intersection(p).area / g.union(p).area, j)
                for j, (key, p) in hist.items()
                if g.intersects(p)
            )
            if iou <= 0.90:
                print("uncertain", i[:8], iou)
                continue
            matched[k] = dict(site=i, iou=iou)
        crossings = {}
        labels = set()
        pieces = []
        for j, (key, p) in sorted(hist.items()):
            if not p.intersects(route):
                continue
            pieces.append(p)
            crossings[j] = dict(
                m=p.intersection(route).length,
                builtM2=overlap(p, "building").area,
                numbered=amx.numbered(key),
                match=matched.get(j),
                geometry=sh.geometry.mapping(geo(p)),
            )
            if j not in matched and amx.numbered(key):
                if key[1:3] not in labels:
                    rows.append([sid, j, "2024 only", *key[1:3]])
                labels.add(key[1:3])
        assert not (set(crossings) | possible) & ban
        n = len(labels) + len(current)
        reports[sid] = dict(
            currentRoute=currentRoute,
            current=candidates,
            crossings=crossings,
            uncoveredM=route.difference(sh.union_all(pieces)).length,
            count=n,
            yen=n * 330,
            land=area(site),
            hazards={
                name: {
                    k: overlap(l, k).length if name != "base" else not overlap(l, k).is_empty
                    for k in ("A30a5", "A3325")
                }
                for name, l in lines.items()
            },
        )
        print(sid[:8], len(crossings), n, reports[sid]["land"], flush=True)
    with os.fdopen(os.open(plan, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), "w") as f:
        csv.writer(f).writerows(rows)
    dump(T / "parcel5", reports)
