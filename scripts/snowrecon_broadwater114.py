"""Broadwater evidence and positive-edge extensions."""

import json
import snowrecon_mt163 as s
from snowrecon_mt163 import a, m, sh, np, rio, save, read, Path, patch, now

W = Path("/tmp/sra114")
D = Path("data/snowrecon_us_broadwater114")


def init():
    s.W = W
    s.init()


old = read(s.D / "layouts.json")["replayed"]
sources = read(s.D / "sources.json")


def get(url, params=None, raw=False):
    for i in range(2):
        try:
            return a.request(url, params, raw=raw)
        except Exception as e:
            code = (
                getattr(getattr(e, "response", None), "status_code", None)
                or type(e).__name__
            )
            if code not in [504, "SSLError"] or i:
                return {"failure": code}


def discover():
    for key, q in [
        ("managed", '"Montana" "Managed Areas"'),
        ("patent", "BLM land patents Montana"),
        ("mvum", '"Motor Vehicle Use" owner:USFSEnterprise'),
        ("exchange", '"Land Exchange" forest service'),
    ]:
        v = get(
            "https://www.arcgis.com/sharing/rest/search", dict(q=q, num=50, f="json")
        )
        save(
            W / key,
            [
                [x["title"], x["url"]]
                for x in v.get("results", [])
                if x.get("url") and "Service" in x["type"]
            ],
        )


def sale():
    out = []
    for url in [
        "https://www.landwatch.com/montana-land-for-sale/broadwater-county",
        "https://www.land.com/Broadwater-County-MT/all-land/",
        "https://www.realtor.com/realestateandhomes-search/Broadwater-County_MT/type-land",
        "https://www.zillow.com/broadwater-county-mt/land/",
    ]:
        b = get(url, raw=True)
        if isinstance(b, bytes):
            import re

            clean = re.sub(r"<[^>]+>", " ", b.decode("utf8", "ignore"))

            result = dict(
                bytes=len(b),
                matches=[
                    i for i, j in enumerate([s.root, s.edges[1]]) if j.encode() in b
                ],
                county="broadwater" in clean.lower(),
            )
        else:
            result = b
        out.append(dict(url=url, date=now(), **result))
        save(W / "sale", out)


f, inv, _ = a.nw.n.w.projector(-111)
pair = old[8]["id"]


def query(url, box, fields="", where="1=1"):
    d = get(
        url + "/query",
        dict(
            geometry=",".join(map(str, box.bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            outSR=4326,
            where=where,
            outFields=fields,
            returnZ="false",
            returnM="false",
            f="geojson",
            spatialRel="esriSpatialRelIntersects",
        ),
    )
    if (
        "features" not in d
        or d.get("exceededTransferLimit")
        or d.get("properties", {}).get("exceededTransferLimit")
    ):
        raise ValueError(str(d.get("error", d.get("failure", "transfer limit")))[:110])
    return [
        (
            a.transform(f, sh.make_valid(sh.geometry.shape(x["geometry"]))),
            x["properties"],
        )
        for x in d["features"]
        if x.get("geometry")
    ]


def desk():
    import snowrecon_sale_title as st
    from snowrecon_glo import snapshot
    from snowrecon_canopy109 import TCC

    g = a.retained(pair)
    out = {}
    for name, url in [
        (
            "Managed Areas",
            next(
                u
                for t, u in read(W / "managed")
                if t.startswith("Montana Managed Areas (")
            ),
        ),
        ("MLRS ROW", sources["roads"]["row"]["source"]),
        ("PLSS", st.PLSS),
        ("MDT_on", sources["roads"]["MDT_on"]["source"]),
        ("MDT_off", sources["roads"]["MDT_off"]["source"]),
        ("plow", sources["roads"]["plow"]["source"]),
        ("MT_roads", sources["overlays"]["MT_roads"]["url"]),
    ]:
        item = out[name] = dict(url=url, date=now())
        try:
            parts = query(
                url,
                g.envelope.buffer(
                    0.001 if name in ("Managed Areas", "MLRS ROW", "PLSS") else 0.12
                ),
                (
                    "PLSSID,FRSTDIVNO"
                    if name == "PLSS"
                    else "CC_LOS_ID" if name == "plow" else ""
                ),
                sources["roads"]["plow"]["where"] if name == "plow" else "1=1",
            )
            item["count"] = len(parts)
            if name == "PLSS":
                data = snapshot()
                for i in pair.split("+"):
                    sec = [
                        v
                        for p, v in parts
                        if p.intersection(a.transform(f, a.shape(i))).area > 0
                    ]
                    item[i] = dict(
                        sections=len(sec),
                        snapshot=data["checked_on"],
                        matches=sum(
                            any(
                                r["PLSSID"].startswith("MT20" + t + rng)
                                and int(r["FRSTDIVNO"]) == int(sn)
                                for r in sec
                            )
                            for k, v in data["cases"].items()
                            if k.startswith("MT")
                            for pm, t, rng, sn in v.get("sections", [])
                            if sn.isdigit()
                        ),
                    )
                print(sec, flush=True)
            elif name in ("Managed Areas", "MLRS ROW"):
                geom = sh.union_all([p for p, v in parts])
                for i in pair.split("+"):
                    item[i] = geom.intersection(a.transform(f, a.shape(i))).area
                for j in [0, 8]:
                    item[str(j)] = [
                        geom.intersection(
                            a.transform(
                                f,
                                sh.LineString(
                                    old[j]["routes"][mode]["line"]["polyline"]
                                ),
                            )
                        ).length
                        for mode in ["cat", "return"]
                    ]
            else:
                save(W / name, [[p.wkb_hex, v] for p, v in parts])
        except Exception as e:
            item["error"] = str(e)[:110]
        print(name, item, flush=True)
        save(W / "desk", out)
    for j in [0, 8]:
        v = old[j]
        line = a.transform(f, sh.LineString(v["routes"]["return"]["line"]["polyline"]))
        x, y, X, Y = map(int, np.round(line.buffer(850).bounds))
        args = dict(
            bbox=",".join(map(str, [x, y, X, Y])),
            bboxSR=32612,
            imageSR=32612,
            size=f"{X-x},{Y-y}",
            format="tiff",
            pixelType="U8",
            interpolation="RSP_NearestNeighbor",
            time="1719792000000",
            renderingRule=json.dumps(dict(rasterFunction="None")),
            f="image",
        )
        b = get(TCC + "/exportImage", args, True)
        if isinstance(b, bytes) and b[:2] in [b"II", b"MM"]:
            (W / f"tree{j}.tif").write_bytes(b)
        else:
            print(str(b)[:120])
        info = get(
            TCC + "/query",
            dict(
                f="json",
                time=args["time"],
                geometry=",".join(map(str, line.centroid.coords[0])),
                geometryType="esriGeometryPoint",
                inSR=32612,
                returnGeometry="false",
                outFields="beginyear,endyear",
            ),
        )
        out[f"canopy{j}"] = dict(
            url=TCC,
            date=now(),
            years=[z["attributes"] for z in info.get("features", [])],
        )
        save(W / "desk", out)


dnrc = "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0"


def verify():
    from snowrecon_mt59_screen import identity, fields

    g = a.retained(pair)
    managed = query(
        read(W / "desk")["Managed Areas"]["url"],
        g,
        "MA_TYPE,INSTTYPE,UNITTYPE,GAP_Sts,Des_Tp",
    )
    d = [
        dict(category=v, area_m2=p.intersection(a.transform(f, g)).area)
        for p, v in managed
    ]
    print(d, flush=True)
    records = get(
        dnrc + "/query",
        dict(
            where="PARCELID IN (" + ",".join(map(repr, pair.split("+"))) + ")",
            outFields=fields + ",CertificateOfSurvey,Subdivision,LegalDescriptionShort",
            returnGeometry="false",
            f="json",
        ),
    )
    rec = [x["attributes"] for x in records["features"]]
    assert (
        len(rec) == 2 and all(identity(rec[0])) and identity(rec[0]) == identity(rec[1])
    )
    import re

    save(
        W / "verify",
        dict(
            date=now(),
            managed=d,
            source=dnrc,
            distinct_complete_records=len(set(identity(i) for i in rec)),
            lots={
                v["PARCELID"]: dict(
                    cos=bool(v["CertificateOfSurvey"]),
                    subdivision=bool(v["Subdivision"]),
                    trigger=bool(
                        re.search(
                            r"\b(ski|resort|club|lift|condo|plat)\b",
                            str(
                                [
                                    v[k]
                                    for k in (
                                        "CertificateOfSurvey",
                                        "Subdivision",
                                        "LegalDescriptionShort",
                                    )
                                ]
                            ),
                            re.I,
                        )
                    ),
                )
                for v in rec
            },
        ),
    )


def other_pages():
    out = []
    for url in [
        "https://www.landsearch.com/properties/broadwater-county-mt",
        "https://www.redfin.com/county/1831/MT/Broadwater-County/land",
        "https://www.landandfarm.com/search/montana/broadwater-county-land-for-sale/",
        "https://www.montanalandmagazine.com/land-for-sale/",
    ]:
        b = get(url, raw=True)
        if isinstance(b, bytes):
            import re

            clean = " ".join(
                re.sub(r"<[^>]+>", " ", b.decode("utf8", "ignore")).split()
            )

            result = dict(
                bytes=len(b),
                matches=[i for i, j in enumerate(pair.split("+")) if j.encode() in b],
                county="broadwater" in clean.lower(),
            )
        else:
            result = b
        out.append(dict(url=url, date=now(), **result))
        save(W / "more", out)


def window(k):
    g = a.retained(k)
    epsg, p, _ = a.rt.project(a.nw.n.row(k, g))
    x, y, X, Y = read(W / "block.info")["bounds"]
    assert sh.box(x, y, X, Y).covers(p.buffer(5)), p.bounds
    l, b, r, h = p.buffer(55).bounds
    row = max(0, int((Y - h) // 3) * 3)
    col = max(0, int((l - x) // 3) * 3)
    z = np.load(W / "block.npy", mmap_mode="r")[
        row : int(np.ceil((Y - b) / 3)) * 3, col : int(np.ceil((r - x) / 3)) * 3
    ]
    return g, p, z, rio.Affine(1, 0, x + col, 0, -1, Y - row)


def flow(layouts=None):
    import snowrecon_exposure as ex
    from rasterio.features import geometry_mask

    for j, v in (layouts or {0: old[0], 8: old[8]}).items():
        g, p, z, t = window(v["id"])
        line = a.transform(f, sh.LineString(v["routes"]["return"]["line"]["polyline"]))
        target = geometry_mask([line.buffer(50, quad_segs=64)], z.shape, t, invert=True)
        mask = geometry_mask([p], z.shape, t, invert=True)
        angle = ex.slope(z, 1)
        dest = ex.flow(z, target)
        ix = np.flatnonzero(mask & ex.band(angle) & target.ravel()[dest])
        y, x = np.divmod(dest.flat[ix], z.shape[1])
        d = sh.line_locate_point(line, sh.points(t.c + x + 0.5, t.f - y - 0.5))
        loc = sh.line_interpolate_point(line, d)
        drop = (
            z.flat[ix]
            - z[(t.f - sh.get_y(loc)).astype(int), (sh.get_x(loc) - t.c).astype(int)]
        )
        entry = z.flat[ix] - z[y, x]
        ok = drop > 0
        ix = ix[ok]
        d = d[ok]
        drop = drop[ok]
        entry = entry[ok]
        assert len(ix) == v["exposure"]["avalanche_exposure"]["area_m2"], len(ix)
        gy, gx = np.gradient(z)
        aspect = np.degrees(np.arctan2(-gx.flat[ix], gy.flat[ix])) % 360
        with rio.open(W / f"tree{j}.tif") as src:
            assert src.crs.to_epsg() == 32612
            y, x = np.divmod(ix, z.shape[1])
            tree = np.array(
                [i[0] for i in src.sample(zip(t.c + x + 0.5, t.f - y - 0.5))]
            )
            assert tree.max() <= 100
        out = []
        for start in range(0, int(line.length) + 1, 50):
            use = (d >= start) & (d < start + 50)
            item = dict(
                start=start, end=min(start + 50, line.length), cells=int(use.sum())
            )
            if use.any():
                slope = angle.flat[ix[use]]
                item.update(
                    slope_deg=list(
                        map(float, [slope.min(), slope.mean(), slope.max()])
                    ),
                    aspect=np.bincount(
                        ((aspect[use] + 22.5) % 360 // 45).astype(int), minlength=8
                    ).tolist(),
                    canopy_pct=float(tree[use].mean()),
                    entry_m=float(entry[use].max()),
                    route_m=float(drop[use].max()),
                )
            out.append(item)
        print(j, len(ix), entry.max(), drop.max(), flush=True)
        save(W / f"flow{j}", out)


def roads():
    import heapq, collections

    g = a.retained(pair).envelope.buffer(0.135)
    lines = []
    with a.nw.n.w.fiona.open(
        "zip://" + str(a.nw.n.w.CACHE / "tl_2025_30007_roads.zip")
    ) as src:
        for v in src.filter(bbox=g.bounds):
            if v.properties["MTFCC"] in ["S1100", "S1200", "S1400"]:
                lines.extend(
                    (p, v.properties["MTFCC"])
                    for p in sh.get_parts(a.transform(f, sh.geometry.shape(v.geometry)))
                )
    layers = {
        k: sh.union_all([sh.from_wkb(x) for x, _ in read(W / k)])
        for k in ["MDT_on", "MDT_off", "plow", "MT_roads"]
    }
    graph = collections.defaultdict(list)
    for p, kind in lines:
        for u, v in zip(p.coords, list(p.coords)[1:]):
            graph[u].append((v, kind))
            graph[v].append((u, kind))
    for j, key in [(0, "crossing"), (8, "crossing_pair")]:
        seg = sources[key]
        pt = sh.Point(f(*seg["line"][-1]))
        edge = min(lines, key=lambda e: e[0].distance(pt))[0]
        from shapely.ops import substring

        queue = []
        for end in [0, edge.length]:
            sub = substring(edge, edge.project(pt), end)
            heapq.heappush(queue, (sub.length, tuple(sub.coords[-1]), list(sub.coords)))
        seen = set()
        while queue:
            dist, u, path = heapq.heappop(queue)
            if u in seen:
                continue
            seen.add(u)
            if sh.Point(u).distance(layers["MDT_on"]) < 10 and any(
                c == "S1200" for v, c in graph[u]
            ):
                break
            for v, c in graph[u]:
                if v not in seen:
                    heapq.heappush(
                        queue, (dist + sh.Point(u).distance(sh.Point(v)), v, path + [v])
                    )
        else:
            print("no connection", j, len(seen))
            continue
        line = sh.LineString(path)
        print(
            j,
            dist,
            pt.distance(edge),
            [
                (k, geom.distance(sh.Point(u)), geom.distance(line))
                for k, geom in layers.items()
            ],
            flush=True,
        )
        save(W / f"path{j}", line.wkb_hex)


def crossings():
    from shapely.ops import substring
    from snowrecon_access_rights import MAPS
    from snowrecon_mt59_screen import identity, fields

    raw = {j: sh.from_wkb(read(W / f"path{j}")) for j in (0, 8)}
    area = a.transform(inv, sh.union_all(list(raw.values())).envelope.buffer(50))
    parcels = query(dnrc, area, "PARCELID")
    layers = {
        k: sh.union_all([sh.from_wkb(x) for x, _ in read(W / k)])
        for k in ["MDT_on", "MDT_off", "MT_roads"]
    }
    for k in ["row", "gtlf", "limited"]:
        layers[k] = sh.union_all([p for p, v in query(MAPS[k][0], area)])
    plow = [(sh.from_wkb(x), v["CC_LOS_ID"]) for x, v in read(W / "plow")]
    ids = {
        v["PARCELID"]
        for p, v in parcels
        if any(p.intersects(line) for line in raw.values())
    } | set(pair.split("+"))
    result = get(
        dnrc + "/query",
        dict(
            where="PARCELID IN (" + ",".join(map(repr, sorted(ids))) + ")",
            outFields=fields,
            returnGeometry="false",
            f="json",
        ),
    )
    codes = {
        v["attributes"]["PARCELID"]: identity(v["attributes"])
        for v in result["features"]
    }
    assert set(codes) == ids
    for j, line in raw.items():
        end = min(
            line.project(pt) for pt in sh.get_parts(line.intersection(layers["MDT_on"]))
        )
        line = substring(line, 0, end)
        seg = sources["crossing_pair" if j else "crossing"]
        gap = seg["end_m"]
        rows = [
            dict(
                start=0,
                end=gap,
                lot="B" if j else "A",
                same=True,
                kind="unbuilt connector",
            )
        ]
        cuts = {0.0, line.length}
        for p, v in parcels:
            for sub in sh.get_parts(p.intersection(line)):
                if sub.length:
                    cuts.update(
                        line.project(sh.Point(c))
                        for c in [sub.coords[0], sub.coords[-1]]
                    )
        for lo, hi in zip(sorted(cuts), sorted(cuts)[1:]):
            if hi <= lo:
                continue
            matches = [
                v["PARCELID"]
                for p, v in parcels
                if p.covers(line.interpolate((lo + hi) / 2))
            ]
            key = matches[0] if len(matches) == 1 else None
            lot = (
                (
                    "A"
                    if key == s.root
                    else (
                        "B"
                        if key == s.edges[1]
                        else "X" + str(sorted(ids).index(key) + 1)
                    )
                )
                if key
                else "unresolved"
            )
            rows.append(
                dict(
                    start=gap + lo,
                    end=gap + hi,
                    lot=lot,
                    same=bool(key and codes[key] == codes[s.root]),
                    kind="TIGER S1400",
                )
            )
        level = min(plow, key=lambda t: t[0].distance(sh.Point(line.coords[-1])))
        rec = dict(
            date=now(),
            crossings=rows,
            mdt_level=level[1],
            plow_gap_m=level[0].distance(sh.Point(line.coords[-1])),
            overlap_m={k: line.intersection(p).length for k, p in layers.items()},
            length=line.length,
            approach=gap + line.length,
        )
        print(j, len(rows), str(rec)[-300:], flush=True)
        save(W / f"chain{j}", rec)


prior = {
    r["rank"]: r
    for r in read(m.DOC / "summary.json")["ranks"]
    if r["rank"] in (123, 125, 131, 132)
}


def parents():
    for j, i in [(0, 0), (1, 8)]:
        v = read(W / f"layout{j}")
        for k in ["id", "days", "vertical_m", "return_m", "fit", "exposure"]:
            assert v[k] == old[i][k], k
        assert v["stops"]["best"]["road_m"] == old[i]["stops"]["best"]["road_m"]
        assert read(W / f"chain{i}") and read(W / f"flow{i}")


def extend():
    parents()
    ring = read(W / "survey43")
    extra = [
        v["id"]
        for v in ring[s.edges[1]]["contacts"]
        if v["same_block"] and v["length_m"] > 0 and v["id"] not in s.ids
    ]
    assert len(extra) == 2
    m.groups = s.ids + extra
    a.geom(extra)
    m.resort()
    m.survey("43")
    a.layers(extra)
    for k in extra:
        print(k, window(k)[1].bounds)


def plan():
    from itertools import combinations
    from rasterio.features import geometry_mask

    parents()
    survey = read(W / "survey43")
    base = set(pair.split("+"))
    ring = {
        v["id"]
        for k in base
        for v in survey[k]["contacts"]
        if v["length_m"] > 0 and v["same_block"]
    } - base
    assert len(ring) == 5
    target = {str(n): sorted(set(v["id"].split("+")) | base) for n, v in prior.items()}
    allsets = set(tuple(v) for v in target.values())
    for r in range(1, 6):
        for lots in combinations(sorted(ring | base), r):
            if base.intersection(lots) and a.continuous(lots):
                allsets.add(lots)
    ranking = []
    high = {}
    for k in set().union(*allsets):
        g, p, z, t = window(k)
        high[k] = float(np.nanmax(z[geometry_mask([p], z.shape, t, invert=True)]))
    for lots in sorted(allsets):
        k = "+".join(lots)
        g = a.retained(k)
        fit = a.gate.site_fit(g)
        assert a.continuous(lots) and a.same_block(
            lots, {i: v["block"] for i, v in survey.items()}
        )
        rank = [n for n, v in target.items() if list(lots) == v]
        vertical = (
            max(high[i] for i in lots) - fit["floor_m"] if fit["floor_m"] else None
        )
        ranking.append(
            dict(
                id=k,
                targets=rank,
                upper_m=vertical,
                area_m2=a.transform(f, g).area,
                fit=fit,
            )
        )

    def order(r):
        lots = r["id"].split("+")
        return (
            not bool(r["targets"]),
            not base.issubset(lots),
            len(lots) > 3,
            -(r["upper_m"] or -1),
            -r["area_m2"],
            r["id"],
        )

    keys = [s.root, pair]
    for r in sorted(ranking, key=order):
        k = r["id"]
        if k in keys:
            r["reason"] = "parent control"
        elif k in s.layouts():
            r["reason"] = "previous comparison"
        elif r["upper_m"] is None:
            r["reason"] = "no own R0"
        elif len(keys) >= 20:
            r["reason"] = "pending lidar · 20 replay cap"
        else:
            keys.append(k)
            r["reason"] = "extension"
    save(W / "ranking", ranking)
    save(W / "keys", keys)
    print(len(ranking), keys, flush=True)


def replay():
    parents()
    assert (
        a.digest(np.load(W / "block.npy", mmap_mode="r"))
        == read(W / "block.info")["sha256"]
    )
    for i, k in enumerate(read(W / "keys")):
        path = W / f"result{i}"
        if path.exists():
            continue
        g, p, z, t = window(k)
        fit = a.gate.site_fit(g)
        roads = a.nw.n.roads(g, g.centroid.x)
        with patch.object(a.nw, "snow", lambda _: fit):
            v = read(W / f"layout{i}") if i < 2 else a.nw.measure(W, k, g, z, t, roads)
        assert not v["missing"]
        dem, aff = a.route_grid(z, t, 32612)
        if i >= 2:
            v["stops"] = a.stops(dem, aff, p, a.segments(roads), fit["floor_m"])
        best = v["stops"]["best"] or v["stops"]["inside"]
        start = float(dem.flat[best["start_cell"]])
        v.update(
            id=k,
            start_m=start,
            stop_road_m=best["road_m"],
            stop_return_m=best["drop_m"],
        )
        print(
            i,
            k,
            v["return_m"],
            best["drop_m"],
            start - fit["floor_m"],
            v["days"],
            v["vertical_m"],
            v["assessment"],
            flush=True,
        )
        save(path, v)
    with patch.object(m, "groups", read(W / "keys")):
        m.travel()


def approach():
    from shapely.ops import substring
    from snowrecon_access_rights import MAPS

    lines = {
        j: substring(
            sh.from_wkb(read(W / f"path{j}")), 0, read(W / f"chain{j}")["length"]
        )
        for j in [0, 8]
    }
    area = a.transform(inv, sh.union_all(list(lines.values())).envelope.buffer(60))
    grants = query(MAPS["row"][0], area, "BLM_PROD,CSE_DISP")
    for j, line in lines.items():
        chain = read(W / f"chain{j}")
        offset = chain["crossings"][0]["end"]
        for i, r in enumerate(chain["crossings"]):
            r.update(
                winter="unknown",
                right="no_record_found",
                block="43-5" if r["same"] else "different or incomplete",
            )
            if i == 0:
                r["kind"] = "straight gap"
                r["records"] = []
                continue
            sub = substring(line, max(0, r["start"] - offset), r["end"] - offset)
            r["records"] = [
                dict(
                    product=v["BLM_PROD"],
                    status=v["CSE_DISP"],
                    length_m=sub.intersection(p).length,
                )
                for p, v in grants
                if sub.intersection(p).length > 0
            ]
        save(W / f"access{j}", chain)
        print(j, chain["crossings"][-1], flush=True)
    with patch.object(
        a.nw.n.access,
        "centers",
        lambda rows: {
            k: {"stop": z["line"][0]}
            for k, z in sources.items()
            if k in ["crossing", "crossing_pair"]
        },
    ):
        data = a.nw.n.access.build(Path.home() / ".cache/snowrecon/story/access", [])
    save(W / "endpoints", {k: a.nw.n.travel(data, k) for k in data["plots"]})


def public():
    urls = [
        "https://hallhall.com/ranches-for-sale/montana/",
        "https://fayranches.com/ranches-for-sale/montana/",
        "https://www.swanlandco.com/properties/montana/",
    ]
    import re

    out = []
    for u in urls:
        b = get(u, raw=True)
        if isinstance(b, bytes):
            t = " ".join(re.sub("<[^>]*>", " ", b.decode("utf8", "ignore")).split())

            result = dict(
                bytes=len(b),
                matches=[i for i, j in enumerate(pair.split("+")) if j.encode() in b],
                county_mentions=t.lower().count("broadwater"),
                locality_mentions=t.lower().count("townsend"),
            )
        else:
            result = b
        out.append(dict(url=u, date=now(), **result))
        save(W / "broker", out)


def find_maps():
    for k, q in [
        ("national", '"Motor Vehicle Use Map" roads USFS'),
        ("local", '"Helena" "Motor Vehicle Use" Montana'),
        ("permit114", '"Ski" "Special Use" Montana'),
    ]:
        d = get(
            "https://www.arcgis.com/sharing/rest/search", dict(q=q, num=80, f="json")
        )
        save(
            W / k,
            [[x["title"], x["url"]] for x in d.get("results", []) if x.get("url")],
        )


def forest():
    lines = [sh.from_wkb(read(W / f"path{j}")) for j in [0, 8]]
    area = a.transform(inv, sh.union_all(lines).envelope.buffer(50))
    out = {}
    for k in ["mvum", "usfs"]:
        url = sources["roads"][k]["source"]
        try:
            v = query(url, area)
            geom = sh.union_all([p for p, _ in v])
            res = dict(
                count=len(v),
                length_m=[line.intersection(geom).length for line in lines],
            )
        except Exception as e:
            res = dict(error=type(e).__name__, detail=str(e)[:50])
        out[k] = dict(date=now(), url=url, **res)
        save(W / "forest", out)


def tiger():
    area = a.transform(
        inv,
        sh.union_all(
            [sh.from_wkb(read(W / f"path{j}")) for j in [0, 8]]
        ).envelope.buffer(50),
    )
    with a.nw.n.w.fiona.open(
        "zip://" + str(a.nw.n.w.CACHE / "tl_2025_30007_roads.zip")
    ) as src:
        local = sh.union_all(
            [
                a.transform(f, sh.geometry.shape(v.geometry))
                for v in src.filter(bbox=area.bounds)
                if v.properties["MTFCC"] == "S1400"
            ]
        )
    for j in [0, 8]:
        line = sh.from_wkb(read(W / f"path{j}"))
        assert line.difference(local.buffer(0.01)).length == 0


def evaluate(start, floor, road, days, drop, vertical, relief):
    if floor is None or start < floor:
        return "floor failure"
    if road > 1000 or days < 3:
        return "road or capacity failure"
    gaps = [150 - x for x in (drop, vertical, relief) if x < 150]
    if not gaps:
        return "thresholds met"
    return "M1 review only" if len(gaps) == 1 and gaps[0] <= 5 else "terrain shortfall"


def publish():
    from check_snowrecon_story import safe
    import snowrecon_sale_title as st
    import hashlib

    D.mkdir(exist_ok=True)
    parents()
    checked = read(W / "survey43")
    rule = read(W / "rule10")
    for k, r in checked.items():
        flags = rule[k]
        flags["resort_exact"] = flags.pop("operator_match_exact")
        assert not any(
            flags[key]
            for key in [
                "control_match",
                "resort_exact",
                "club_code",
                "subdivision_trigger",
            ]
        )
        assert not r["operating_intersections"] and not any(r["checks"].values())
        r.update(
            rule10=flags,
            recorded_class=read(W / "types")[k],
            boundary=read(W / "layer" / k)["checks"],
        )
    keys = read(W / "keys")
    aliases = {
        k: chr(65 + i)
        for i, k in enumerate(dict.fromkeys(pair.split("+") + sorted(checked)))
    }

    def code(k):
        return "+".join(sorted(aliases[i] for i in k.split("+")))

    ranking = read(W / "ranking")
    for r in ranking:
        r["code"] = code(r["id"])
    rows = []
    for j, k in enumerate(keys):
        v = read(W / f"result{j}")
        assert v["id"] == k and v["stop_return_m"] == v["return_m"]
        assert v["fit"]["status"] == "qualified" and all(
            v["routes"][mode]["clear"] for mode in ("cat", "return")
        )
        v["outcome"] = evaluate(
            v["start_m"],
            v["fit"]["floor_m"],
            v["stop_road_m"],
            v["days"],
            v["return_m"],
            v["vertical_m"],
            v["relief_m"],
        )
        v["travel"] = read(W / "travel")[k]
        v["code"] = code(k)
        v["steep_review"] = v.pop("assessment") == "steep terrain review"
        v.pop("road_m")
        v.pop("road_from_stop_m", None)
        v["gates"]["road"] = dict(
            value=v["stop_road_m"],
            threshold=1000,
            margin=1000 - v["stop_road_m"],
            **{"pass": v["stop_road_m"] <= 1000},
        )
        rows.append(v)
    before = {}
    for n, r in prior.items():
        after = next(u for u in ranking if str(n) in u["targets"])
        item = r["paired"]["retained"]
        before[str(n)] = dict(
            code=code(r["id"]),
            return_m=item["drop_m"],
            stop_road_m=item["road_m"],
            vertical_m=r["prior"]["vertical_m"],
            days=r["prior"]["days"],
            start_m=item["top_m"],
            floor_m=r["fit"]["floor_m"],
            after=after["code"],
        )
        assert (
            set(r["id"].split("+")) < set(after["id"].split("+"))
            and after["id"] in keys
        )
    evidence = {
        k: read(W / k)
        for k in [
            "static",
            "desk",
            "verify",
            "endpoints",
            "access0",
            "access8",
            "forest",
            "flow0",
            "flow8",
        ]
    }
    evidence["pages"] = read(W / "sale") + read(W / "more") + read(W / "broker")
    evidence["by_host"] = {
        host: sum(r["bytes"] for r in a.records() if r["host"] == host)
        for host in sorted({r["host"] for r in a.records()})
    }
    evidence["exchange_layers"] = [url for url, _, _ in st.EXCHANGES]
    assert read(W / "controls") == read(s.D / "run.json")["controls"]
    assert json.loads((W / "s2").read_text().splitlines()[-1]) == read(
        Path("data/s2p90/control.json")
    )
    assert (
        hashlib.sha256((s.DOC / "ravalli/stop-100.json").read_bytes()).hexdigest()
        == read(s.D / "run.json")["ravalli"]["sha256"]
    )
    logs = a.records()
    evidence.update(
        total_bytes=sum(v["bytes"] for v in logs),
        minimum_free_bytes=min(v["before"] for v in logs),
        native=read(W / "block.info")["sha256"],
        date=now(),
        controls=read(W / "controls"),
    )
    for key, obj in [
        ("evidence", evidence),
        ("parcels", checked),
        ("inventory", ranking),
        ("results", dict(aliases=aliases, before=before, rows=rows)),
    ]:
        safe(obj)
        save(D / (key + ".json"), obj)


def initial():
    s.screen()
    s.grid()
    with patch.object(s, "layouts", lambda: [s.root, pair]):
        s.measure()


def static():
    out = []
    for term in [
        '"Townsend" "MVUM"',
        '"Helena-Lewis and Clark" "Motor Vehicle Use Map"',
        '"Big Belt" "MVUM"',
    ]:
        data = get(
            "https://www.arcgis.com/sharing/rest/search",
            dict(q=term + ' AND type:"PDF"', f="json", num=10),
        )
        out.append(dict(date=now(), query=term, count=data.get("total")))
        print(out[-1])
    save(W / "static", out)


def tables(section, paragraph, table):
    evidence = read(D / "evidence.json")
    results = read(D / "results.json")
    rows = results["rows"]
    chain = [evidence[k] for k in ["access0", "access8"]]
    names = ["122 · A", "North · A+B"]
    section("Pre-report checks · 1 January 2027 UTC")
    paragraph(
        "One recorded ranch entity across both lots. The mapped highway has level 3 winter service. Public passage and plowing between the stops and that highway remain unverified."
    )
    checks = []
    for i, j in enumerate([0, 8]):
        item = chain[i]
        flow = evidence[f"flow{j}"]
        checks.extend(
            [
                [names[i], label, value]
                for label, value in [
                    (
                        "a · Record and title",
                        f"{i+1} {'lots' if i else 'lot'}, one complete MT DNRC identity, block 43-5. No MLRS acquisition, historic sale or USFS exchange intersection. Four PLSS section contacts per lot. No matching section in the limited 30 Dec GLO extract. Patent image, deed limits, reservations and exchange history unknown.",
                    ),
                    (
                        "b · Easements",
                        "NCED, MSDI conservation, cadastral easement layer, PAD-US easement and MLRS ROW each cover 0 m² of the lots and 0 m of cat and return routes. No mapped easement. Unrecorded rights unknown.",
                    ),
                    (
                        "c · Approach",
                        f"{item['approach']} m to MDT. TIGER 2025, MDT on/off and winter, Montana forest roads, BLM GTLF and ROW. Winter service and crossing rights unresolved before highway.",
                    ),
                    (
                        "d · Sale",
                        "not_found · Montana pages from Hall & Hall and Swan Land, exact lot identifiers only. Regional wording is inconclusive. No USA or Redfin snapshot match within 250 m. Active sale unknown.",
                    ),
                    (
                        "e · Affiliation",
                        f"OpenSkiMap nearest {old[j]['nearest_operating_m']} m. No 25 km trigger, base identity or mailing match, IRS club, COS, subdivision, improvement or high-value flag. USFS permits, independent plats and indirect control unresolved.",
                    ),
                    (
                        "f · Avalanche",
                        f"USGS 1 m and USFS NLCD 2024. {sum(r['cells'] for r in flow)} m². Maximum drop to first buffer entry {max(r.get('entry_m',0) for r in flow)} m. Avalanche review: unresolved.",
                    ),
                ]
            ]
        )
    table(["Layout", "Check", "Evidence and remaining limits"], checks)
    area = evidence["desk"]["Managed Areas"]
    paragraph(
        f"MSDI Managed Areas shows overlapping national forest and ranger district boundaries (GAP 3). They cover {area[s.root]} m² on A and {area[s.edges[1]]} m² on B. Cat / return intersections are {area['0'][0]} / {area['0'][1]} m on A and {area['8'][0]} / {area['8'][1]} m on A+B. Administrative boundaries alone establish neither fee ownership nor an easement. Both lots retained."
    )
    section("From the return stop to the highway")
    paragraph(
        "Distances start at the return stop. Each straight gap is hypothetical. The shortest connected TIGER S1400 path found in the county network reaches the MDT on-system highway at an active maintenance level 3 segment. The approach has no overlap with MDT off-system, Montana forest or BLM motorized roads. National EDW and MVUM timed out. No applicable seasonal PDF was located. Winter status before the highway is unknown."
    )
    paragraph(
        "MLRS shows an authorized federal-aid highway right-of-way under section 317 across the final 277.81387718911856 m on both paths. Its polygon cannot confirm a public turn or a grant across each lot. The rights column concerns passage along the approach. Lots X4 and X5 do not establish continuity with 43-5."
    )
    table(
        ["Layout", "From m", "To m", "Lot · block", "Map", "ROW m", "Right", "Winter"],
        [
            [
                names[i],
                r["start"],
                r["end"],
                r["lot"] + " · " + r["block"],
                r["kind"],
                sum(x["length_m"] for x in r["records"]),
                r["right"],
                r["winter"],
            ]
            for i, c in enumerate(chain)
            for r in c["crossings"]
        ],
    )
    section("Getting there · straight-line km from the return stop")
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
            [names[i], *evidence["endpoints"][key].values()]
            for i, key in enumerate(["crossing", "crossing_pair"])
        ],
    )
    section("D8 drainage by descent segment · avalanche review: unresolved")
    paragraph(
        "Each 30–50° source cell drains to its first entry into a 50 m buffer and lies above the nearest point on the descent there. Entry drop is zero for sources already inside. Route drop uses the elevation on the descent. Aspect counts start at north and run clockwise in 45° steps. Canopy is mean USFS tree cover resampled to the grid. Empty segments have zero connected source cells. This screen cannot establish runout or safety."
    )
    table(
        [
            "Layout",
            "Chainage m",
            "Source m²",
            "Slope min / mean / max °",
            "N through NW",
            "Canopy %",
            "Max entry drop m",
            "Max route drop m",
        ],
        [
            [
                names[i],
                f"{r['start']}–{r['end']}",
                r["cells"],
                " / ".join(map(str, r.get("slope_deg", []))) or "—",
                " ".join(map(str, r.get("aspect", []))) or "—",
                r.get("canopy_pct", "—"),
                r.get("entry_m", "—"),
                r.get("route_m", "—"),
            ]
            for i, j in enumerate([0, 8])
            for r in evidence[f"flow{j}"]
        ],
    )
    section("Same-block search · 20 native replays")
    top = max(
        (
            r
            for r in rows
            if len(r["id"].split("+")) <= 3 and r["outcome"] == "thresholds met"
        ),
        key=lambda r: r["days"],
    )
    largest = max(rows, key=lambda r: r["days"])
    paragraph(
        f"Among layouts with one to three lots, {top['code']} has the highest measured capacity at {top['days']} days. Its return drops {top['return_m']} m and ends {top['stop_road_m']} m from mapped TIGER linework. The maximum across the 20 layouts is {largest['days']} days on {largest['code']}. Extensions need their own access and title checks. A and A+B remain separate options."
    )
    paragraph(
        "Both controls reproduced before adding land. Of 56 connected layouts, this run measured 20 and retained five earlier measurements. The two later runs above completed the remaining 31. All same-block neighbours with a positive edge to A or B were tested. The four targeted extensions came first, then compact northern alternatives, elevation above each footprint’s own floor and area. The inventory contains ranking estimates only."
    )
    parcels = read(D / "parcels.json")
    aliases = results["aliases"]
    table(
        ["Anchor", "Neighbour", "Edge m", "Block check"],
        [
            [
                aliases[k],
                aliases.get(c["id"], "Outside"),
                c["length_m"],
                (
                    "point only"
                    if not c["length_m"]
                    else "43-5" if c["same_block"] else "different or incomplete"
                ),
            ]
            for k in pair.split("+")
            for c in parcels[k]["contacts"]
        ],
    )

    def metrics(r):
        return [
            r["code"],
            r["return_m"],
            r["vertical_m"],
            r["days"],
            r["stop_road_m"],
            r["start_m"],
            r["floor_m"] if "floor_m" in r else r["fit"]["floor_m"],
        ]

    head = ["Lots", "Return m", "Vertical m", "Days", "Road m", "Start m", "Floor m"]
    table(
        ["Rank", *head],
        [
            [n + " " + label, *metrics(v)]
            for n, item in results["before"].items()
            for label, v in [
                ("before", item),
                ("after", next(u for u in rows if u["code"] == item["after"])),
            ]
        ],
    )
    paragraph(
        "123, 125 and 131 recover vertical. Rank 132 recovers capacity. All four extensions clear the numeric gates without discretion. Both routes avoid sustained steep cells. Steep ground elsewhere still warrants review."
    )
    table(head, [metrics(r) for r in rows])
    table(
        [
            "Lots",
            "Stations",
            "r²",
            "Above 35° %",
            "Longest steep m",
            "D8 m²",
            "Terrain",
        ],
        [
            [
                r["code"],
                r["fit"]["n"],
                r["fit"]["r2"],
                r["steep_pct"],
                r["steep_max_run_m"],
                r["exposure"]["avalanche_exposure"]["area_m2"],
                "steep review" if r["steep_review"] else r["outcome"],
            ]
            for r in rows
        ],
    )
    paragraph(
        "The original comparison below covers the first ten layouts only. Its travel figures use footprint centres."
    )
