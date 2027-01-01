"""Rank 122 first. All comparisons are scoped to this Montana site."""

from pathlib import Path
from unittest.mock import patch
import json, sys, datetime, hashlib
import snowrecon_mtfinish as m
from snowrecon_mtfinish import a, sh, np, rio, save, read

W = Path("/tmp/sra113")
D = Path("data/snowrecon_us_mt163")
DOC = Path("docs/snowrecon_us/report-ready")
P = read(m.D / "parcels.json")
rows = {
    r["rank"]: r
    for r in read(m.DOC / "summary.json")["ranks"]
    if r["status"].startswith("existing")
}
root = rows[122]["id"]
edges = [x["id"] for x in P[root]["contacts"] if x["length_m"] > 0 and x["same_block"]]
ids = list(
    dict.fromkeys(
        [root, *edges, *[i for r in rows.values() for i in r["id"].split("+")]]
    )
)


def init():
    W.mkdir(exist_ok=True)
    a.W = m.W = W
    m.groups = ids


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def catalog():
    for key, q in [
        ("ski", '"ski" AND "special use" AND "forest"'),
        ("permits", 'owner:USFSEnterprise AND "special use"'),
        ("county", '"Broadwater" AND "roads"'),
        ("winter", '"Montana" AND "plow"'),
    ]:
        d = a.request(
            "https://www.arcgis.com/sharing/rest/search", dict(q=q, num=60, f="json")
        )
        save(
            W / key,
            [
                [x["title"], x["url"]]
                for x in d["results"]
                if x.get("url") and x["type"] in ("Feature Service", "Map Service")
            ],
        )


def screen():
    a.geom(ids)
    m.resort()
    m.survey("43")
    a.layers(ids)


def grid():
    info = m.source(122)[1]
    assert all(
        x["land"] == "unresolved"
        and not any(
            x[t]
            for t in [
                "control_match",
                "operator_match_exact",
                "club_code",
                "subdivision_trigger",
            ]
        )
        for x in read(W / "rule10").values()
    )
    if not (W / "block.npy").exists():
        z, _ = a.grid(info)
        assert a.digest(z) == info["sha256"]
        np.save(W / "block.npy", z)
        save(W / "block.info", info)


def meta():
    from snowrecon_access_rights import MAPS

    services = dict(
        permit=read(W / "ski")[0][1],
        winter=MAPS["MDT"][0],
        dnrc="https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0",
    )
    for name, url in services.items():
        j = a.request(url, dict(f="json"))
        print(
            name,
            url,
            str(j.get("layers"))[:320],
            str(j.get("extent"))[:175],
            flush=True,
        )
        if name == "permit":
            url += "/" + str(j["layers"][0]["id"])
            j = a.request(url, dict(f="json"))
        print(
            str(j.get("description"))[:135],
            [
                f["name"]
                for f in j.get("fields", [])
                if not name == "dnrc"
                or any(
                    x in f["name"].lower()
                    for x in ("plat", "cos", "legal", "subdiv", "survey", "county")
                )
            ][:45],
            flush=True,
        )
        save(W / (name + ".url"), url)
    g = a.shape(root)
    print(
        [
            (code, c)
            for code, (c, p) in a.nw.n.county_shapes().items()
            if g.intersects(p)
        ],
        flush=True,
    )


def sales():
    import snowrecon_sale_title as st

    with patch.object(st, "DAY", now()[:10]):
        sources, out = st.sales(
            [
                dict(
                    id=i, geometry=sh.geometry.mapping(a.shape(i)), lots=[i], state="MT"
                )
                for i in ids
            ]
        )
    save(
        W / "sales",
        dict(
            date=now(),
            sources=[
                {k: v[k] for k in ("file", "refreshed", "sha256")} for v in sources
            ],
            checks={
                i: dict(
                    result=x["result"],
                    listed_count=x["listed_count"],
                    within250=len(x["matches"]),
                )
                for i, x in out.items()
            },
        ),
    )


def check_names():
    import re

    src = read(W / "dnrc.url")
    flags = {}
    for i in ids:
        d = a.request(
            src + "/query",
            dict(
                where=f"PARCELID='{i}'",
                outFields="LegalDescriptionShort,CertificateOfSurvey,Subdivision",
                returnGeometry="false",
                f="json",
            ),
        )
        (v,) = d["features"]
        flags[i] = {
            k: (
                "unresolved"
                if not val
                else (
                    "match"
                    if re.search(
                        r"\b(ski|resort|club|alpine|snowboard)\b", str(val), re.I
                    )
                    else "no_match"
                )
            )
            for k, val in v["attributes"].items()
        }
    save(W / "names", flags)
    url = read(W / "permit.url")
    j = a.request(
        url + "/query",
        dict(
            f="geojson",
            where="1=1",
            outFields="OBJECTID",
            outSR=4326,
            geometry="-115,44,-107,49",
            geometryType="esriGeometryEnvelope",
            inSR=4326,
        ),
    )
    assert not j.get("exceededTransferLimit")
    shapes = [sh.make_valid(sh.geometry.shape(q["geometry"])) for q in j["features"]]
    print("permits", len(shapes), flush=True)
    f = a.nw.n.w.projector(-111)[0]
    save(
        W / "permit",
        dict(
            source=url,
            features=len(shapes),
            gaps={
                i: min(
                    (
                        a.transform(f, a.shape(i)).distance(a.transform(f, p))
                        for p in shapes
                    ),
                    default=None,
                )
                for i in ids
            },
        ),
    )


def layouts():
    return list(
        dict.fromkeys(
            [r["id"] for r in rows.values()]
            + ["+".join(sorted([root, i])) for i in edges]
        )
    )


def measure():
    from snowrecon_rank_nw import measure as evaluate

    info = read(W / "block.info")
    z = np.load(W / "block.npy", mmap_mode="r")
    assert a.digest(z) == info["sha256"]
    x, y, X, Y = info["bounds"]
    keys = layouts()
    assert len(keys) <= 10
    for idx, k in enumerate(keys):
        path = W / ("layout" + str(idx))
        if path.exists():
            continue
        assert a.continuous(k.split("+"))
        g = a.retained(k)
        fit = a.gate.site_fit(g)
        job = a.nw.n.row(k, g)
        epsg, p, _ = a.rt.project(job)
        assert epsg == info["epsg"] and sh.box(x, y, X, Y).covers(p.buffer(5))
        l, b, r, h = p.buffer(55).bounds
        row = max(0, int((Y - h) // 3) * 3)
        col = max(0, int((l - x) // 3) * 3)
        sub = z[
            row : int(np.ceil((Y - b) / 3)) * 3, col : int(np.ceil((r - x) / 3)) * 3
        ]
        t = rio.Affine(1, 0, x + col, 0, -1, Y - row)
        roads = a.nw.n.roads(g, g.centroid.x)
        with patch.object(a.nw, "snow", lambda _: fit):
            v = evaluate(W, k, g, sub, t, roads)
        assert v["missing"] == 0
        line = v["routes"]["return"]["line"]["polyline"]
        f, inv, _ = a.nw.n.w.projector(g.centroid.x)
        base = a.transform(f, sh.Point(line[-1]))
        connector = sh.shortest_line(base, roads)
        v.update(
            id=k,
            road_from_stop_m=connector.length,
            connector=list(a.transform(inv, connector).coords),
            rank=next((i for i, r in rows.items() if r["id"] == k), None),
        )
        if idx == 0 or not v["rank"]:
            v["stops"] = a.stops(
                *a.route_grid(sub, t, epsg),
                p,
                a.segments(roads),
                fit["floor_m"] or np.inf,
            )
        print(
            idx,
            k,
            v["return_m"],
            connector.length,
            v.get("days"),
            v.get("vertical_m"),
            flush=True,
        )
        save(path, v)


def discovery():
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin
    import re

    for key, q in [
        ("perm2", '"ski area" AND "permit"'),
        ("forest", '"Helena" AND "special use"'),
        ("mdt", '"Broadwater County" AND "road"'),
        ("cos", '"Montana" AND "survey" AND "plats"'),
    ]:
        d = a.request(
            "https://www.arcgis.com/sharing/rest/search", dict(q=q, num=100, f="json")
        )
        save(
            W / key,
            [
                [x["title"], x["url"]]
                for x in d["results"]
                if x.get("url") and x["type"] in ("Feature Service", "Map Service")
            ],
        )
    url = read(W / "permit.url")
    j = a.request(
        url + "/query", dict(where="1=1", returnExtentOnly="true", outSR=4326, f="json")
    )
    save(W / "extent", j.get("extent", {}))
    for name, url in [
        ("broadwater", "https://www.broadwatercountymt.gov/"),
        ("glo", "https://glorecords.blm.gov/"),
        ("usfs", "https://www.fs.usda.gov/r01/helena-lewisclark/maps-guides"),
        ("edw", "https://apps.fs.usda.gov/arcx/rest/services/EDW?f=json"),
    ]:
        try:
            if name == "edw":
                d = a.request(url)
                print(
                    [
                        x["name"]
                        for x in d["services"]
                        if re.search("ski|special|permit|sudl", x["name"], re.I)
                    ]
                )
            else:
                html = a.request(url, raw=True)
                if name == "broadwater":
                    save(
                        W / "county_links",
                        [
                            urljoin(url, x["href"])
                            for x in BeautifulSoup(html, "html.parser").select(
                                "a[href]"
                            )
                            if re.search(
                                "road|mainten|snow|gis|map|transport",
                                x.get_text(),
                                re.I,
                            )
                        ],
                    )
        except Exception as ex:
            print(name, type(ex).__name__)
        save(W / (name + ".http"), dict(url=url, http=a.records()[-1].get("http")))


def link(pair=False):
    prior = rows[122]
    t = rio.Affine(*prior["route_transform"][:6])
    xy = a.rt.coords(
        t, np.array([prior["stops"]["longest"]["stop_cell"]]), tuple(prior["shape"])
    )[0]
    g = a.retained(root)
    roads = a.nw.n.roads(g, g.centroid.x)
    if pair:
        v = read(W / "layout8")
        g = a.retained(v["id"])
        _, p, _ = a.rt.project(a.nw.n.row(v["id"], g))
        x, y, X, Y = read(W / "block.info")["bounds"]
        l, b, r, h = p.buffer(55).bounds
        x += int((l - x) // 3) * 3
        Y -= int((Y - h) // 3) * 3
        t = rio.Affine(3, 0, x, 0, -3, Y)
        xy = a.rt.coords(
            t,
            np.array([v["stops"]["best"]["stop_cell"]]),
            (int(np.ceil((Y - b) / 3)), int(np.ceil((r - x) / 3))),
        )[0]
    line = sh.shortest_line(sh.Point(xy), roads)
    print("line", line.length, xy, flush=True)
    gap = (v["stops"]["best"] if pair else prior["stops"]["longest"])["road_m"]
    assert abs(line.length - gap) < 1e-8
    f, inv, _ = a.nw.n.w.projector(g.centroid.x)
    assert a.transform(f, g).covers(line)
    lot = edges[1] if pair else root
    assert a.transform(f, a.retained(lot)).covers(line)
    save(
        W / ("crossing_pair" if pair else "crossing"),
        dict(
            start_m=0,
            end_m=gap,
            lot=lot,
            block=P[root]["block"],
            line=list(a.transform(inv, line).coords),
            legal="no_record_found",
            winter="unresolved",
        ),
    )
    return line


def access(pair=False):
    from snowrecon_access_rights import MAPS
    from snowrecon_winter_access import LAYERS

    line = link(pair)
    f, inv, _ = a.nw.n.w.projector(-111)
    routes = "https://gis.mtmdt.us/server/rest/services/MDTGIS/Routes/MapServer/"
    layers = {
        k: (MAPS[k][0], "1=1") for k in ("usfs", "mvum", "gtlf", "limited", "row")
    }
    layers.update(
        MDT_on=(routes + "0", "1=1"),
        MDT_off=(routes + "1", "1=1"),
        plow=LAYERS["MDT"][:2],
    )
    inventory = read(DOC.parent / "county-roads/sources.json")["counties"][
        "Broadwater"
    ]["road_inventory"]["url"].split("?")[0]
    layers["framework"] = (inventory, "1=1")
    dest = W / ("pair_roads" if pair else "roads")
    results = read(dest) if dest.exists() else {}
    for name, (url, where) in layers.items():
        if name in results:
            continue
        if name in ("usfs", "mvum") and pair:
            results[name] = dict(
                source=url, error="USFS service timed out during root check"
            )
            continue
        q = dict(
            geometry=",".join(map(str, a.transform(inv, line.buffer(1500)).bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            outSR=4326,
            where=where,
            spatialRel="esriSpatialRelIntersects",
            returnZ="false",
            returnM="false",
            f="geojson",
            outFields="",
        )
        r = results[name] = dict(source=url, where=where, checked=now())
        for attempt in range(2):
            try:
                d = a.request(url + "/query", q)
                if d.get("error"):
                    r["error"] = d["error"]["code"]
                    break
                assert not d.get("exceededTransferLimit") and not d.get(
                    "properties", {}
                ).get("exceededTransferLimit")
                v = [
                    a.transform(f, sh.make_valid(sh.geometry.shape(x["geometry"])))
                    for x in d["features"]
                    if x.get("geometry")
                ]
                r.update(
                    features=len(v),
                    gap_m=min((line.distance(p) for p in v), default=None),
                    overlap_m=line.intersection(sh.union_all(v)).length,
                )
                break
            except Exception as e:
                code = getattr(getattr(e, "response", None), "status_code", None)
                if code == 504 and not attempt:
                    continue
                r["error"] = code or type(e).__name__
                break
        print(name, r, flush=True)
        save(W / ("pair_roads" if pair else "roads"), results)


def stations():
    import snowrecon_id80 as idaho
    import osmium as osm
    from snowrecon_mt59_screen import identity, fields
    from snowrecon_dd_west import classify

    parcel = a.transform(a.edge.xy, a.shape(root))
    areas = sorted(
        [
            (parcel.distance(g), g)
            for label, g in idaho.maps()
            if parcel.distance(g) < 70000
        ],
        key=lambda v: v[0],
    )
    assert areas[0][0] > 25000
    pbf = Path.home() / ".cache/snowrecon/us-controls/montana.pbf"
    stations = []
    for n in osm.FileProcessor(str(pbf), osm.osm.NODE).with_filter(
        osm.filter.TagFilter(("aerialway", "station"))
    ):
        if not n.location.valid():
            continue
        pt = sh.Point(n.location.lon, n.location.lat)
        if any(q.distance(a.transform(a.edge.xy, pt)) < 2500 for _, q in areas):
            stations.append(
                (pt, n.tags.get("aerialway:access", "unknown"), n.tags.get("ele"))
            )
    print("station count", len(stations), [x[1:] for x in stations], flush=True)
    url = read(W / "dnrc.url") + "/query"

    def fetch(**kwargs):
        d = a.request(
            url, dict(f="json", outFields=fields, returnGeometry="false", **kwargs)
        )
        assert not d.get("exceededTransferLimit")
        return [x["attributes"] for x in d["features"]]

    (item,) = fetch(where=f"PARCELID='{root}'")
    ref = identity(item)
    assert all(ref)
    out = []
    for distance, q in areas:
        near = sorted(
            [
                (q.distance(a.transform(a.edge.xy, p)), p, access)
                for p, access, _ in stations
                if q.distance(a.transform(a.edge.xy, p)) < 2500
            ],
            key=lambda v: (v[2] != "entry", v[0]),
        )
        for gap, p, access in near[:2]:
            values = fetch(
                where="1=1",
                geometry=f"{p.x},{p.y}",
                geometryType="esriGeometryPoint",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
            )
            for v in values:
                pair = identity(v)
                out.append(
                    dict(
                        feature_distance_m=distance,
                        station_gap_m=gap,
                        access=access,
                        recorded_class=classify(pair[0] or ""),
                        name_match=ref[0] == pair[0] if pair[0] else None,
                        mail_match=ref[1] == pair[1] if pair[1] else None,
                    )
                )
    save(
        W / "bases",
        dict(
            comparisons=out,
            trigger_count=sum(x[0] <= 25000 for x in areas),
            pbf=hashlib.sha256(pbf.read_bytes()).hexdigest(),
        ),
    )


def oregon():
    for idx in range(10, 22):
        root_dir = W / "or"
        if any(
            (root_dir / (name + str(idx))).exists()
            for name in ("timeout", "error", "tnm")
        ):
            continue
        try:
            a.oregon(idx, idx + 1)
        except a.requests.RequestException as exc:
            save(root_dir / ("error" + str(idx)), type(exc).__name__)
    records = []
    for i, r in enumerate(read(m.DOC / "summary.json")["oregon"], 10):
        path = W / "or" / r["id"]
        if path.exists():
            data = read(path)
            assert not data["additional"]
            status = (
                "catalog unchanged"
                if data["products"]
                == [
                    m.load("data/snowrecon_us_warners96/layouts.json")[r["id"]]["usgs"][
                        "tiles"
                    ][0]["url"]
                ]
                else "catalog needs verification"
            )
        else:
            path = W / "or" / ("timeout" + str(i))
            if path.exists():
                status = "HTTP 504"
            else:
                path = W / "or" / ("error" + str(i))
                status = read(path)
        records.append(
            dict(
                number=i + 1,
                id=r["id"],
                timestamp=datetime.datetime.fromtimestamp(
                    path.stat().st_mtime, datetime.timezone.utc
                ).isoformat(),
                response=status,
                status="pending lidar",
                reason=r["reason"],
                missing=r["native_missing"],
                required=r["native_required"],
            )
        )
    save(W / "oregon", records)


def travel():
    with patch.object(m, "groups", layouts()):
        m.travel()


def more():
    for key, q in [
        ("roadbasic", '"RoadBasic" OR "National Forest System Roads"'),
        ("mvum", '"Motor Vehicle Use Map" AND "Montana"'),
        ("sup", '"special use permits" AND "USFS"'),
        ("mtpermit", '"ski area" AND "Montana" AND "boundary"'),
        ("forestski", '"ski" AND "Helena-Lewis"'),
        ("eases", '"conservation easements" AND "Montana"'),
    ]:
        d = a.request(
            "https://www.arcgis.com/sharing/rest/search", dict(q=q, num=70, f="json")
        )
        save(
            W / ("query" + key),
            [
                [x["title"], x["url"]]
                for x in d["results"]
                if x.get("url") and x["type"] in ("Feature Service", "Map Service")
            ],
        )
    url = read(W / "perm2")[16][1]
    j = a.request(url, dict(f="json"))
    print(str(j.get("layers"))[:220], str(j.get("fullExtent"))[:200], flush=True)


def sources():
    for key in ["mvum", "eases"]:
        url = read(W / ("query" + key))[0][1]
        j = a.request(url, dict(f="json"))
        print(key, [(v["id"], v["name"]) for v in j["layers"]], flush=True)
        for layer in j["layers"]:
            if key == "mvum" or "ease" in layer["name"].lower():
                src = url + "/" + str(layer["id"])
                v = a.request(src, dict(f="json"))
                print(src, [x["name"] for x in v.get("fields", [])][:30], flush=True)
    for key in ["ski", "perm2"]:
        url = read(W / key)[0 if key == "ski" else 16][1] + (
            "/1" if key == "ski" else "/0"
        )
        d = a.request(
            url + "/query",
            dict(where="1=1", returnExtentOnly="true", outSR=4326, f="json"),
        )
        save(W / ("extent" + key), dict(url=url, extent=d.get("extent")))


def overlays():
    import snowrecon_easement_wa as ce
    from snowrecon_sale_title import PLSS

    f, inv, _ = a.nw.n.w.projector(-111)
    union = sh.union_all([a.retained(i) for i in ids])
    results = {}
    for name, url in [
        ("NCED", ce.NCED),
        ("MSL", ce.STATE),
        ("cadastral", read(W / "queryeases")[0][1] + "/0"),
        ("MT_roads", read(W / "querymvum")[0][1] + "/0"),
        ("PLSS", PLSS),
    ]:
        area = union.envelope.buffer(0.025 if name == "MT_roads" else 0.0001)
        obj = a.request(
            url + "/query",
            dict(
                f="geojson",
                geometry=",".join(map(str, area.bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                outSR=4326,
                spatialRel="esriSpatialRelIntersects",
                where="1=1",
                returnZ="false",
                returnM="false",
                outFields="",
            ),
        )
        assert not obj.get("exceededTransferLimit") and not obj.get(
            "properties", {}
        ).get("exceededTransferLimit")
        parts = [
            a.transform(f, sh.make_valid(sh.geometry.shape(x["geometry"])))
            for x in obj["features"]
            if x.get("geometry")
        ]
        features = sh.union_all(parts)
        r = results[name] = dict(url=url, count=len(parts))
        if name == "MT_roads":
            r["access"] = {}
            for j in ["crossing", "crossing_pair"]:
                path = a.transform(f, sh.LineString(read(W / j)["line"]))
                r["access"][j] = dict(
                    overlap_m=path.intersection(features).length,
                    gap_m=path.distance(features) if parts else None,
                )
        elif name == "PLSS":
            r["lots"] = {
                i: sum(
                    int(a.transform(f, a.shape(i)).intersection(p).area > 0)
                    for p in parts
                )
                for i in ids
            }
        else:
            r["coverage_m2"] = a.transform(f, union).intersection(features).area
            r["lines"] = {}
            for j in range(10):
                v = read(W / ("layout" + str(j)))
                r["lines"][v["id"]] = {
                    mode: a.transform(
                        f, sh.LineString(v["routes"][mode]["line"]["polyline"])
                    )
                    .intersection(features)
                    .length
                    for mode in ["cat", "return"]
                }
        print(name, len(parts), str(r)[:260], flush=True)
        save(W / "overlays", results)


def maps(layouts=None):
    from PIL import Image, ImageDraw
    from scipy.ndimage import gaussian_filter

    f = a.nw.n.w.projector(-111)[0]
    x, y, X, Y = read(W / "block.info")["bounds"]
    dem = np.load(W / "block.npy", mmap_mode="r")
    for n in layouts or [0, 1, 8]:
        v = layouts[n] if layouts else read(W / ("layout" + str(n)))
        g = a.retained(v["id"])
        p = a.transform(f, g)
        l, b, r, h = map(round, p.buffer(55).bounds)
        z = dem[Y - h : Y - b, l - x : r - x]
        dy, dx = np.gradient(gaussian_filter(z, 4))
        shade = np.clip(
            (0.78 + dx * 0.9 - dy * 0.8) / np.sqrt(1 + dy * dy + dx * dx), 0.18, 1.15
        )
        img = Image.fromarray(
            np.uint8(
                np.clip(shade[:, :, None] * [193, 215, 196] + [23, 24, 20], 0, 255)
            )
        )
        draw = ImageDraw.Draw(img)

        def line(q, color, width):
            for part in sh.get_parts(q):
                if part.geom_type in ("LineString", "LinearRing") and not part.is_empty:
                    draw.line(
                        [(xx - l, h - yy) for xx, yy in part.coords],
                        fill=color,
                        width=width,
                        joint="curve",
                    )

        roads = a.nw.n.roads(g, g.centroid.x)
        scale = max(1, round((r - l) / 1700))
        for i in v["id"].split("+"):
            line(a.transform(f, a.retained(i)).boundary, "#255d49", 7 * scale)
        line(roads.intersection(sh.box(l, b, r, h)), "#ffffff", 14 * scale)
        line(roads.intersection(sh.box(l, b, r, h)), "#574c45", 7 * scale)
        for key, col in [
            ("cat", "#184bb8"),
            ("return", "#c73a17"),
            ("connector", "#711f82"),
        ]:
            points = (
                v["connector"]
                if key == "connector"
                else v["routes"][key]["line"]["polyline"]
            )
            path = a.transform(f, sh.LineString(points))
            assert p.buffer(0.01).covers(path)
            line(path, "#ffffff", 21 * scale)
            line(path, col, 13 * scale)
        img.thumbnail((990, 1200), Image.Resampling.LANCZOS)
        img.save(DOC / f"mt-43159405-{n}.webp", quality=87)


def publish():
    checked = read(W / "survey43")
    resort = read(W / "rule10")
    names = read(W / "names")
    owners = read(W / "types")
    blocks = {k: v["block"] for k, v in checked.items()}
    for k, v in checked.items():
        flags = resort[k]
        flags["resort_exact"] = flags.pop("operator_match_exact")
        assert not any(
            flags[j]
            for j in [
                "resort_exact",
                "control_match",
                "club_code",
                "subdivision_trigger",
            ]
        )
        assert flags["land"] == "unresolved" and not v["operating_intersections"]
        v.update(
            rule10=flags,
            plat=names[k],
            recorded_class=owners[k],
            boundary=read(W / "layer" / k)["checks"],
        )
        for c in v["contacts"]:
            c["reason"] = (
                "point only"
                if not c["length_m"]
                else (
                    "different or incomplete identity"
                    if not c["same_block"]
                    else (
                        "included in comparisons"
                        if c["id"] in ids
                        else "outer edge · ten-replay cap"
                    )
                )
            )
    save(D / "parcels.json", checked)
    variants = []
    overlay = read(W / "overlays")
    for j, k in enumerate(layouts()):
        v = read(W / ("layout" + str(j)))
        lots = k.split("+")
        assert v["id"] == k and a.same_block(lots, blocks) and a.continuous(lots)
        assert v["fit"]["status"] == "qualified" and v["missing"] == 0
        assert all(v["routes"][s]["clear"] for s in ["cat", "return"])
        assert all(
            overlay[src]["lines"][k][s] == 0
            for src in ("NCED", "MSL", "cadastral")
            for s in ("cat", "return")
        )
        rank = v["rank"]
        gap = (
            v.get("stops", {}).get("best", {}).get("road_m")
            if v.get("stops", {}).get("best")
            else None
        )
        if rank:
            prior = rows[rank]
            assert prior["paired"]["retained"]["drop_m"] == v["return_m"]
            gap = prior["paired"]["retained"]["road_m"]
            v["prior_days"] = prior["prior"]["days"]
        assert abs(gap - v["road_from_stop_m"]) < 1e-7
        v["road_from_stop_m"] = gap
        v["travel"] = read(W / "travel")[k]
        v["nearest_operating_m"] = min(resort[i]["gap_m"] for i in lots)
        v["retained_parent"] = root
        v["matched_count"] = len(set(blocks[i] for i in lots))
        v["easement_m"] = {
            s: max(overlay[src]["lines"][k][s] for src in ("NCED", "MSL", "cadastral"))
            for s in ("cat", "return")
        }
        for mode, route in v["routes"].items():
            if route["line"]:
                route["line"].pop("grade_deg", None)
                if j not in (0, 1, 8) or mode == "tracked":
                    route["line"].pop("polyline", None)
        variants.append(v)

    def eligible(v):
        return (
            v["vertical_m"] >= 150
            and v["days"] >= 3
            and v["road_from_stop_m"] <= 1000
            and v["return_m"] >= 150
            and v["routes"]["cat"]["clear"]
            and v["routes"]["return"]["clear"]
        )

    best = max((v for v in variants if eligible(v)), key=lambda v: v["days"])
    original = max(
        (v for v in variants if v["rank"] and eligible(v)), key=lambda v: v["days"]
    )
    assert best == variants[8] and original["rank"] == 124
    save(
        D / "layouts.json",
        dict(
            replayed=variants,
            selected=best["id"],
            original=original["id"],
            alternative129=rows[129]["paired"]
            | dict(
                longest=rows[129]["stops"]["longest"],
                floor_m=rows[129]["fit"]["floor_m"],
            ),
        ),
    )
    save(
        D / "sources.json",
        {
            key: read(W / key)
            for key in (
                "sales",
                "bases",
                "extentperm2",
                "extentski",
                "permit",
                "roads",
                "pair_roads",
                "crossing",
                "crossing_pair",
                "overlays",
                "glo.http",
                "broadwater.http",
                "usfs.http",
                "edw.http",
                "oregon",
                "block.info",
            )
        },
    )
    archive = read(DOC.parent / "review84/review.json")["comparison"]
    save(
        D / "historical.json",
        {
            k: {
                t: v.get(t)
                for t in ("days", "vertical_m", "return_m", "cat", "descent", "land")
            }
            for k, v in archive.items()
            if set(best["id"].split("+")) <= set(k.split("+")) and v.get("days")
        },
    )
    ref = "31a15cab3288512fb5e68797888ccf5e948e76b3"
    raw = (DOC / "ravalli/stop-100.json").read_bytes()
    assert (
        hashlib.sha256(raw).hexdigest()
        == "4f8b8240c5639e2c321cc67d770999f69e709c0d202e8cc3e4a1dcad1302f2d5"
    )
    compare = json.loads(raw)
    assert (
        compare["best"]["drop_m"],
        compare["best"]["road_m"],
        compare["within"],
    ) == (163.6060791015625, 359.27110475571095, 45)
    logs = a.records()
    total = sum(r["bytes"] for r in logs)
    assert total < 2**30
    assert json.loads((W / "s2").read_text().splitlines()[-1]) == read(
        Path("data/s2p90/control.json")
    )
    save(
        D / "run.json",
        dict(
            controls=read(W / "controls"),
            ravalli=dict(
                pin=ref,
                sha256=hashlib.sha256(raw).hexdigest(),
                drop_m=compare["best"]["drop_m"],
                road_m=compare["best"]["road_m"],
                within=compare["within"],
            ),
            total_bytes=total,
            minimum_free_bytes=min(r["before"] for r in logs),
            by_host={
                h: sum(r["bytes"] for r in logs if r["host"] == h)
                for h in sorted(set(x["host"] for x in logs))
            },
        ),
    )


def stops():
    # Read the recorded stop cells on the same 3 m grid, without another search.
    z = np.load(W / "block.npy", mmap_mode="r")
    info = read(W / "block.info")
    for j in (0, 7, 8, 9):
        path = W / ("layout" + str(j))
        v = read(path)
        g = a.retained(v["id"])
        epsg, p, _ = a.rt.project(a.nw.n.row(v["id"], g))
        x, y, X, Y = info["bounds"]
        l, b, r, h = p.buffer(55).bounds
        row = max(0, int((Y - h) // 3) * 3)
        col = max(0, int((l - x) // 3) * 3)
        sub = z[
            row : int(np.ceil((Y - b) / 3)) * 3, col : int(np.ceil((r - x) / 3)) * 3
        ]
        t = rio.Affine(1, 0, x + col, 0, -1, Y - row)
        dem, _ = a.route_grid(sub, t, epsg)
        for name in ("closest", "best"):
            item = v["stops"][name]
            item.update(
                start_m=float(dem.flat[item["start_cell"]]),
                bottom_m=float(dem.flat[item["stop_cell"]]),
            )
            assert item["start_m"] - item["bottom_m"] == item["drop_m"]
        print(
            j,
            v["stops"]["closest"]["start_m"],
            v["stops"]["best"]["start_m"],
            v["fit"]["floor_m"],
        )
        save(path, v)


def report():
    from html import escape

    data = read(D / "layouts.json")
    evidence = read(D / "sources.json")
    parcels = read(D / "parcels.json")
    v = data["replayed"]
    names = [
        "122",
        "124",
        "126",
        "127",
        "128",
        "129",
        "130",
        "05 + 06",
        "05 + 32",
        "05 + 33",
    ]
    md = []
    html = []

    def section(title):
        md.append("## " + title)
        html.append("<h2>" + escape(title) + "</h2>")

    def paragraph(t):
        md.append(t)
        html.append("<p>" + escape(t) + "</p>")

    def table(head, body):
        body = [[str(x) for x in row] for row in body]
        md.append(
            "\n".join(
                "| " + " | ".join(row) + " |"
                for row in [head, ["---"] * len(head), *body]
            )
        )
        html.append(
            "<table><thead><tr>"
            + "".join("<th>" + escape(k) + "</th>" for k in head)
            + "</tr></thead><tbody>"
            + "".join(
                "<tr>"
                + "".join(
                    '<td data-label="' + escape(label) + '">' + escape(x) + "</td>"
                    for label, x in zip(head, row)
                )
                + "</tr>"
                for row in body
            )
            + "</tbody></table>"
        )

    import snowrecon_broadwater115 as update

    choices = update.options(read(update.D / "layouts.json"))
    title = "Terrain gates met (clear tracks, steep review on five lots) · open: access, winter service, title, sale, resort ties and avalanche exposure"
    # The requested headline is shared by the two formats.
    md.append("# " + title)
    html.append(
        "<header><small>SnowRecon · Broadwater County, Montana</small><h1>Broadwater · Section 05</h1><p>"
        + title
        + "</p></header><main>"
    )
    paragraph(
        "One recorded ranch block. The three-lot option keeps the northern return and adds capacity. The five-lot alternative adds steep ground. Neither layout has verified public passage or winter service from the stop."
    )
    html.append(
        '<nav id="options"></nav><div class="legend">North up · <b>Cat track</b> · <b>Descent</b> · <b>Road gap</b> · Grey roads · Green parcel edges</div>'
    )
    for j, label in [
        ("primary", "Primary · 3 lots"),
        ("alternative", "Steep review · 5 lots"),
        (0, "Rank 122"),
        (8, "Northern pair"),
        (1, "Rank 124"),
    ]:
        r = choices[j] if j in choices else v[j]
        key = r["id"]
        image = f"mt-43159405-{j}.webp"
        md.append(
            "### " + label + " · " + key + "\n\n[Terrain and routes](" + image + ")"
        )
        html.append(
            f'<article data-key="{key}" data-label="{label}"><img alt="Native lidar hillshade and mapped routes for {label}" src="{image}"><div><small>{label}</small><h3>{key.replace("+"," + ")}</h3><dl>'
        )
        for term, val in [
            ("Return", str(r["return_m"]) + " m"),
            (
                "Road from stop",
                str(r["stop_road_m"] if j in choices else r["road_from_stop_m"]) + " m",
            ),
            ("Vertical above floor", str(r["vertical_m"]) + " m"),
            ("Capacity", str(r["days"]) + " days"),
            ("Accessible ski area", str(r["gates"]["floor"]["ski_ac"]) + " acres"),
            (
                "Avalanche source",
                str(r["exposure"]["avalanche_exposure"]["area_m2"]) + " m²",
            ),
        ]:
            html.append(f"<dt>{term}</dt><dd>{val}</dd>")
        html.append('</dl><nav class="actions"></nav></div></article>')
    from snowrecon_corners117 import tables as freeze_tables
    freeze_tables(section, paragraph, table)
    link = "../../../data/snowrecon_us_corners117/freeze.json"
    md.append(f"[Withdrawal code and sources]({link})")
    html.append(f'<a href="{link}">Withdrawal code and sources</a>')
    update.tables(section, paragraph, table)
    for slug in ("evidence", "results", "flow", "run"):
        link = "../../../data/snowrecon_us_broadwater116/" + slug + ".json"
        md.append(f"[Final {slug}]({link})")
        html.append(f'<a href="{link}">Final {slug}</a>')
    for slug in ("evidence", "layouts", "flow", "run"):
        link = "../../../data/snowrecon_us_broadwater115/" + slug + ".json"
        md.append(f"[Updated {slug}]({link})")
        html.append(f'<a href="{link}">Updated {slug}</a>')
    html.append(
        "<details><summary>Earlier comparisons and controls · original 20 replays</summary>"
    )
    section("Earlier comparison · queue status superseded above")
    paragraph(
        "The single parcel has 1.36401392177277 m of vertical margin. Rank 124 gives the highest capacity among the seven original layouts. Its fresh footprint yields 6.224866127581905 days versus 6.221049954703143 previously. The two-lot northern comparison increases vertical to 287.75584795196164 m. Its larger avalanche source requires review."
    )
    from snowrecon_broadwater114 import tables

    tables(section, paragraph, table)
    for slug in ("results", "inventory", "parcels", "evidence"):
        link = "../../../data/snowrecon_us_broadwater114/" + slug + ".json"
        md.append(f"[Block {slug}]({link})")
        html.append(f'<a href="{link}">Block {slug}</a>')
    section("Rule 10 · Resort and club checks")
    table(
        ["Check", "Result", "Source and limit"],
        [
            [
                "Operating area",
                "no_match",
                "Pinned OpenSkiMap. No trigger within 25 km. Nearest feature 57427.05328114654 m from 05 and 56120.04810393933 m from the pair.",
            ],
            [
                "Base parcels",
                "no_match",
                "DNRC full identity and mailing comparison in memory at four mapped lift stations for two nearby operating areas. Two entry stations, two station roles unknown. Leaseholders may differ.",
            ],
            [
                "Entity and club",
                "no_match",
                "Operating names, IRS eo_mt.csv club comparison and Yellowstone Club controls. No direct match.",
            ],
            [
                "Development or improvements",
                "no_match",
                "No cadastral subdivision, building, high-value or resort wording flag on the eight checked site lots.",
            ],
            [
                "COS and plats",
                "unresolved",
                "No survey or subdivision name returned. No independent plat-name confirmation.",
            ],
            [
                "USFS ski permits",
                "unresolved",
                "No local polygon distance available. The two candidate GIS layers cover Oregon and Colorado. USFS EDW timed out. No zero distance assigned.",
            ],
            [
                "Indirect affiliation",
                "unresolved",
                "Parent companies, developer LLCs, operating leases and private club control remain unverified.",
            ],
        ],
    )
    section("Rules 1 and 6 · Rank 122 neighbours")
    paragraph(
        "The same cadastral export supplied both sides of each edge. A matching full identity gives an opaque block. A corner alone cannot connect lots. The #668 check retained small overlaps and removed only intersections over 5 m wide or deep. All eight site lots retain the checked edges."
    )
    near = []
    for c in parcels[root]["contacts"]:
        k = c["id"]
        if c["length_m"] > 0 and c["same_block"]:
            q = next(r for r in v if set(r["id"].split("+")) == {root, k})
            result = f"{q['return_m']} m return · {q['days']} days · {q['road_from_stop_m']} m to road"
        else:
            result = (
                "Point contact only"
                if c["length_m"] == 0
                else "Different block. No combined access assumed."
            )
        near.append([k, c["length_m"], "yes" if c["same_block"] else "no", result])
    table(["Adjacent parcel", "Edge m", "Same block", "Pair result"], near)
    paragraph(
        "The northern 32 pair adds return and capacity. The 06 pair adds capacity. Neither 08 nor 33 improves the original. No pair shortens the gap at the longest qualifying return. The 33 pair misses vertical by 11.93355928838037 m. The single parcel remains available."
    )
    paragraph(
        "The original ten-replay comparison covers seven original layouts and three extra pairs. All contacts on the eight lots are in the parcel ledger. See the expanded survey above for additional neighbours. Earlier larger combinations reached 21.356328998705408 days on five lots in review84. Their endpoint distances and access have not been rechecked here. Selection is limited to this run."
    )
    section("Variant measurements · native 1 m lidar")
    paragraph(
        "USGS Montana Phase 5 D23 grid hash verified. Required cells include a 5 m buffer with no missing elevations. The route grid is 3 m. Each retained footprint has its own GHCN station fit. No discretion applied. The selected return can end below the floor."
    )
    table(
        ["Layout", "Lots", "Return m", "Road m", "Vertical m", "Capacity days"],
        [
            [
                names[i],
                r["id"].replace("+", " + "),
                r["return_m"],
                r["road_from_stop_m"],
                r["vertical_m"],
                r["days"],
            ]
            for i, r in enumerate(v)
        ],
    )
    table(
        ["Layout", "Stations", "Fit r²", "Floor m", "Required cells", "Missing"],
        [
            [
                names[i],
                r["fit"]["n"],
                r["fit"]["r2"],
                r["fit"]["floor_m"],
                r["required"],
                r["missing"],
            ]
            for i, r in enumerate(v)
        ],
    )
    paragraph(
        "Rank 129’s 180.778564453125 m alternative starts at 1922.4854736328125 m below its 2112.3603513126022 m floor. Retain the route starting at 2212.20654296875 m. On the northern pair, the 224.04833984375 m return starts at 2297.571044921875 m. A different 150.6748046875 m line starts at 2359.47265625 m and ends 17.81254879553771 m from a road. It has no separate capacity, cat or access determination."
    )
    section("Rule 4 · Steep terrain and avalanche review")
    paragraph(
        "All ten cat tracks and descents avoid sustained sections above 35°. Steepness on adjoining land is a warning. D8 source area above the return is screening evidence. Avalanche safety remains unresolved."
    )
    table(
        [
            "Layout",
            "Share above 35°",
            "Longest steep m",
            "Cat m",
            "Descent m",
            "Source m²",
        ],
        [
            [
                names[i],
                str(r["steep_pct"]) + "%",
                r["steep_max_run_m"],
                r["routes"]["cat"]["line"]["length_m"],
                r["routes"]["return"]["line"]["length_m"],
                r["exposure"]["avalanche_exposure"]["area_m2"],
            ]
            for i, r in enumerate(v)
        ],
    )
    section("Rule 7 · Land and access")
    table(
        ["Check", "Evidence"],
        [
            [
                "Recorded block",
                "One matching block per layout. Ranch entity inferred. Title and beneficial control unresolved.",
            ],
            [
                "Deed and exchange",
                "BLM PLSS located the parcels. GLO portal reachable, no verified patent match. MLRS acquisition and sale layers and the USFS exchange screen returned no intersections. Deed terms, mineral reservations and unrecorded exchanges unknown.",
            ],
            [
                "Conservation",
                "No mapped overlap on NCED, Montana state conservation, cadastral or PAD-US layers. Each cat track and descent intersects 0 m of mapped easement. Holder and terms unknown. No easement land was clipped.",
            ],
            [
                "Sale",
                evidence["sales"]["date"][:10]
                + " UTC. No parcel or listing point within 250 m in the USA listings and two Redfin snapshots. Current sale status unknown.",
            ],
            [
                "County and forest",
                "Broadwater County inventory and winter list page HTTP 403. Forest map page HTTP 403. Live USFS roads and MVUM timed out. Montana forest roads layer checked separately.",
            ],
        ],
    )
    table(
        [
            "Route",
            "Crossed lot",
            "Segment m",
            "Montana framework gap m",
            "Forest road gap m",
            "Right",
            "Winter",
        ],
        [
            [
                label,
                evidence[c]["lot"],
                "0–" + str(evidence[c]["end_m"]),
                evidence[q]["framework"]["gap_m"],
                evidence["overlays"]["MT_roads"]["access"][c]["gap_m"],
                "no_record_found",
                "unresolved",
            ]
            for label, c, q in [
                ("Original seven", "crossing", "roads"),
                ("Northern pair", "crossing_pair", "pair_roads"),
            ]
        ],
    )
    paragraph(
        "The following findings apply only to the straight gaps, each inside its stated parcel. There is no verified driveway or right beyond the endpoint. MDT on-system, off-system and active winter service layers, BLM public and limited routes and MLRS right-of-way checks found no intersecting grant or service. Earlier county-road evidence flags grant terms and 5.59 km of unknown winter coverage farther out. No record found does not establish that no right exists."
    )
    section("Rule 9 · Straight-line travel in km")
    table(
        [
            "Layout",
            "Airstrip",
            "Public",
            "Airline",
            "Major",
            "Town",
            "City 50k",
            "City 100k",
        ],
        [
            [names[i]]
            + [
                r["travel"][k]
                for k in [
                    "strip",
                    "public",
                    "airline",
                    "major",
                    "town",
                    "city50k",
                    "city100k",
                ]
            ]
            for i, r in enumerate(v)
        ],
    )
    section("Oregon · 12 single retries")
    paragraph(
        "Every layout remains pending lidar. No replacement for the two required independent DOGAMI controls. The known native tile has no usable cells on these footprints. Failed requests leave current catalog coverage unresolved."
    )
    table(
        ["Row", "UTC", "TNM", "Prior missing / required cells"],
        [
            [
                r["number"],
                r["timestamp"],
                r["response"],
                str(r["missing"]) + " / " + str(r["required"]),
            ]
            for r in evidence["oregon"]
        ],
    )
    for k in ("layouts", "parcels", "historical", "sources", "run"):
        link = "../../../data/snowrecon_us_mt163/" + k + ".json"
        md.append(f"[{k.title()}]({link})")
        html.append(f'<a href="{link}">{k.title()}</a>')
    html.append("</details>")
    (DOC / "mt-43159405-163.md").write_text("\n\n".join(md) + "\n")
    template = Path("scripts/mt163.html.in").read_text()
    import snowrecon_dossiers as dossiers

    page = DOC / "mt-43159405-163.html"
    page.write_text(template.replace("<!--content-->", "\n".join(html)))
    dossiers.broadwater()
    dossiers.install(page)


if __name__ == "__main__":
    init()
    ops = [
        catalog,
        screen,
        meta,
        check_names,
        discovery,
        more,
        sources,
        stations,
        grid,
        measure,
        stops,
        sales,
        access,
        overlays,
        travel,
        maps,
        oregon,
        a.controls,
        publish,
        report,
    ]
    for op in sys.argv[1:]:
        if op == "pair":
            access(True)
        else:
            {fn.__name__: fn for fn in ops}[op]()
