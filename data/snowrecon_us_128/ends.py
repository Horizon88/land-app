"""Revisit cached S2-P ends only. Raw record fields never leave memory."""

import json
import re
import shutil
import time
from collections import defaultdict
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests
import snowrecon_id95 as m
import snowrecon_se103 as se
from snowrecon_id95 import scan, sh, transform, u

from .baker import D, W, read, save

US = m.D.parent
cache = read(m.D / "Caribou/coverage.json")
u.GROUPS = m.GROUPS
counties = {k: g for k, (_, g) in u.counties().items() if k in m.GROUPS["Caribou"]}
log = D / "meter.json"


def rank():
    a = []
    for i, v in enumerate(
        sorted(cache["rejected_upper"], key=lambda v: -v["drop_m"]), 1
    ):
        (c,) = [
            c
            for c, g in counties.items()
            if g.contains(sh.Point(scan.edge.ll(*v["bottom"])))
        ]
        a.append(
            {
                "rank": i,
                "county": c,
                "window": v["window"],
                "bottom": v["bottom"],
                "top": v["top"],
                "drop_m": v["drop_m"],
                "median_estimate_m": v["rank_m"],
                "p90_estimate_m": v["drop_m"] * scan.RATIO["p90"],
                "upper_estimate_m": v["upper"]["upper_m"],
                "high_estimate_m": v["upper"]["high_m"],
                "status": "upper rise below 50 m",
                "upper_margin_m": v["upper"]["upper_m"] - 50,
            }
        )
    return a


def targets():
    seen = set()
    for v in rank():
        if v["rank"] <= 12 or v["county"] not in seen or v["upper_estimate_m"] >= 50:
            yield v
        seen.add(v["county"])


session = requests.Session()
session.trust_env = False
session.headers.update(
    {
        "User-Agent": "SnowRecon/21.28 Idaho public parcel geometry research (github.com/Horizon88/land-app)"
    }
)


def query(tag, url, **kw):
    a = read(log) if log.exists() else []
    host = urlsplit(url).hostname
    past = [v for v in a if v["host"] == host]
    if any(v["status"] in (401, 403, 429, 499, 503, 522) for v in past):
        raise RuntimeError("stopped")
    if past:
        time.sleep(
            max(
                0,
                1.2
                - (time.time() - datetime.fromisoformat(past[-1]["utc"]).timestamp()),
            )
        )
    free = shutil.disk_usage(".").free
    assert free > 6 * 2**30 and sum(v["bytes"] for v in a) < 300000000
    row = {
        "host": host,
        "tag": tag,
        "url": url,
        "free": free,
        "utc": datetime.now(timezone.utc).isoformat(),
        "status": "error",
        "bytes": 0,
        "retry_after": None,
    }
    try:
        with session.get(
            url + "/query",
            params=kw,
            timeout=(8, 40),
            stream=True,
            allow_redirects=False,
        ) as res:
            row.update(
                status=res.status_code, retry_after=res.headers.get("Retry-After")
            )
            res.raise_for_status()
            data = res.raw.read(30000001, decode_content=True)
            row["bytes"] = len(data)
            j = json.loads(data)
            if "error" in j:
                row["status"] = j["error"]["code"]
                raise ValueError(row["status"])
            assert not j.get("exceededTransferLimit") and not j.get(
                "properties", {}
            ).get("exceededTransferLimit")
            return j
    finally:
        save(log, a + [row])
        print(tag, row["status"], row["bytes"], flush=True)


def areas():
    group = defaultdict(list)
    for v in targets():
        group[v["county"], v["window"]].extend([v["top"], v["bottom"]])
    for (c, w), pts in group.items():
        yield c, w, sh.MultiPoint(pts).envelope.buffer(2400).envelope


def params(g):
    return {
        "geometry": ",".join(map(str, g.bounds)),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 5070,
        "where": "1=1",
    }


def parcels():
    tokens = {}
    lots = {}
    for c, w, box in areas():
        url = read(m.D / "sources.json")["counties"][c]["url"]
        data = query(
            c + w,
            url,
            **params(box),
            outFields="OBJECTID,Parcel_ID,Owner",
            outSR=5070,
            geometryPrecision=2,
            f="geojson",
        )
        print(len(data["features"]))
        for v in data["features"]:
            p = v["properties"]
            key = c + "-" + str(p["OBJECTID"])
            token = se.clean_token(p.get("Owner"))
            lot = str(p.get("Parcel_ID") or "").strip()
            if not re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9. -]{3,45}", lot):
                lot = None
            public = bool(token and m.m.adapter.PUBLIC.search(token))
            block = (
                tokens.setdefault(token, len(tokens) + 1)
                if token and not public and lot
                else None
            )
            if not v["geometry"]:
                continue
            record = {
                "lot": lot,
                "block": block,
                "public": public,
                "shape": se.e.fs.polygon(
                    sh.make_valid(sh.geometry.shape(v["geometry"]))
                ).wkb_hex,
            }
            if key in lots:
                assert record == lots[key]
            lots[key] = record
        save(W / "lots", lots)


def masks():
    for n, url, sql in [
        ("idl", se.m.u.IDL, "MGMT_AGNCY='PRIVATE'"),
        ("sma", u.c.park.SMA, "ADMIN_AGENCY_CODE NOT IN ('PVT','UND','UNK')"),
    ]:
        folder = W / n
        folder.mkdir(exist_ok=True)
        ids = set()
        for c, w, box in areas():
            kw = params(transform(scan.edge.ll, box.buffer(3000)))
            kw.update(where=sql, inSR=4326)
            ids.update(
                query(n + c + w, url, **kw, f="json", returnIdsOnly="true")["objectIds"]
                or []
            )
        print(n, len(ids))
        for i in range(0, len(ids), 150):
            batch = sorted(ids)[i : i + 150]
            d = query(
                n + str(i),
                url,
                objectIds=",".join(map(str, batch)),
                outFields="OBJECTID",
                outSR=4326,
                geometryPrecision=8,
                f="geojson",
            )
            assert len(d["features"]) == len(batch)
            (folder / str(i)).write_bytes(
                sh.GeometryCollection(
                    [
                        sh.geometry.shape(v["geometry"])
                        for v in d["features"]
                        if v["geometry"]
                    ]
                ).wkb
            )
        (folder / "done").touch()


def terrain():
    import subprocess
    from unittest.mock import patch

    import numpy as np

    meter = []
    for k in ("n43w113", "n43w112"):
        dest = W / (k + ".tif")
        url = scan.edge.mt.AWS + k + "/USGS_13_" + k + ".tif"

        def stamp():
            subprocess.run(["df", "-h", "."], check=True)
            return {
                "utc": datetime.now(timezone.utc).isoformat(),
                "free": shutil.disk_usage(".").free,
            }

        r = {"url": url, "before": stamp(), "bytes": 0}
        meter.append(r)
        assert r["before"]["free"] > 7 * 2**30
        try:
            with session.get(url, stream=True, timeout=(8, 70)) as resp:
                r.update(
                    status=resp.status_code, retry_after=resp.headers.get("Retry-After")
                )
                resp.raise_for_status()
                with dest.open("xb") as out:
                    for data in resp.iter_content(1024 * 1024):
                        assert shutil.disk_usage(".").free > 6 * 2**30
                        out.write(data)
                        r["bytes"] += len(data)
                assert r["bytes"] == int(resp.headers["Content-Length"])
            r["fetched"] = stamp()
            with patch.object(
                scan, "dem", lambda key, dest=dest, k=k: dest if key == k else None
            ):
                for name in sorted({v["window"] for v in targets()}):
                    if k not in cache["windows"][name]["tiles"]:
                        continue
                    z, t, tiles = scan.window(*map(int, name.split("_")))
                    assert tiles == [k]
                    path = W / (name + ".npy")
                    if path.exists():
                        prev = np.load(path)
                        np.copyto(z, prev, where=np.isfinite(prev))
                    np.save(path, z)
                    save(W / (name + ".affine"), list(t)[:6])
            r["used"] = stamp()
        finally:
            dest.unlink(missing_ok=True)
            r["deleted"] = stamp()
            save(D / "terrain.json", meter)


def analyze():
    from functools import lru_cache

    import numpy as np
    from affine import Affine
    from snowrecon_extension119 import replay

    se.W = W
    assert (W / "sma/done").exists() and (W / "idl/done").exists()
    lots = read(W / "lots")
    geom = {k: sh.from_wkb(v["shape"]) for k, v in lots.items()}
    keys = list(geom)
    tree = sh.STRtree(list(geom.values()))

    @lru_cache(None)
    def cut(k):
        g = geom[k]
        p, metrics = se.permitted_footprint(
            g, se.public_layers(g, g.envelope.buffer(0.2).envelope)
        )
        cuts[k] = metrics
        return se.e.fs.polygon(p)

    cuts = {}
    contacts = {}

    def nearby(g):
        return [keys[i] for i in tree.query(g, predicate="intersects")]

    def neighbors(k):
        if k not in contacts:
            g = geom[k]
            contacts[k] = []
            for j in sorted(nearby(g.buffer(5))):
                if j == k:
                    continue
                h = geom[j]
                edge = g.boundary.intersection(h.boundary).length
                same = bool(lots[k]["block"] and lots[k]["block"] == lots[j]["block"])
                contacts[k].append(
                    {
                        "id": j,
                        "gap_m": g.distance(h),
                        "edge_m": edge,
                        "overlap_m2": g.intersection(h).area,
                        "same_record": same
                        if lots[k]["block"] and lots[j]["block"]
                        else None,
                    }
                )
        return [v["id"] for v in contacts[k] if v["same_record"] and v["edge_m"] > 0]

    def fit(p):
        if p.geom_type != "Polygon" or not p.area:
            return {"status": "empty or multipart"}
        pt = transform(scan.edge.ll, p).centroid
        f = replay(pt.y, pt.x)
        return {
            "n": f["n"],
            "sixth_km": f["stations"][5]["km"],
            "floor_m": f["floor_m"],
            "r2": f["r2"],
            "status": "floor_near_miss" if f["n"] == 5 else scan.gate.floor_status(f),
        }

    old = read(US / "idwa110/inventory.json")
    excluded = {k: v["ids"] for k, v in old.items() if v["county"] == "Bear Lake"}
    excluded.update(
        {
            v["key"]: v["lots"]
            for v in read(US / "recovery121/layouts.json")
            if v["key"] == "A021-202"
        }
    )
    save(D / "excluded.json", excluded)
    result = {}
    for v in targets():
        name = v["window"]
        rank = v["rank"]
        z = np.load(W / (name + ".npy"), mmap_mode="r")
        t = Affine(*read(W / (name + ".affine")))

        def index(pt, t=t):
            x, y = (~t) * pt
            return int(y), int(x)

        actual = float(z[index(v["top"])] - z[index(v["bottom"])])
        r = result[str(rank)] = {"drop_m": actual, "expected_m": v["drop_m"]}
        if abs(actual - v["drop_m"]) > 1e-6:
            r["status"] = "DEM disagreement"
            print(rank, r)
            continue
        region = sh.MultiPoint([v["top"], v["bottom"]]).envelope.buffer(650).envelope
        ids = [k for k in nearby(region) if not lots[k]["public"]]
        p = sh.union_all([cut(k) for k in ids]).intersection(region)
        i, j = index([region.bounds[0], region.bounds[3]])
        I, J = index([region.bounds[2], region.bounds[1]])
        arr = np.asarray(z[i - 1 : I + 2, j - 1 : J + 2])
        tf = t * Affine.translation(j - 1, i - 1)
        path = None
        for x in scan.private.paths(
            arr,
            tf,
            private=p,
            source_sha256=scan.private.source_hash(p),
            min_drop=actual - 1e-6,
        ):
            if abs(x["drop_m"] - actual) > 1e-6:
                continue
            coords = scan.gate.rt.coords(tf, x["cells"], arr.shape).astype(int).tolist()
            if coords[0] == v["top"] and coords[-1] == v["bottom"]:
                path = sh.LineString(coords)
                r["line"] = coords
                break
        roots = sorted(
            k
            for k in ids
            if (
                cut(k).intersection(path).length > 0
                if path
                else any(cut(k).covers(sh.Point(v[n])) for n in ["top", "bottom"])
            )
        )
        r.update(
            lots=roots,
            route_m={k: cut(k).intersection(path).length for k in roots}
            if path
            else None,
        )
        extras = sorted({j for k in roots for j in neighbors(k)} - set(roots))
        r["extensions"] = extras
        r["roles"] = {
            k: ("return" if k in roots and path else "centroid_only")
            for k in roots + extras
        }
        r["single_fits"] = {k: fit(cut(k)) for k in roots}
        blocks = {lots[k]["block"] for k in roots}
        if not path:
            r["status"] = "trace unavailable"
        elif not roots or None in blocks:
            r["status"] = "ownership_unverified"
        elif len(blocks) > 1:
            r["status"] = "multiple records"
        elif len(roots) > 5:
            r["status"] = "over five lots"
        elif "Bannock-9015" in roots:
            r["status"] = "prior Bannock scope #779"
        elif any(
            {lots[k]["lot"] for k in roots} == set(group) for group in excluded.values()
        ):
            r["status"] = "covered (PR #691/#700)"
        else:
            block = sh.union_all([cut(k) for k in roots])
            f = fit(block)
            r.update(fit=f, status=f["status"])
            if f.get("floor_m") is not None:
                r["above_estimate_m"] = v["high_estimate_m"] - f["floor_m"]
                r["status"] = (
                    "upper rise below 50 m"
                    if v["upper_estimate_m"] < 50
                    else "upper high short"
                    if r["above_estimate_m"] < 150
                    else "pending native"
                )
        print(rank, roots, r["status"], r.get("above_estimate_m"), flush=True)
        save(D / "traces.json", result)
    save(D / "neighbors.json", contacts)
    save(D / "cuts.json", cuts)


def blocks():
    from functools import lru_cache

    import numpy as np
    from affine import Affine
    from snowrecon_extension119 import replay

    se.W = W
    lots = read(W / "lots")
    geom = {k: sh.from_wkb(v["shape"]) for k, v in lots.items()}
    traces = read(D / "traces.json")
    neighbors = read(D / "neighbors.json")
    cuts = read(D / "cuts.json")
    rows = {}

    @lru_cache(None)
    def retained(k):
        g = geom[k]
        p, metrics = se.permitted_footprint(
            g, se.public_layers(g, g.envelope.buffer(0.2).envelope)
        )
        cuts[k] = metrics
        return se.e.fs.polygon(p)

    @lru_cache(None)
    def roads(c):
        code = u.counties()[c][0]
        path = scan.CACHE / f"tl_2025_{code}_roads.zip"
        if not path.exists():
            path = W / path.name
        if not path.exists():
            return None
        with u.fiona.open("zip://" + str(path), include_fields=["MTFCC"]) as src:
            return sh.STRtree(
                [
                    transform(scan.edge.xy, sh.geometry.shape(r.geometry))
                    for r in src
                    if r.properties["MTFCC"] in ("S1100", "S1200", "S1400")
                ]
            )

    graph = defaultdict(set)
    for k, items in neighbors.items():
        for v in items:
            if v["same_record"] and v["edge_m"] > 0:
                graph[k].add(v["id"])
                graph[v["id"]].add(k)
    for v in targets():
        rank = str(v["rank"])
        trace = traces[rank]
        c = v["county"]
        name = v["window"]
        grid = np.load(W / (name + ".npy"), mmap_mode="r")
        t = Affine(*read(W / (name + ".affine")))
        for ids in sorted(
            scan.gate.groups(graph, trace["lots"]), key=lambda s: (len(s), s)
        ):
            if len(ids) > 3:
                continue
            key = "+".join(ids)
            if key in rows:
                rows[key]["ranks"].append(v["rank"])
                continue
            r = rows[key] = {"ranks": [v["rank"]], "status": "ownership_unverified"}
            if not all(lots[k]["block"] for k in ids):
                continue
            if any(
                {lots[k]["lot"] for k in ids} == set(group)
                for group in read(D / "excluded.json").values()
            ):
                r["status"] = "covered #651/#691/#700"
                continue
            if set(ids) == {"Bannock-9015", "Bannock-9477"}:
                r["status"] = "covered #779"
                continue
            assert len({lots[k]["block"] for k in ids}) == 1
            p = sh.union_all([retained(k) for k in ids])
            if p.geom_type != "Polygon" or not p.area:
                r["status"] = "empty or multipart"
                continue
            pt = transform(scan.edge.ll, p).centroid
            f = replay(pt.y, pt.x)
            r.update(
                n=f["n"],
                sixth_km=f["stations"][5]["km"],
                r2=f["r2"],
                status=scan.gate.floor_status(f),
            )
            if r["status"] != "qualified":
                continue
            x, y, X, Y = p.bounds
            j, i = (~t) * (x, Y)
            J, I = (~t) * (X, y)
            if min(i, j, grid.shape[0] - I, grid.shape[1] - J) < 55:
                r["status"] = "incomplete 10 m halo"
                continue
            i, j = int(i) - 53, int(j) - 53
            z = grid[i : int(I) + 55, j : int(J) + 55]
            tf = t * Affine.translation(j, i)
            if not np.isfinite(z).all():
                r["status"] = "10 m gap"
                continue
            mask = scan.gate.rt.geometry_mask([p], z.shape, tf, invert=True)
            if not mask.any():
                r["status"] = "no grid cell"
                continue
            hi = float(z[mask].max())
            route = next(
                scan.private.paths(
                    z, tf, private=p, source_sha256=scan.private.source_hash(p)
                ),
                None,
            )
            if not route:
                r["status"] = "no 15–25° connection"
                continue
            line = sh.LineString(scan.gate.rt.coords(tf, route["cells"], z.shape))
            r.update(
                high_estimate_m=hi,
                return_estimate_m=route["drop_m"],
                p90_m=route["drop_m"] * scan.RATIO["p90"],
                roles={k: line.intersection(retained(k)).length for k in ids},
            )
            tree = roads(c)
            end = sh.Point(line.coords[-1])
            r["mapped_road_m"] = (
                end.distance(tree.geometries[tree.nearest(end)]) if tree else None
            )
            r["upper_estimate_by_lot_m"] = {
                k: float(
                    z[
                        scan.gate.rt.geometry_mask(
                            [retained(k)], z.shape, tf, invert=True
                        )
                    ].max(initial=-1)
                )
                for k in ids
            }
            r["road_role"] = (
                "unverified"
                if tree is None
                else "no addition required"
                if r["mapped_road_m"] <= 1000
                else "unproven"
            )
            if min(r["roles"].values()) == 0:
                r["status"] = "centroid_only addition excluded"
                r["capacity_role"] = (
                    "not needed"
                    if key == "Bear Lake-2142+Bear Lake-5702"
                    else "unproven"
                )
                continue
            r.update(floor_m=f["floor_m"], estimated_margin_m=hi - f["floor_m"])
            if r["estimated_margin_m"] < 150:
                r["status"] = "estimated vertical short"
            elif r["p90_m"] < 150:
                r["status"] = "estimated return short"
            else:
                r["status"] = "native review"
        save(D / "blocks.json", rows)
    save(D / "cuts.json", cuts)
    from collections import Counter

    print(Counter(v["status"] for v in rows.values()))
    print([(k, v) for k, v in rows.items() if v["status"] == "native review"][:3])


def candidates():
    se.W = W
    shapes = {}
    for key, row in read(D / "blocks.json").items():
        if row["status"] != "native review":
            continue
        g = sh.from_wkb(read(W / "lots")[key]["shape"])
        p, cuts = se.permitted_footprint(
            g, se.public_layers(g, g.envelope.buffer(0.2).envelope)
        )
        assert cuts == read(D / "cuts.json")[key]
        shapes[key] = transform(scan.edge.ll, p)
    save(W / "shapes", {k: p.wkb_hex for k, p in shapes.items()})
    from .baker import get

    for k, p in shapes.items():
        data = get(
            k,
            se.k.r.c.a.e.a.route.TNM,
            bbox=",".join(map(str, p.buffer(0.001).bounds)),
            datasets="Digital Elevation Model (DEM) 1 meter",
            max=100,
            outputFormat="JSON",
        )
        if data:
            d = json.loads(data)
            print(k, d["total"], [v["downloadURL"] for v in d["items"]][:8])
    get(
        "tl_2025_16029_roads.zip",
        "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_16029_roads.zip",
    )
