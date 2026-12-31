"""Follow-up using the pinned SEARCH-GATE-2 archive, without reranking."""

import sys, json, gzip, requests
from urllib.parse import urlparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import snowrecon_regate74 as r
from snowrecon_regate74 import (
    a,
    gate,
    edge,
    n,
    rb,
    read,
    save,
    transform,
    sh,
    np,
    Affine,
)

W = edge.ROOT / ".west/wy74"
OUT = r.OUT.parent / "snowrecon_us_gate2_private"
DOC = r.DOC.parent / "gate2-private"


def init():
    r.W = W
    r.init()
    n.LIMIT = 2**31
    for d in (OUT, DOC, W / "checks"):
        d.mkdir(exist_ok=True)


def paths():
    with gzip.open(r.OUT / "paths.jsonl.gz") as f:
        for raw in f:
            v = json.loads(raw)
            if not v.get("prior"):
                yield v


def feature(v):
    x, y = map(int, v["id"].split(".")[0].split("_"))
    t = Affine(10, 0, x * 12000 - 3000, 0, -10, (y + 1) * 12000 + 3000)
    line = sh.LineString(
        gate.rt.coords(t, np.asarray(v.pop("line")), (1800, 1800))
    ).simplify(0)
    return dict(
        type="Feature",
        properties=v,
        geometry=sh.geometry.mapping(transform(edge.ll, line)),
    )


def check(f):
    r.lot_check(f)


def query(fs):
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(check, fs))


def wy():
    from itertools import islice

    fs = [feature(v) for v in islice((p for p in paths() if p["state"] == "WY"), 40)]
    save(W / "wy", fs)
    query(fs)


from functools import lru_cache


@lru_cache(None)
def forest(st):
    file = edge.mt.CACHE / (
        "bigbelt-seam/mt.zip" if st == "MT" else "wy-ranch/PADUS4_0_State_WY_GDB.zip"
    )
    _, _, g, c = edge.pyogrio.raw.read(
        f"/vsizip/{file}/PADUS4_0_State{st}.gdb",
        layer=f"PADUS4_0Fee_State_{st}",
        columns=["Mang_Name"],
    )
    return sh.STRtree(sh.get_parts(sh.from_wkb(g[c[0] == "USFS"])))


def rank():
    prior = set(read(r.DOC / "results.json")["land"]) | {
        f["properties"]["id"] for f in read(W / "wy")
    }
    places = {st: [] for st in a.STATES}
    for v in paths():
        x, y = map(int, v["id"].split(".")[0].split("_"))
        i = v["line"][-1]
        places[v["state"]].append(
            (
                v["id"],
                x * 12000 - 2995 + 10 * (i % 1800),
                y * 12000 + 14995 - 10 * (i // 1800),
            )
        )
    chosen = set()
    for st, rows in places.items():
        xy = np.array([p[1:] for p in rows])
        pts = sh.points(xy)
        _, public = a.surfaces(st)
        sh.prepare(public.geometries)
        ix, j = public.query(pts)
        on = set(ix[sh.covers(public.geometries[j], pts[ix])])
        print(st, len(on), flush=True)
        tree = forest(st)
        eligible = [
            i for i in range(len(rows)) if i not in on and rows[i][0] not in prior
        ]
        selected = {}
        for i in eligible:
            k, x, y = rows[i]
            gap = pts[i].distance(tree.geometries[tree.nearest(pts[i])])
            cell = (x // 1000, y // 1000)
            if gap <= 1000 and cell not in selected:
                chosen.add(k)
                selected[cell] = dict(id=k, base_usfs_m=gap)
        save(W / (st + "-queue"), list(selected.values()))
        print(st, len(eligible), len(selected), flush=True)
    save(W / "pool", [feature(v) for v in paths() if v["id"] in chosen])


def extra():
    fs = read(W / "pool")
    for st in ["WY", "MT"]:
        query(
            [v for v in fs if v["properties"]["state"] == st][
                : (17 if st == "WY" else 35)
            ]
        )


def seeds():
    assert len(list((W / "checks").iterdir())) == 138
    for st in a.STATES:
        roots = {}
        for f in (W / "checks").iterdir():
            d = read(f)
            if d["st"] == st:
                for i, p in d["parcels"].items():
                    if "geometry" in p:
                        roots[i] = dict(original=p["geometry"])
        save(W / (st + ".roots"), list(roots))
        save(W / (st + ".geo"), roots)


def rings():
    with patch.object(a, "seeds", lambda st: list(read(W / (st + ".geo")))):
        a.ring()


def expand():
    for st in a.STATES:
        g = read(W / (st + ".geo"))
        for i in list(g):
            for j, d in read(W / (st + ".work") / (i + ".ring")).items():
                if d["reason"] == "same block":
                    g.setdefault(j, dict(original=d["shape"]))
        print(st, len(g), flush=True)
        save(W / (st + ".geo"), g)


def extensions():
    # Check every possible third lot reachable via an eligible first neighbour.
    for st, rr in read(W / "rings").items():
        g = read(W / (st + ".geo"))
        for i, row in rr.items():
            if row["anchor"] or row["reason"] != "eligible":
                continue
            ring = read(W / (st + ".work") / (i + ".ring"))
            if not any(
                v["reason"] == "same block"
                and j in rr
                and rr[j]["anchor"]
                and rr[j]["reason"] == "eligible"
                for j, v in ring.items()
            ):
                continue
            for j, v in ring.items():
                if v["reason"] == "same block":
                    g.setdefault(j, dict(original=v["shape"]))
        save(W / (st + ".geo"), g)
        print(st, len(g), flush=True)


def boundary():
    tasks = []
    for st in ["WY", "MT"]:
        g = read(W / (st + ".geo"))
        inv = {}
        tree = forest(st)
        for i, row in g.items():
            lot = sh.from_wkb(row["original"])
            p, pad = a.private(st, lot)
            row["private"] = p.wkb_hex
            gap = lot.distance(tree.geometries[tree.nearest(lot)])
            inv[i] = dict(pad=pad, raw_gap_m=gap)
            if p.is_empty or not a.m.permitted({"pad": pad}):
                inv[i]["reason"] = "PAD-US overlap"
            elif gap > 5:
                inv[i]["reason"] = "USFS gap"
            else:
                tasks.append((st, i))
            print(st, i, gap, pad["width_m"], inv[i].get("reason", "check"), flush=True)
        save(W / (st + "-inventory.json"), inv)
        save(W / (st + ".geo"), g)

    def one(task):
        try:
            a.layer_check(task)
        except requests.HTTPError as ex:
            save(
                W / (task[1] + ".error"),
                dict(
                    status=ex.response.status_code,
                    host=urlparse(ex.response.url).hostname,
                ),
            )
            print("hold", task, ex.response.status_code, flush=True)

    with patch.object(a, "OUT", W), ThreadPoolExecutor(3) as pool:
        list(pool.map(one, tasks))


def evidence():
    routes = (
        read(W / "wy")
        + [
            f
            for f in read(W / "pool")
            if (W / "checks" / f["properties"]["id"]).exists()
        ]
        + read(W / "remaining")
    )
    out = {}
    for j, f in enumerate(routes):
        v = f["properties"]
        st = v["state"]
        k = v["id"]
        d = read(W / "checks" / k)
        line = transform(edge.xy, sh.geometry.shape(f["geometry"]))
        for p in d["parcels"].values():
            p.pop("geometry", None)
        pub = a.clip(a.surfaces(st)[1], line)
        managed = a.clip(forest(st), line)
        base = sh.Point(line.coords[-1])
        tree = forest(st)
        d.update(
            public_m=line.intersection(pub).length,
            usfs_m=line.intersection(managed).length,
            outside_m=line.difference(pub).length,
            base_gap_m=base.distance(tree.geometries[tree.nearest(base)]),
            wy_rank=j + 1 if j < 40 else None,
        )
        d["anchors"] = [
            i for i, p in d["parcels"].items() if p["reason"] == "candidate"
        ]
        d["reason"] = (
            "public corridor"
            if not d["outside_m"]
            else "private check" if d["anchors"] else "no verified private anchor"
        )
        out[k] = d
    print(
        Counter(d["reason"] for d in list(out.values())[:40]),
        Counter(d["reason"] for d in out.values()),
    )
    save(DOC / "paths.geojson", dict(type="FeatureCollection", features=routes))
    save(OUT / "land.json", out)


def remaining():
    _, public = a.surfaces("WY")
    sh.prepare(public.geometries)
    rest = []
    clustered = {x["id"] for x in read(W / "WY-queue")}
    for v in paths():
        if v["state"] != "WY":
            continue
        i = v["line"][-1]
        x, y = map(int, v["id"].split(".")[0].split("_"))
        p = sh.Point(
            x * 12000 - 2995 + 10 * (i % 1800), y * 12000 + 14995 - 10 * (i // 1800)
        )
        if (
            not sh.covers(public.geometries[public.query(p)], p).any()
            and v["id"] not in clustered
        ):
            rest.append(feature(v))
    save(W / "remaining", rest)
    query(rest)


def select():
    layouts = {}
    jobs = {}
    table = {}
    previous = read(r.DOC / "results.json")["layouts"]
    for st in ["WY", "MT"]:
        graph = {}
        polys = {}
        rings = table[st] = {}
        tree = forest(st)
        roots = set(read(W / (st + ".roots")))
        for i, v in read(W / (st + "-inventory.json")).items():
            ring = read(W / (st + ".work") / (i + ".ring"))
            for q in ring.values():
                q.pop("shape", None)
                q["boundary"] = q.pop("contact")
            row = rings[i] = dict(
                **v, pid=ring[i]["pid"], neighbours=ring, anchor=i in roots
            )
            if "reason" in v:
                continue
            if not (W / (st + ".work") / (i + ".land")).exists():
                row["reason"] = "pending agency check"
                row["error"] = read(W / (i + ".error"))
                continue
            d = a.land(st, i)
            p = sh.from_wkb(d["private"])
            row.update(sources=d["sources"], sma_gap_m=d["sma_forest_m"])
            if not a.m.permitted(d["sources"]) or p.is_empty:
                row["reason"] = "overlap wider or deeper than 5 m"
                continue
            gap = p.distance(tree.geometries[tree.nearest(p)])
            row["pad_gap_m"] = gap
            if gap > 5 or d["sma_forest_m"] is None or d["sma_forest_m"] > 5:
                row["reason"] = "no USFS edge on both sources"
                continue
            row["reason"] = "eligible"
            polys[i] = p
            graph[i] = {j for j, z in ring.items() if z["reason"] == "same block"}
        for adjacent in graph.values():
            adjacent.intersection_update(graph)
        for group in gate.same_owner(
            graph, dict.fromkeys(graph, 1), roots.intersection(graph)
        ):
            if len(group) > 3:
                continue
            ids = sorted(rings[i]["pid"] for i in group)
            key = edge.bid(st, ids)
            p = sh.union_all([polys[i] for i in group])
            fragments = []
            if p.geom_type == "MultiPolygon":
                largest = max(p.geoms, key=lambda x: x.area)
                if all(largest.intersection(polys[i]).area > 0 for i in group):
                    fragments = [
                        dict(area_m2=x.area, gap_m=x.distance(largest))
                        for x in p.geoms
                        if not x.equals(largest)
                    ]
                    p = largest
            geo = transform(edge.ll, p)
            f = gate.site_fit(geo)
            row = layouts[key] = dict(
                state=st,
                lots=ids,
                objects=group,
                fragments=fragments,
                fit=f,
                claim=False,
                promote=False,
            )
            if key in previous:
                row.update(reason="measured or screened in #567", citation=key)
            elif p.geom_type != "Polygon":
                row.update(
                    reason="disconnected after clip",
                    parts=len(p.geoms),
                    gap_m=min(
                        x.distance(y)
                        for j, x in enumerate(p.geoms)
                        for y in list(p.geoms)[j + 1 :]
                    ),
                )
            elif f["status"] == "no_R0_floor":
                row.update(reason=f["status"])
            else:
                jobs[key] = n.row(key, geo)
                row.update(reason="pending_lidar")
            print(
                key,
                ids,
                row["reason"],
                f["n"],
                f["r2"],
                round(p.area / 1e6, 2),
                flush=True,
            )
    save(W / "rings", table)
    save(W / "layouts", layouts)
    save(W / "jobs", jobs)
    print("jobs", len(jobs), flush=True)


def travel():
    items = []
    for st in a.STATES:
        for i, row in read(W / (st + ".geo")).items():
            p = sh.from_wkb(row["original"])
            items.append(
                [st + i, None, None, sh.geometry.mapping(transform(edge.ll, p))]
            )
    for k, v in read(W / "layouts").items():
        p = sh.union_all(
            [sh.from_wkb(a.land(v["state"], i)["private"]) for i in v["objects"]]
        )
        if v["fragments"]:
            p = max(p.geoms, key=lambda g: g.area)
        items.append([k, None, None, sh.geometry.mapping(transform(edge.ll, p))])
    d = n.access.build(
        a.Path.home() / ".cache/snowrecon/story/access", [("audit", items)]
    )
    save(W / "travel", {i: n.travel(d, i) for i, *_ in items})


def screen():
    import csv, io
    import snowrecon_us72 as cats
    import snowrecon_mt59_screen as cad
    from snowrecon_dd_mt import classify

    ids = sorted({i for v in read(W / "layouts").values() for i in v["lots"]})
    ref = cats.operating()
    url = cats.ut.IRS.replace("_ut.", "_mt.")
    response = rb.checked(url, timeout=60)
    response.raise_for_status()
    records = list(csv.DictReader(io.StringIO(response.content.decode("latin1"))))
    names = [
        (cad.normalize(v["NAME"]), cats.postal(v), cats.category(v, ref))
        for v in records
    ]
    maps = next((a.Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    areas = [
        transform(edge.xy, sh.make_valid(sh.geometry.shape(f["geometry"])))
        for f in read(maps)["features"]
        if f["geometry"] and f["properties"]["status"] == "operating"
    ]
    tree = sh.STRtree(areas)
    table = {}
    for f in a.post(
        "MT",
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        f="geojson",
        outFields=cad.fields + ",Subdivision",
        outSR=4326,
    )["features"]:
        v = f["properties"]
        who, addr = cad.identity(v)
        if addr:
            addr = (addr[0], *addr[1].split(), addr[2], addr[3])
        hits = sorted(
            {
                kind
                for name, street, kind in names
                if (who and name == who) or (addr and addr == street)
            }
        )
        p = transform(edge.xy, sh.make_valid(sh.geometry.shape(f["geometry"])))
        table[v["PARCELID"]] = dict(
            recorded_class=classify(v["OwnerName"] or ""),
            subdivision=bool(v["Subdivision"]),
            irs_categories=hits,
            operating_name=who in ref,
            mapped_gap_m=p.distance(areas[tree.nearest(p)]),
        )
    assert sorted(table) == ids
    save(W / "screen", dict(extract=url, count=len(names), maps=maps.stem, lots=table))


def backup():
    import snowrecon_lidar_ept_path as lidar

    for k, job in read(W / "jobs").items():
        grid = read(W / (k + ".info"))
        if not grid["missing"]:
            continue
        box = ",".join(map(str, sh.geometry.shape(job["geometry"]).bounds))
        source = {}
        for kind, url, params in [
            (
                "tnm",
                lidar.TNM,
                dict(
                    bbox=box,
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    max=500,
                    outputFormat="JSON",
                ),
            ),
            (
                "state",
                lidar.MT + "/query",
                dict(
                    f="json",
                    geometry=box,
                    geometryType="esriGeometryEnvelope",
                    inSR=4326,
                    spatialRel="esriSpatialRelIntersects",
                    outFields="ProjectName,CollectionStatus",
                    returnGeometry="false",
                    where="1=1",
                ),
            ),
        ]:
            resp = rb.checked(url, params=params, timeout=60)
            row = source[kind] = dict(url=url, status=resp.status_code)
            if resp.ok:
                raw = resp.json()
                if kind == "tnm":
                    row["products"] = [x["downloadURL"] for x in raw["items"]]
                elif "features" in raw:
                    row["projects"] = [
                        v["attributes"]["ProjectName"] for v in raw["features"]
                    ]
                else:
                    row["error"] = raw.get("error", {}).get("code")
        save(W / (k + ".backup"), source)
        print(k, source, flush=True)


def history(layouts):
    prior_id = "FSE-13-MT-40F05849CEF88824"
    prior = read(r.DOC.parent / "fs-edge/mt-corners" / (prior_id + ".json"))
    flags = read(W / "flags")
    cad = read(W / "match")
    audit = read(W / "screen")
    for i, row in audit["lots"].items():
        row.update(flags[i], cadastral=cad["lots"][i])
        row["status"] = gate.land_status(
            inside=row["cadastral"]["inside"],
            near=row["mapped_gap_m"] <= 5
            or row["operating_name"]
            or row["cadastral"]["match"] != "no_match",
            irs_category=(
                "ski_or_club" if "ski_or_club" in row["irs_categories"] else None
            ),
        )
    for key, v in layouts.items():
        lots = v["lots"]
        statuses = [audit["lots"][i]["status"] for i in lots]
        v["rule10"] = (
            gate.EXCLUDED if gate.EXCLUDED in statuses else "affiliation unresolved"
        )
        if v["rule10"] == gate.EXCLUDED:
            v["reason"] = gate.EXCLUDED
        if "attempt" in v:
            v["backup"] = read(W / (key + ".backup"))
        prior_row = prior["layouts"].get("+".join(lots))
        if prior_row and "lidar" in v:
            l = v["lidar"]
            v["comparison"] = dict(
                id=prior_id,
                prior_floor_m=prior["floor_m"],
                prior_return_m=prior_row["return_m"],
                prior_vertical_m=prior_row["vertical_m"],
                delta_return_m=l["return_m"] - prior_row["return_m"],
                delta_vertical_m=l["vertical_m"] - prior_row["vertical_m"],
                parent_return_m=prior["published_return_m"],
            )
            v["diligence"] = dict(
                recorded_class=sorted(
                    {audit["lots"][i]["recorded_class"] for i in lots}
                ),
                easement_pct=prior_row["easement_pct"],
                deed="unknown",
                exchange="unknown",
                legal_access="unknown",
                winter_road="unknown",
                sale="unknown",
            )
    return audit


def publish():
    rings = read(W / "rings")
    layouts = read(W / "layouts")
    access = read(W / "travel")
    land = read(OUT / "land.json")
    for st, records in rings.items():
        for i, v in records.items():
            v["getting_there_km"] = access[st + i]
            for j, adj in v["neighbours"].items():
                if adj["reason"] == "same block":
                    adj["review"] = (
                        records[j]["reason"] if j in records else "beyond checked ring"
                    )
    for k, v in layouts.items():
        v["getting_there_km"] = access[k]
        if v["reason"] != "pending_lidar":
            continue
        if not (W / k / "result").exists():
            v["attempt"] = read(W / (k + ".info"))
            continue
        v.update(read(W / k / "result"))
        l = v["lidar"]
        v["reason"] = (
            "floor_near_miss"
            if v["fit"]["status"] == "floor_near_miss"
            else l["assessment"]
        )
        assert v["reason"] in (
            "floor_near_miss",
            "fail",
            "discretion",
            "steep terrain review",
        )
        v["rule10"] = "unresolved · no promotion"
    audit = history(layouts)
    rb.disk()
    free = list(map(int, (W / "disk").read_text().split()))
    meter = int((W / "bytes").read_text())
    assert min(free) >= 5 * 2**30 and meter <= 2**31
    save(
        OUT / "audit.json",
        dict(
            module="4b4a85e5bd7bef01148417313d1a97dce9e0ba1e",
            source="0661c359d2eba1c433f9b08accd72b1be623e0b6",
            parcels=a.URL,
            sma=a.m.top.SMA,
            state=a.b.STATE,
            free_bytes=free,
            transfer=meter,
            claims=[],
            leads=[],
        ),
    )
    save(
        DOC / "report.json",
        dict(
            screen=audit,
            rings=rings,
            land=land,
            layouts=layouts,
            transfer=meter,
            free=min(free),
        ),
    )
    print(Counter(v["reason"] for v in layouts.values()), meter, min(free))


def acquire():
    a.acquire()


def measure():
    def evaluate(d, key, p, z, t, roads):
        assert roads is not None
        row = a.m.nw.measure(d, key, p, z, t, roads)
        print(
            key,
            row.get("status"),
            row.get("assessment"),
            row.get("vertical_m"),
            row.get("return_m"),
            flush=True,
        )
        return row

    def complete(path):
        jobs = read(path)
        if path != W / "jobs":
            return jobs
        return {
            k: v
            for k, v in jobs.items()
            if (W / (k + ".info")).exists() and not read(W / (k + ".info"))["missing"]
        }

    with patch.object(a.m, "evaluate", evaluate), patch.object(a, "read", complete):
        a.measure()


if __name__ == "__mp_main__":
    rb.W = a.b.W = a.e.WORK = W
    n.LIMIT = 2**31
if __name__ == "__main__":
    init()
    actions = {
        f.__name__: f
        for f in (
            wy,
            rank,
            extra,
            remaining,
            evidence,
            seeds,
            rings,
            expand,
            boundary,
            select,
            extensions,
            travel,
            acquire,
            measure,
            a.cad,
            screen,
            backup,
            publish,
        )
    }
    for cmd in sys.argv[1:]:
        actions[cmd]()
