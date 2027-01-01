"""Western MT/WY parcel follow-up of the SEARCH-GATE-2 archive."""

import os
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import snowrecon_gate2_private as b
from snowrecon_gate2_private import a, edge, gate, np, read, save, sh, transform
from snowrecon_id74 import inputs

W = Path(os.environ.get("SNOW_NEIGHBOUR_WORK", "/tmp/w79"))
DOC = b.DOC.parent / "west79"
SCOPE = {
    "MT": ["Lincoln", "Sanders", "Mineral", "Missoula", "Flathead"],
    "WY": ["Teton", "Lincoln"],
}


def controls():
    import snowrecon_id74 as c

    W.mkdir(exist_ok=True, parents=True)
    with (
        patch.object(c, "W", W),
        patch.object(c.m, "W", W),
        patch.object(c, "OUT", DOC),
        patch.object(c.cal, "W", W / "cal"),
    ):
        c.controls()


def init():
    cal = read(DOC / "calibration.json")
    assert cal["ranking"][-1]["land"] == gate.EXCLUDED
    assert cal["lidar"]["inputs"]["return_15_25_m"] == 482.558837890625
    assert cal["lidar"]["inputs"]["vert_above_floor_m"] == 804.4054647218741
    assert cal["corridor"]["fit"]["floor_m"] == 2236.420707153126
    b.W = W
    b.init()
    b.n.WORK = W
    DOC.mkdir(exist_ok=True)
    b.n.LIMIT = 2**31


def counties(st):
    with a.fiona.open("zip://" + str(edge.mt.CACHE / "tl_2025_us_county.zip")) as src:
        return {
            r.properties["NAME"]: transform(edge.xy, sh.geometry.shape(r.geometry))
            for r in src
            if r.properties["STATEFP"] == a.STATES[st]
            and r.properties["NAME"] in SCOPE[st]
        }


def pool():
    seen = (
        set(read(b.r.DOC / "results.json")["land"])
        | set(read(b.DOC / "report.json")["land"])
        | set(read(edge.ROOT / "data/snowrecon_us_park77/corridors.json"))
    )
    by = {st: [] for st in SCOPE}
    for rank, v in enumerate(b.paths(), 1):
        x, y = map(int, v["id"].split(".")[0].split("_"))
        i = v["line"][-1]
        by[v["state"]].append(
            (
                rank,
                v["id"],
                x * 12000 - 2995 + 10 * (i % 1800),
                y * 12000 + 14995 - 10 * (i // 1800),
            )
        )
    rows = []
    for st, items in by.items():
        cc = counties(st)
        assert set(cc) == set(SCOPE[st])
        xy = np.array([v[2:] for v in items])
        pts = sh.points(xy)
        _, pub = a.surfaces(st)
        forest = b.forest(st)
        sh.prepare(pub.geometries)
        for name, p in cc.items():
            ix = np.where(sh.contains_xy(p, *xy.T))[0]
            j, k = pub.query(pts[ix])
            public = set(ix[j[sh.covers(pub.geometries[k], pts[ix[j]])]])
            before = len(rows)
            for i in ix:
                rank, key, x, y = items[i]
                gap = pts[i].distance(forest.geometries[forest.nearest(pts[i])])
                status = (
                    "already checked"
                    if key in seen
                    else "PAD public bottom"
                    if i in public
                    else "beyond 1 km"
                    if gap > 1000
                    else "candidate"
                )
                rows.append(
                    {
                        "rank": rank,
                        "id": key,
                        "state": st,
                        "county": name,
                        "gap_m": gap,
                        "status": status,
                        "x": x,
                        "y": y,
                    }
                )
            print(
                st,
                name,
                len(ix),
                Counter(v["status"] for v in rows[before:]),
                flush=True,
            )
    rows.sort(key=lambda r: r["rank"])
    save(W / "pool", rows)


def prep():
    import gzip
    import json

    seen = {}
    for st in SCOPE:
        for row in read(a.OUT / (st + "-inventory.json")).values():
            if row["pid"]:
                seen[row["pid"]] = row.get("citation", "#551-era inholdings70")
        with gzip.open(
            b.r.DOC.parent / "fs-edge" / (st.lower() + ".ledger.json.gz")
        ) as f:
            for tile in json.load(f):
                for row in tile["parcels"]:
                    if row.get("pid"):
                        seen[row["pid"]] = "fs-edge/" + st.lower() + ".ledger.json.gz"
    for doc, file, pr in [
        (b.r.DOC, "results.json", "#567"),
        (b.DOC, "report.json", "#568"),
    ]:
        for item in read(doc / file)["land"].values():
            for row in item["parcels"].values():
                if row.get("pid"):
                    seen[row["pid"]] = pr
    save(W / "known", seen)
    rows = read(W / "pool")
    want = {
        v["id"]: v
        for v in rows
        if v["status"] == "candidate"
        or v["state"] == "WY"
        and v["status"] == "PAD public bottom"
    }
    todo = {}
    for v in b.paths():
        k = v["id"]
        if k not in want:
            continue
        f = b.feature(v)
        p = transform(edge.xy, sh.geometry.shape(f["geometry"]))
        f["properties"].update(want[k])
        if v["state"] == "WY":
            pub = a.clip(a.surfaces("WY")[1], p)
            length = p.difference(pub).length
            f["properties"].update(outside_pad_m=length)
            if length < p.length / 2:
                want[k].update(
                    status="public bottom and under half off PAD",
                    outside_pad_m=length,
                    length_m=p.length,
                )
                continue
        todo[k] = f
    save(W / "scope", list(want.values()))
    save(W / "todo", todo)
    print(
        len(seen), Counter(f["properties"]["state"] for f in todo.values()), flush=True
    )


def holes():
    tree = b.forest("WY")
    for county, c in counties("WY").items():
        p = sh.union_all(
            [sh.make_valid(tree.geometries[i]).intersection(c) for i in tree.query(c)]
        )
        holes = [
            sh.Polygon(h)
            for g in sh.get_parts(p)
            if g.geom_type == "Polygon"
            for h in g.interiors
        ]
        holes.sort(key=lambda q: -q.area)
        print(county, len(holes), [g.area for g in holes[:3]], flush=True)
        save(W / (county + ".holes"), [g.wkb_hex for g in holes])


def search():
    import json
    from concurrent.futures import ThreadPoolExecutor

    jobs = []
    for st, counties_here in SCOPE.items():
        records = []
        if st == "MT":
            for k, f in read(W / "todo").items():
                r = f["properties"]
                records.append((r["county"], k, sh.geometry.shape(f["geometry"])))
        else:
            for county in counties_here:
                for index, h in enumerate(read(W / (county + ".holes"))):
                    q = sh.from_wkb(bytes.fromhex(h))
                    records.append((county, f"{county}-{index}", transform(edge.ll, q)))
        for county in counties_here:
            rows = [(key, p) for c, key, p in records if county == c]
            rows.sort(key=lambda x: (round(x[1].centroid.x, 1), x[1].centroid.y))
            for j, group in enumerate(a.chunks(rows, 15)):
                jobs.append((st, county, j, group))

    def query(task):
        st, county, j, group = task
        path = W / "checks" / (st + county + str(j))
        if path.exists():
            return
        try:
            if st == "MT":
                tag = "Polyline"
                shape = {"paths": [list(p.coords) for k, p in group]}
            else:
                tag = "Polygon"
                shape = {
                    "rings": [
                        list(sh.geometry.polygon.orient(p, sign=-1).exterior.coords)
                        for k, p in group
                    ]
                }
            res = a.post(
                st,
                geometry=json.dumps(
                    dict(shape, spatialReference={"wkid": 4326}), separators=(",", ":")
                ),
                geometryType="esriGeometry" + tag,
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnIdsOnly="true",
            )
            assert not res.get("exceededTransferLimit")
            ids = sorted(set(res["objectIds"] or []))
            save(
                path,
                {
                    "state": st,
                    "county": county,
                    "keys": [k for k, p in group],
                    "ids": ids,
                },
            )
        except (OSError, ValueError) as e:
            raise RuntimeError(path.name) from e

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(query, jobs))
    for st in SCOPE:
        ids = sorted({i for p in (W / "checks").glob(st + "*") for i in read(p)["ids"]})
        print(st, len(ids), len(list((W / "checks").glob(st + "*"))), flush=True)

        def records(batch, st=st):
            from snowrecon_dd_mt import classify

            path = W / (st + "-" + str(batch[0]) + "-" + str(batch[-1]) + ".safe")
            if path.exists():
                return
            data = {}
            for i, pid, kind, token, pub, g in a.getlots(st, batch):
                reason = (
                    "no unique ID"
                    if not edge.valid_id(pid) or pid == "99999999999999999"
                    else "public or non-private class"
                    if pub
                    or st == "MT"
                    and kind not in ("Vacant Land", "Improved Property")
                    else "ownership unverified"
                    if not token
                    else "missing geometry"
                    if not g
                    else "candidate"
                )
                data[i] = {
                    "pid": pid if reason != "no unique ID" else None,
                    "reason": reason,
                    "class": classify(" ".join(token)) if token else "unknown",
                    "geom": g,
                }
            save(path, data)

        with ThreadPoolExecutor(3) as ex:
            list(ex.map(records, a.chunks(ids, 70)))
    print((W / "bytes").read_text())


def assess():
    todo = read(W / "todo")
    known = read(W / "known")
    for st, counties_here in SCOPE.items():
        data = {i: v for p in W.glob(st + "-*.safe") for i, v in read(p).items()}
        tree = b.forest(st)
        shapes = {}
        for i, v in data.items():
            g = v.pop("geom")
            if not g:
                continue
            p = shapes[i] = edge.polygon(transform(edge.xy, sh.geometry.shape(g)))
            v["area_m2"] = p.area
            v["gap_m"] = p.distance(tree.geometries[tree.nearest(p)])
            if v["pid"] in known:
                v["citation"] = known[v["pid"]]
        if st == "WY":
            holes = {
                f"{c}-{j}": sh.from_wkb(bytes.fromhex(h))
                for c in counties_here
                for j, h in enumerate(read(W / (c + ".holes")))
            }
        routes = {}
        ranked = {}
        for path in sorted((W / "checks").glob(st + "*")):
            group = read(path)
            for k in group["keys"]:
                if st == "MT":
                    p = transform(edge.xy, sh.geometry.shape(todo[k]["geometry"]))
                    base = sh.Point(p.coords[-1])
                    rank = todo[k]["properties"]["rank"]
                else:
                    p = holes[k]
                contacts = {}
                for oid in group["ids"]:
                    i = str(oid)
                    if i not in shapes or not p.intersects(shapes[i]):
                        continue
                    v = data[i]
                    cut = shapes[i].intersection(p)
                    met = contacts[i] = {"reason": v["reason"]}
                    if st == "MT":
                        met.update(length_m=cut.length, base=shapes[i].covers(base))
                        ok = met["base"] or cut.length >= p.length / 2
                    else:
                        met.update(area_m2=cut.area)
                        ok = cut.area > 0
                        rank = -cut.area
                    if v["reason"] != "candidate":
                        continue
                    if not ok:
                        met["reason"] = (
                            "less than half without bottom"
                            if st == "MT"
                            else "zero area"
                        )
                    elif "citation" in v:
                        met["reason"] = "earlier ledger"
                    elif v["gap_m"] > 5:
                        met["reason"] = "forest gap"
                    else:
                        ranked[i] = min(ranked.get(i, (float("inf"), "")), (rank, k))
                        met["reason"] = "anchor"
                routes[k] = dict(
                    contacts=contacts,
                    county=group["county"],
                    **({"length_m": p.length} if st == "MT" else {"area_m2": p.area}),
                )
        ordered = sorted(ranked, key=lambda i: ranked[i])
        print(
            st,
            len(data),
            len(routes),
            Counter(
                t["reason"] for v in routes.values() for t in v["contacts"].values()
            ),
            len(ordered),
            flush=True,
        )
        for i in ordered[:22]:
            print(
                i,
                ranked[i],
                routes[ranked[i][1]]["county"],
                data[i]["pid"],
                round(data[i]["area_m2"]),
                flush=True,
            )
        save(W / (st + ".ranked"), ordered)
        save(W / (st + ".audit"), {"routes": routes, "records": data, "order": ranked})
        save(W / (st + ".all"), {i: {"original": shapes[i].wkb_hex} for i in ordered})


def anchors():
    import gzip
    import re

    ids = {
        v["pid"]
        for st in SCOPE
        for v in read(W / (st + ".audit"))["records"].values()
        if v["pid"] and v["reason"] == "candidate"
    }
    hit = {}
    pat = re.compile(rb"(?<!\d)\d{14,17}(?!\d)")
    for folder in ("data", "docs"):
        for file in sorted((edge.ROOT / folder).glob("snowrecon*/**/*")):
            if (
                not file.name.endswith((".json", ".json.gz", ".csv"))
                or DOC in file.parents
            ):
                continue
            with gzip.open(file) if file.suffix == ".gz" else file.open("rb") as src:
                data = src.read()
            for pid in ids.intersection(t.decode() for t in pat.findall(data)):
                hit.setdefault(pid, str(file.relative_to(edge.ROOT)))
    save(W / "citations", hit)
    for st in SCOPE:
        d = read(W / (st + ".audit"))
        rows = read(W / (st + ".all"))
        picked = []
        counts = Counter()
        for i in read(W / (st + ".ranked")):
            v = d["records"][i]
            if v["pid"] in hit:
                v.update(citation=hit[v["pid"]], status="earlier evidence")
                continue
            county = d["routes"][d["order"][i][1]]["county"]
            counts[county] += 1
            if len(picked) < 20 or counts[county] <= 3:
                picked.append(i)
                v["status"] = "ring"
            else:
                v["status"] = "reserve"
        save(W / (st + ".audit"), d)
        save(W / (st + ".roots"), picked)
        save(W / (st + ".geo"), {i: rows[i] for i in picked})
        print(st, counts, len(picked), flush=True)


def rings():
    b.rings()
    b.expand()
    b.rings()
    b.expand()
    b.rings()


def land():
    from concurrent.futures import ThreadPoolExecutor

    from snowrecon_park77 import SMA

    jobs = []
    for st in SCOPE:
        g = read(W / (st + ".geo"))
        forest = b.forest(st)
        inv = {}
        for i, v in g.items():
            lot = sh.from_wkb(v["original"])
            p, pad = a.private(st, lot)
            v["private"] = p.wkb_hex
            ring = read(W / (st + ".work") / (i + ".ring"))
            pid = ring[i]["pid"]
            gap = (
                p.distance(forest.geometries[forest.nearest(p)])
                if not p.is_empty
                else None
            )
            r = inv[i] = {
                "pid": pid,
                "pad": pad,
                "pad_gap_m": gap,
                "raw_gap_m": lot.distance(forest.geometries[forest.nearest(lot)]),
            }
            if not pid:
                r["reason"] = "unkeyed"
            elif p.is_empty or not a.m.permitted({"pad": pad}):
                r["reason"] = "PAD overlap"
            else:
                jobs.append((st, i))
        save(W / (st + ".geo"), g)
        save(W / (st + "-inventory.json"), inv)
        print(st, len(inv), len(jobs), flush=True)

    def one(task):
        st, i = task
        try:
            a.layer_check(task)
        except Exception as e:
            if isinstance(e, RuntimeError) and "limit" in str(e):
                raise
            status = getattr(getattr(e, "response", None), "status_code", None)
            save(W / (i + ".error"), {"error": type(e).__name__, "http": status})
            print("hold", st, i, type(e).__name__, status, flush=True)

    with (
        patch.object(a.m.top, "SMA", SMA),
        patch.object(a, "OUT", W),
        ThreadPoolExecutor(4) as ex,
    ):
        list(ex.map(one, jobs))
    print("meter", (W / "bytes").read_text())


def presort():
    hits = read(W / "citations")
    for st in SCOPE:
        d = read(W / (st + ".audit"))
        geo = read(W / (st + ".all"))
        forest = b.forest(st)
        rows = {}
        for i in read(W / (st + ".ranked")):
            pid = d["records"][i]["pid"]
            if pid in hits:
                continue
            p = sh.from_wkb(geo[i]["original"])
            q, cut = a.private(st, p)
            f = gate.site_fit(transform(edge.ll, q if not q.is_empty else p))
            gap = (
                q.distance(forest.geometries[forest.nearest(q)])
                if not q.is_empty
                else None
            )
            why = (
                "PAD overlap"
                if not a.m.permitted({"pad": cut}) or q.is_empty
                else "forest gap"
                if gap > 5
                else f["status"]
            )
            rows[i] = {"pid": pid, "fit": f, "cut": cut, "gap_m": gap, "status": why}
            if why == "qualified":
                print(st, i, pid, round(p.area), d["order"][i], flush=True)
        save(W / (st + ".presort"), rows)
        print(st, Counter(v["status"] for v in rows.values()), flush=True)


def supplement():
    for st in SCOPE:
        roots = read(W / (st + ".roots"))
        allgeo = read(W / (st + ".all"))
        extra = [
            i
            for i, v in read(W / (st + ".presort")).items()
            if v["status"] in ("qualified", "floor_near_miss") and i not in roots
        ]
        roots += extra
        save(W / (st + ".roots"), roots)
        save(W / (st + ".geo"), {i: allgeo[i] for i in roots})
    rings()
    land()


def plan():
    ledger = {}
    plans = {}
    shapes = {}
    jobs = {}
    for st in SCOPE:
        inv = read(W / (st + "-inventory.json"))
        roots = read(W / (st + ".roots"))
        forest = b.forest(st)
        graph = {i: set() for i in inv}
        private = {}
        for i, v in inv.items():
            ring = read(W / (st + ".work") / (i + ".ring"))
            for j, z in ring.items():
                z.pop("shape", None)
                if "contact" in z:
                    z["boundary"] = z.pop("contact")
                if j in inv and z["reason"] == "same block":
                    graph[i].add(j)
                    graph[j].add(i)
            row = ledger[i] = dict(state=st, anchor=i in roots, neighbours=ring, **v)
            if not (W / (st + ".work") / (i + ".land")).exists():
                row.setdefault("reason", "agency pending")
                continue
            d = a.land(st, i)
            p = sh.from_wkb(d["private"])
            if p.is_empty:
                row.update(reason="no private remainder", sources=d["sources"])
                continue
            gap = p.distance(forest.geometries[forest.nearest(p)])
            sma = d["sma_forest_m"]
            private[i] = p
            row.update(
                sources=d["sources"],
                pad_m=gap,
                sma_m=sma,
                permitted=a.m.permitted(d["sources"]),
                forest=gap <= 5 and sma is not None and sma <= 5,
            )
        blocks = {}
        for index, i in enumerate(roots):
            stack = [i]
            while stack:
                j = stack.pop()
                if j in blocks:
                    continue
                blocks[j] = ledger[j]["block"] = f"{st}W{index + 1}"
                stack.extend(graph[j])
        for group in gate.same_owner(graph, blocks, set(roots)):
            if len(group) > 3:
                continue
            lots = sorted(inv[i]["pid"] for i in group)
            k = edge.bid(st, lots)
            label = blocks[group[0]]
            v = plans[k] = {
                "grid": label,
                "site": label,
                "state": st,
                "objects": group,
                "lots": lots,
                "reason": "parcel hold",
            }
            if not all(i in private for i in group):
                continue
            parts = sorted(
                sh.get_parts(sh.union_all([private[i] for i in group])),
                key=lambda p: -p.area,
            )
            p = parts[0]
            continuous = all(p.intersection(private[i]).area > 0 for i in group)
            q = transform(edge.ll, p)
            shapes[k] = sh.geometry.mapping(q)
            good = all(ledger[i]["permitted"] for i in group)
            contact = any(ledger[i]["forest"] for i in group)
            why = (
                "disconnected after clipping"
                if not continuous
                else "boundary review"
                if not good
                else "forest contact unconfirmed"
                if not contact
                else "eligible"
            )
            v.update(
                reason=why,
                fit=gate.site_fit(q),
                boundary_ok=good,
                area_m2=p.area,
                detached_m2=[t.area for t in parts[1:]],
            )
    print(Counter(v["reason"] for v in plans.values()))
    order = {}
    for k, v in plans.items():
        if v["reason"] != "eligible":
            continue
        f = v["fit"]
        rank = (
            ["qualified", "floor_near_miss", "no_R0_floor"].index(f["status"]),
            -v["area_m2"],
        )
        label = v["grid"]
        order[label] = min(order.get(label, rank), rank)
    for label in sorted(order, key=order.get):
        keys = [
            k
            for k, v in plans.items()
            if v["grid"] == label and v["reason"] == "eligible"
        ]
        area = sh.union_all([sh.geometry.shape(shapes[k]) for k in keys])
        print(label, order[label], len(keys), area.bounds)
        for k in keys:
            plans[k]["reason"] = "queued" if len(jobs) < 10 else "reserve"
        if len(jobs) < 10:
            jobs[label] = b.n.row(label, area)
    for name, obj in zip(
        ["ledger", "layouts", "shapes", "jobs"], [ledger, plans, shapes, jobs]
    ):
        save(W / name, obj)


def lidar():
    import snowrecon_ravalli75 as v

    v.W = a.e.WORK = W
    v.acquire()
    v.measure()


def travel():
    geos = read(W / "shapes")
    for st in SCOPE:
        g = {**read(W / (st + ".all")), **read(W / (st + ".geo"))}
        for i, p in g.items():
            geos[i] = sh.geometry.mapping(
                transform(edge.ll, sh.from_wkb(p["original"]))
            )
        for k, v in read(W / "layouts").items():
            if v["state"] == st and k not in geos:
                geos[k] = sh.geometry.mapping(
                    transform(
                        edge.ll,
                        sh.union_all(
                            [sh.from_wkb(g[i]["original"]) for i in v["objects"]]
                        ),
                    )
                )
    data = b.n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[k, None, None, g] for k, g in geos.items()])],
    )
    save(W / "travel", {k: b.n.travel(data, k) for k in geos})


def metadata():
    from concurrent.futures import ThreadPoolExecutor

    a.e.setup()

    def one(job):
        for retry in range(3):
            try:
                a.e.a.metadata(job)
                return
            except OSError as exc:
                print(job["snowrecon_id"], type(exc).__name__, flush=True)

    with ThreadPoolExecutor(5) as ex:
        list(ex.map(one, read(W / "jobs").values()))


def screen():
    import csv
    import io
    import json

    import snowrecon_mt59_screen as cad
    import snowrecon_us72 as cats
    from snowrecon_dd_mt import classify

    ref = cats.operating()
    path = next((Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    maps = [
        (f["properties"]["name"], sh.make_valid(sh.geometry.shape(f["geometry"])))
        for f in read(path)["features"]
        if f["geometry"] and f["properties"]["status"] == "operating"
    ]
    areas = [transform(edge.xy, p) for _, p in maps]
    tree = sh.STRtree(areas)
    scope = {
        "MT": [
            "Whitefish Mountain Resort",
            "Montana Snowbowl",
            "Turner Mountain",
            "Blacktail Mountain Ski Area",
            "Lost Trail",
        ],
        "WY": [
            "Jackson Hole Mountain Resort",
            "Grand Targhee Resort",
            "Snow King Mountain",
        ],
    }
    output = {"map_sha256": path.stem, "reference": {}, "lots": {}}
    for st, names in scope.items():
        url = cats.ut.IRS.replace("_ut.", "_" + st.lower() + ".")
        response = b.rb.checked(url, timeout=60)
        response.raise_for_status()
        lookup = {}
        for r in csv.DictReader(io.StringIO(response.content.decode("latin1"))):
            for key in [cad.normalize(r["NAME"]), cats.postal(r)]:
                if key:
                    lookup.setdefault(key, set()).add(cats.category(r, ref))
        oid, _pid, _ = a.fields(st)
        fields = (
            "OBJECTID,"
            + cad.fields
            + ",Subdivision,TotalValue,TotalBuildingValue,PropType"
            if st == "MT"
            else "FID,parcelnb,ownername1,ownername2,mailaddres,mailcity,mailstate,mailzipcod,actualvalu"
        )

        def keys(v, st=st):
            if st == "MT":
                who, addr = cad.identity(v)
                return [who], (
                    addr[0],
                    *addr[1].split(),
                    addr[2],
                    addr[3],
                ) if addr else None
            return [
                cad.normalize(v[f]) for f in ("ownername1", "ownername2") if v[f]
            ], cats.ut.tuple_key(
                v["mailaddres"],
                " ".join(v[f] or "" for f in ("mailcity", "mailstate")),
                v["mailzipcod"],
            )

        refs = set()
        for name in names:
            p = next(p for n, p in maps if n == name)
            q = p.representative_point()
            query = (
                {
                    "geometry": json.dumps({"x": q.x, "y": q.y}),
                    "geometryType": "esriGeometryPoint",
                }
                if p.geom_type == "Point"
                else {
                    "geometry": json.dumps(
                        {
                            "rings": [
                                list(
                                    sh.geometry.polygon.orient(
                                        p, sign=-1
                                    ).exterior.coords
                                )
                            ]
                        }
                    ),
                    "geometryType": "esriGeometryPolygon",
                }
            )
            res = a.post(
                st,
                **query,
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnGeometry="false",
                outFields=fields,
            )
            count = 0
            for f in res["features"]:
                who, addr = keys(f["attributes"])
                if any(a.edge.ob.normalize(name).split()[0] in w for w in who if w):
                    refs.update(t for t in [*who, addr] if t)
                    count += 1
            output["reference"][name] = {
                "shape": p.geom_type,
                "sampled": len(res["features"]),
                "possible_operator": count,
                "truncated": bool(res.get("exceededTransferLimit")),
            }
        geo = {**read(W / (st + ".all")), **read(W / (st + ".geo"))}
        ids = sorted(set(read(W / (st + ".presort"))) | set(read(W / (st + ".geo"))))
        for group in a.chunks(ids, 75):
            res = a.post(
                st, objectIds=",".join(group), outFields=fields, returnGeometry="false"
            )
            assert len(res["features"]) == len(group)
            for f in res["features"]:
                v = f["attributes"]
                i = str(v[oid])
                p = sh.from_wkb(geo[i]["original"])
                who, addr = keys(v)
                hits = sorted(
                    set().union(*(lookup.get(t, set()) for t in [*who, addr] if t))
                )
                gap = p.distance(areas[tree.nearest(p)])
                area = sum(
                    p.intersection(areas[j]).area
                    for j in tree.query(p)
                    if areas[j].area
                )
                value = v["TotalValue" if st == "MT" else "actualvalu"]
                match = any(t in refs or t in ref for t in [*who, addr] if t)
                output["lots"][i] = {
                    "recorded_class": classify(
                        v["OwnerName" if st == "MT" else "ownername1"] or ""
                    ),
                    "subdivision": bool(v["Subdivision"]) if st == "MT" else None,
                    "improved": (
                        (v["TotalBuildingValue"] or 0) > 0
                        or v["PropType"] == "Improved Property"
                    )
                    if st == "MT"
                    else None,
                    "high_value": float(value) >= 1000000
                    if value is not None
                    else None,
                    "operating_reference_match": match,
                    "irs_categories": hits,
                    "identity_complete": bool(any(who) and addr),
                    "mapped_gap_m": gap,
                    "intersection_m2": area,
                    "land": gate.land_status(
                        inside=area > 0,
                        near=gap <= 1000 or match,
                        irs_category="ski_or_club" if "ski_or_club" in hits else None,
                    ),
                }
        print(st, len(output["lots"]), flush=True)
    save(W / "screen", output)


def roads():
    import io
    import zipfile

    file = b.n.w.CACHE / "tl_2025_30061_roads.zip"
    if not file.exists():
        b.rb.disk()
        r = b.rb.checked(
            "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + file.name, timeout=60
        )
        r.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            assert z.testzip() is None
        with file.open("xb") as f:
            f.write(r.content)


def evidence():
    # The inholdings70 forest whitelist covers different counties. Use every
    # USFS fee unit here, as in the S2 follow-up, for the 5 m high-corner band.
    trees = {st: b.forest(st) for st in SCOPE}
    shapes = read(W / "shapes")
    plans = read(W / "layouts")
    grids = {}
    for label, job in read(W / "jobs").items():
        d = W / label
        grid = grids[label] = read(d / "block.info")
        grid["identity"] = read(W / (label + ".identity"))
        z, t = a.m.raster(d)
        area = sh.geometry.shape(job["geometry"])
        roads = b.n.roads(area, area.centroid.x)
        for k, v in plans.items():
            if v["grid"] != label or v["reason"] != "queued":
                continue
            data = read(d / k)
            q = sh.geometry.shape(shapes[k])
            if not data["lidar"]["missing"]:
                with patch.object(a, "surfaces", lambda st: (trees[st],)):
                    data["corners"] = a.corners(v, q, z, t, roads)
                line = data["lidar"]["routes"]["return"]["line"]
                data["base_gap_m"] = (
                    transform(
                        b.n.w.projector(q.centroid.x)[0], sh.Point(line["polyline"][-1])
                    ).distance(roads)
                    if line
                    else None
                )
            save(W / (k + ".final"), data)
    save(W / "grids", grids)


def adjudicate(v, land, layers):

    lidar = v["lidar"]
    return gate.decision(
        inputs(lidar) if "gates" in lidar else {},
        v["fit"],
        native_verified=not lidar["missing"],
        lots=layers,
        cat_clear=lidar["routes"]["cat"]["clear"],
        descent_clear=lidar["routes"]["return"]["clear"],
        land=land,
        discretion_with_steep_review=True,
    )


def publish():
    import gzip
    import json

    from snowrecon_park77 import SMA

    travel = read(W / "travel")
    screen = read(W / "screen")
    ledger = read(W / "ledger")
    plans = read(W / "layouts")
    pool = read(W / "pool")
    overrides = {v["id"]: v for v in read(W / "scope")}
    pool = [overrides.get(v["id"], v) for v in pool]
    coverage = {}
    for st, cc in SCOPE.items():
        audit = read(W / (st + ".audit"))
        roots = read(W / (st + ".roots"))
        fit = read(W / (st + ".presort"))
        for c in cc:
            coverage[st + " " + c] = {
                "archive": Counter(
                    v["status"] for v in pool if v["county"] == c and v["state"] == st
                ),
                "queries": sum(v["county"] == c for v in audit["routes"].values()),
                "anchors": sum(
                    audit["routes"][audit["order"][i][1]]["county"] == c for i in roots
                ),
            }
        for i, v in fit.items():
            audit["records"][i].update(
                status="ring" if i in roots else "reserve",
                presort=v,
                getting_there_km=travel[i],
                rule10=screen["lots"][i],
            )
        save(DOC / (st + ".json"), audit)
    with (
        (DOC / "archive.json.gz").open("wb") as fh,
        gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as out,
    ):
        out.write(json.dumps(pool, separators=(",", ":")).encode())
    for i, v in ledger.items():
        v.update(getting_there_km=travel[i], rule10=screen["lots"][i])
    save(DOC / "neighbours.json", ledger)
    handoff = {}
    for k, v in plans.items():
        flags = [screen["lots"][i] for i in v["objects"]]
        statuses = {t["land"] for t in flags}
        land = (
            gate.EXCLUDED
            if gate.EXCLUDED in statuses
            else "operating land review"
            if "operating land review" in statuses
            else "unresolved"
        )
        v.update(land=land, getting_there_km=travel[k], rule10=flags)
        v["outcome"] = land if land == gate.EXCLUDED else v["reason"]
        if v["reason"] == "queued":
            v.update(read(W / (k + ".final")))
            v["outcome"] = adjudicate(
                v, land, [ledger[i]["sources"] for i in v["objects"]]
            )
            handoff[k] = {
                "lots": v["lots"],
                "recorded_classes": [t["recorded_class"] for t in flags],
                "outcome": v["outcome"],
                "land": land,
                "getting_there_km": travel[k],
                "deed_or_exchange": "unknown",
                "conservation_easement": "unknown",
                "winter_access": "unknown",
                "sale": "unknown",
            }
    save(DOC / "handoff.json", handoff)
    order = sorted(
        plans,
        key=lambda k: (
            plans[k]["land"] == gate.EXCLUDED,
            "lidar" not in plans[k],
            plans[k].get("fit", {}).get("floor_m") is None,
            -plans[k].get("lidar", {}).get("return_m", 0),
        ),
    )
    save(
        DOC / "report.json",
        {
            "coverage": coverage,
            "partial": True,
            "layouts": {k: plans[k] for k in order},
        },
    )
    free = list(map(int, (W / "disk").read_text().split()))
    meter = int((W / "bytes").read_text())
    assert min(free) >= 5 * 2**30 and meter <= 2**31
    save(
        DOC / "run.json",
        {
            "meter": meter,
            "free_bytes": free,
            "grids": read(W / "grids"),
            "parcel_layers": a.URL,
            "state": a.b.STATE,
            "sma": SMA,
            "map_sha256": screen["map_sha256"],
            "references": screen["reference"],
        },
    )
    print(coverage, Counter(v["outcome"] for v in plans.values()))


def render():
    report = read(DOC / "report.json")
    layouts = report["layouts"]
    county = {
        i: v["routes"][order[1]]["county"]
        for st in SCOPE
        for v in [read(DOC / (st + ".json"))]
        for i, order in v["order"].items()
    }

    def place(row):
        return (
            next(county[i] for i in row["objects"] if i in county)
            + " · "
            + row["state"]
        )

    def travel_line(row):
        d = row["getting_there_km"]
        return f"""<p>Getting there · km<br>Airstrip {d["strip"]} · public {d["public"]} · airline {d["airline"]} · major {d["major"]}<br>Town {d["town"]} · 50k {d["city50k"]} · 100k {d["city100k"]}</p>"""

    def flag(value):
        return {True: "yes", False: "no", None: "unknown"}[value]

    def card(k, v):
        l = v["lidar"]
        f = v["fit"]
        route = l["routes"]
        exposure = l["exposure"].get("avalanche_exposure", {}).get("area_m2", "unknown")
        detail = (
            "No qualifying floor · terrain comparison only"
            if f["floor_m"] is None
            else f"""Floor {f["floor_m"]} m · vertical above {l["vertical_m"]} m · {l["days"]} days"""
        )
        lots = "".join(
            f"""<p>{pid} · {r["recorded_class"].replace("_", " ")}<br>Improved {flag(r["improved"])} · high value {flag(r["high_value"])} · subdivision {flag(r["subdivision"])}<br>Mapped ski area {r["mapped_gap_m"]} m away · highest forest contact {h["high"]["elevation_m"] if h["high"] else "unknown"} m</p>"""
            for pid, r, h in sorted(
                (ct[i]["pid"], r, v["corners"][i])
                for i, r in zip(v["objects"], v["rule10"])
            )
        )
        return f"""<article id="{k}"><small>{place(v)} · {v["grid"]}</small><h3>{l["return_m"]} m return</h3>
        <strong>{v["outcome"].replace("_", " ")} · {l["margin_m"]:+} m vs 150 m</strong><p>{detail}<br>n {f["n"]} · r² {f["r2"]}</p>
        <details><summary>Lots, routes and access</summary>{lots}
        <p>Relief {l["relief_m"]} m · nearest road {l["road_m"]} m · return end to road {v["base_gap_m"] if v["base_gap_m"] is not None else "unknown"} m</p>
        <p>Above 35° {l["steep_pct"]}% · longest section {l["steep_max_run_m"]} m · avalanche exposure above return {exposure} m²</p>
        <p>Avoids sustained steep terrain · cat {flag(route["cat"]["clear"])} · descent {flag(route["return"]["clear"])}</p>
        <p>Affiliation {v["land"]}. Deed limits, easements, winter access and sale status unknown.</p>{travel_line(v)}<a href="#{k}">Link to layout</a></details></article>"""

    ct = read(DOC / "neighbours.json")
    rows = "".join(
        f"<tr><td>{c}</td><td>{v['queries']}</td><td>{v['anchors']}</td></tr>"
        for c, v in report["coverage"].items()
    )
    html = (
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Western forest parcels · SnowRecon</title>
    <style>body{max-width:55rem;margin:auto;padding:1.2rem;background:#f1f4ef;color:#173832;font:1rem/1.5 system-ui;overflow-wrap:anywhere}h1,h2,h3{line-height:1.15}h1{font-size:2.25rem}h3{margin:.55rem 0}small,strong,a{color:#755022}article{background:white;border-top:4px solid #387261;border-radius:.45rem;padding:1rem}article:target{outline:3px solid #a77b39}summary{cursor:pointer;font-weight:600;padding:.6rem 0}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,21rem),1fr));gap:1rem;align-items:start}table{width:100%;text-align:left}td,th{border-bottom:1px solid #ccd4cf;padding:.25rem}a{display:inline-block;padding:.4rem}</style>
    <small>SNOWRECON / WESTERN US · PARTIAL COVERAGE</small><h1>Western Montana &amp; Wyoming</h1>
    <p>Ten forest-edge blocks · 29 layouts on native 1 m lidar. No new lead. Four layouts had a qualifying snow floor. Even the best of those fell 24.23876953125 m short of the return target.</p>
    <details><summary>Coverage and sources</summary>Checks count Montana corridors and Wyoming forest gaps. Anchors are parcels expanded to check adjoining lots.
    <table><tr><th>County</th><th>Checks</th><th>Anchors</th></tr>"""
        + rows
        + """</table>
    <p>Sweet Grass trio recovered · 482.558837890625 m return · steep terrain review. Yellowstone Club excluded.</p>"""
        + " ".join(
            f'<a href="{path}">{path}</a>'
            for path in [
                "README.md",
                "calibration.json",
                "archive.json.gz",
                "MT.json",
                "WY.json",
                "neighbours.json",
                "report.json",
                "handoff.json",
                "run.json",
            ]
        )
        + "</details>"
    )
    for qualified, title in [
        (True, "With a local snow floor"),
        (False, "Terrain only · snow floor unresolved"),
    ]:
        html += (
            "<h2>"
            + title
            + "</h2><section>"
            + "".join(
                card(k, v)
                for k, v in layouts.items()
                if "lidar" in v and (v["fit"]["floor_m"] is not None) == qualified
            )
            + "</section>"
        )
    for v in layouts.values():
        if v["land"] == gate.EXCLUDED:
            html += f"""<h2>Excluded</h2><article>{place(v)} · {", ".join(v["lots"])}<p>{gate.EXCLUDED} · mapped Lookout Pass overlap {v["rule10"][0]["intersection_m2"]} m²</p>{travel_line(v)}</article>"""
    (DOC / "index.html").write_text(html + "</html>\n")
    from snowrecon_dossiers import install
    install(DOC / "index.html")



if __name__ == "__mp_main__":
    a.e.WORK = b.n.WORK = b.rb.W = W
    b.n.LIMIT = 2**31
if __name__ == "__main__":
    steps = [
        controls,
        pool,
        prep,
        holes,
        search,
        assess,
        anchors,
        presort,
        supplement,
        plan,
        travel,
        screen,
        roads,
        metadata,
        lidar,
        evidence,
        publish,
        render,
    ]
    for step in steps:
        if sys.argv[1] in ("all", step.__name__):
            if step not in (controls, render):
                init()
            step()
