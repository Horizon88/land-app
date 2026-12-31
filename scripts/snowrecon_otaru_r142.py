"""Offline Run 142 replay. Use a dedicated scratch directory and verified local snapshots."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr142")
import json, csv, pickle, zipfile, tempfile
from pathlib import Path
from unittest.mock import patch
from functools import lru_cache
import fiona, osmium
import snowrecon_access as access
import snowrecon_inputs as inp
from snowrecon_trials_r141 import r, T, prev, s, belt, sh, core, lidar, np, m
from snowrecon_forest import load_kind

D = Path.home() / ".cache/snowrecon/r142"
OUT = Path("docs/snowrecon_otaru_r142.json")
OSM = r.b.routes.CACHE / "osm/hokkaido.osm.pbf"
SKI = (
    Path.home()
    / ".cache/snowrecon/openskimap/78b31b493ef19e989b8abe636200c9fbbb5afc99c92db530e4ac6ea3fd28c7f9.geojson"
)


def nearby(area):
    path = T / ("local-ways-" + r.gid(area))
    assert (
        r.view.digest(OSM) == r.b.read(inp.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]
    )
    if not path.exists():
        rows = []
        for w in (
            osmium.FileProcessor(OSM)
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(
                osmium.filter.KeyFilter(
                    "building",
                    "highway",
                    "waterway",
                    "aerialway",
                    "piste:type",
                    "landuse",
                )
            )
        ):
            if len(w.nodes) < 2:
                continue
            line = sh.LineString([(p.lon, p.lat) for p in w.nodes])
            if not area.intersects(line):
                continue
            if w.is_closed() and w.tags.get("building") not in (None, "no"):
                rows.append(("building", sh.make_valid(sh.Polygon(line)), w.id, None))
            if w.tags.get("highway") in r.b.routes.ROADS and r.b.routes.eligible(
                w.tags
            ):
                rows.append(("road", line, w.id, w.tags["highway"]))
            for key in ("highway", "waterway", "aerialway", "piste:type", "landuse"):
                if w.tags.get(key):
                    rows.append((key, line, w.id, w.tags.get(key)))
        path.write_bytes(pickle.dumps(rows))
    return pickle.loads(path.read_bytes())


def layer(file, mask, suffix=".shp", code=None):
    with zipfile.ZipFile(file) as archive, tempfile.TemporaryDirectory(dir=T) as tmp:
        names = [
            x
            for x in archive.namelist()
            if x.lower().endswith(suffix) and (not code or code in x)
        ]
        assert names, file
        for x in names:
            for ext in ("shp", "shx", "dbf", "prj"):
                if x[:-3] + ext in archive.namelist():
                    with archive.open(x[:-3] + ext) as f, open(
                        Path(tmp) / ("layer." + ext), "wb"
                    ) as out:
                        import shutil

                        shutil.copyfileobj(f, out)
            with fiona.open(Path(tmp) / "layer.shp", encoding="cp932") as src:
                assert src.crs.to_epsg() in (4612, 6668, 4326) or file.name.startswith(
                    "A30"
                )
                for f in src.filter(bbox=mask.bounds):
                    g = belt.shape(f.geometry)
                    if not g.is_valid:
                        g = g.buffer(0)
                    if g.intersects(mask):
                        yield g.intersection(mask)


def overlays(area):
    path = T / ("overlays-" + r.gid(area))
    if path.exists():
        return pickle.loads(path.read_bytes())
    A = r.b.japan.CACHE
    polys = {}
    for name, suffix in [("A12 agriculture", "05.shp"), ("A12 farmland", "06.shp")]:
        polys[name] = list(layer(A / "A12-15_01_GML.zip", area, suffix))
    for name in ["hoan", "kokuyu", "private_plan"]:
        polys[name] = load_kind(
            A / "A13-15_01_GML.zip", name, area, simplify=False, windowed=True
        )
    assert not Path(
        r.b.DOYU_POLYGONS
    ).exists(), "review new prefectural geometry before replay"
    with zipfile.ZipFile(D / "A09.zip") as z:
        features = json.loads(
            z.read(
                next(x for x in z.namelist() if "01203" in x and x.endswith(".geojson"))
            )
        )["features"]
        for i, name in enumerate(
            ["都市地域", "市街化区域", "市街化調整区域", "その他用途地域", "用途未設定"]
        ):
            polys["A09 " + name] = [
                belt.shape(x["geometry"]).buffer(0)
                for x in features
                if not i or x["properties"]["layer_no"] == i
            ]
    for name, file, code in [
        ("A29 用途地域", "A29", "01203"),
        ("A33 土砂", "A3325", None),
        ("A30a5 mesh", "A30a5", None),
        ("A45 国有林", "A45shp", "SectionofUnit"),
    ]:
        polys[name] = list(layer(D / (file + ".zip"), area, code=code))
    out = {
        k: sh.union_all([g.intersection(area) for g in arr if area.intersects(g)])
        for k, arr in polys.items()
    }
    path.write_bytes(pickle.dumps(out))
    return out


def routes(a, src, c):
    line = a["reference"]
    return {
        "lift": a["lift"],
        "return": [p[:2] for p in line["path"] + line["runout"][1:]],
        **{
            "cat " + str(i + 1): src["tracks"][t]["path"]
            for i, t in enumerate(c["cat"])
        },
    }


def terrain(g, a, paths):
    from scipy.ndimage import distance_transform_edt
    from rasterio.features import rasterize

    crs = core.local_crs(g)
    s.terrain_task((g, a))
    info = r.cache(s.terrain_path(g, a).name)
    assert info["longest_16_m"] == a["longest"]
    lines = {k: core.to_metres(sh.LineString(x), crs) for k, x in paths.items()}
    sustained = (
        sh.from_wkb(info["sustained"]) if info["sustained"] else sh.GeometryCollection()
    )
    contact = {k: line.intersects(sustained) for k, line in lines.items()}
    assert not any(x for k, x in contact.items() if k.startswith(("return", "cat")))
    lines["base"] = core.to_metres(sh.Point(a["point"]), crs)
    area = core.from_metres(sh.union_all(list(lines.values())).buffer(110), crs)
    assert not belt.reserve(r.keys(area, 17), 0)
    src = lidar.surface(area)
    z, tf, inside = lidar.resample(area, *src[:2], 3)
    dy, dx = np.gradient(z, 3)
    slope = np.degrees(np.arctan(np.hypot(dy, dx)))
    field = (slope >= 30) & (slope <= 45)
    union = np.zeros_like(field)
    counts = {}
    for k, line in lines.items():
        hit = rasterize(
            [line], out_shape=z.shape, transform=tf, all_touched=True
        ).astype(bool)
        dist, idx = distance_transform_edt(~hit, return_indices=True)
        above = (dist <= 100 / 3) & field & (z > z[tuple(idx)])
        counts[k] = int(above.sum()) * 9
        union |= above
    rows, cols = np.where(union)
    xy = sh.points(*(tf * (cols + 0.5, rows + 0.5)))
    points = sh.get_coordinates(core.from_metres(xy, crs))
    return dict(
        contacts=contact,
        release_m2=counts,
        coverage=src[2],
        surface=src[4],
        cells=np.column_stack((points, np.degrees(np.arctan2(-dx[union], dy[union]))))
        .round(7)
        .tolist(),
    )


def sites():
    v = r.read("snow_r141")
    n = v["neighbours"]
    old = r.read("free_base")
    for k, a in v["sites"].items():
        if a["town"] == "小樽市":
            src = old if a["original"] else n
            c = src["cards"][k]
            g = sh.union_all([belt.shape(x) for x in a["footprints"]])
            yield k, a, c, g, routes(a, src, c)


def rank(x):
    return [
        len(x["questions"]),
        -x["median"],
        x["above_return"] + x["above_lift"],
        x["road"],
        len(x["lots"]),
        x["id"],
    ]


def build():
    v = r.read("snow_r141")
    n = v["neighbours"]
    rows = list(sites())
    area = sh.union_all([q[3] for q in rows]).envelope.buffer(0.012)
    pin = next(p for p in r.b.read(r.view.MOJ) if "01203-" in p["url"])
    file = r.v.CACHE / Path(pin["url"]).name
    assert file.stat().st_size == pin["bytes"] and r.view.digest(file) == pin["sha256"]
    # Include the entire approach, not just the parcel census envelope.
    parts_path = T / "route-archive"
    if not parts_path.exists():
        sh.prepare(area)
        parts_path.write_bytes(
            pickle.dumps(
                {
                    r.p.c.digest(g): (g, ref, pin["sha256"])
                    for g, ref in r.b.whole_lots(r.v.fringe.stream(file))
                    if area.intersects(g)
                }
            )
        )
    parts = pickle.loads(parts_path.read_bytes())
    geos = overlays(area.envelope)
    env, _ = s.layers()
    ways = nearby(area.buffer(0.03))
    roadways = [x for x in ways if x[0] == "road"]
    roads = sh.STRtree([x[1] for x in roadways])
    buildings = sh.STRtree([x[1] for x in ways if x[0] == "building"])
    rdcl = {}
    missing = []

    def local(key):
        p = r.b.routes.CACHE / "gsi_rdcl" / (key + ".geojson")
        if not p.exists():
            missing.append(key)
            return b""
        return p.read_bytes()

    with patch.object(prev.scan, "road_tile", local):
        public = prev.scan.gsi_road_index(area, manifest=rdcl)
    for i in missing:
        rdcl[i] = "not cached"
    assert r.view.digest(SKI) == SKI.stem
    ski = [
        (f["properties"], belt.shape(f["geometry"]))
        for f in json.loads(SKI.read_bytes())["features"]
        if f["geometry"] and area.buffer(0.2).intersects(belt.shape(f["geometry"]))
    ]
    folder = Path.home() / ".cache/snowrecon/story/access"
    access.sources(folder)
    table = access.build(
        folder,
        [
            (
                "p1-wholesite",
                [[k, None, None, sh.geometry.mapping(g)] for k, a, c, g, p in rows],
            )
        ],
    )
    assert not any(name == "小樽市" for _, name in r.b.japan.LISTED)
    parcels = {}
    out = []
    seen = set()
    strips = {}
    for k, a, c, g, p in rows:
        print(k[:12], flush=True)
        crs = core.local_crs(g)

        def project(x):
            return core.to_metres(x, crs)

        def back(x):
            return sh.geometry.mapping(core.from_metres(x, crs))

        site = project(g)
        lots = a["lots"]
        assert sh.union_all([parts[i][0] for i in lots]).equals(g)
        ring = s.ring_of(
            dict(
                g=g,
                ring=sorted(
                    i
                    for i, (piece, _, _) in parts.items()
                    if i not in lots and piece.intersects(g.buffer(0.00045))
                ),
            ),
            parts,
        )
        near = {i: x for i, x in ring.items() if x["gap_m"] <= 5}
        seen.update(near)
        for i in [*near, *lots]:
            fact = n["parcels"][i]
            geom, ref, _ = parts[i]
            assert fact["ref"] == ref
            lot = project(geom)
            if i not in parcels:
                data = {
                    u: y
                    for u, y in fact.items()
                    if u not in ("screen", "surface", "pin", "geometry")
                }
                zones = {
                    name: lot.intersection(project(x)).area for name, x in geos.items()
                }
                zones["道有林 (municipal absence)"] = 0
                data.update(
                    geometry=sh.geometry.mapping(geom),
                    zones=zones,
                    cover={
                        kind: lot.intersection(
                            project(
                                sh.union_all(
                                    [
                                        z
                                        for t, _, z in env[0][2]
                                        if kind == t and geom.intersects(z)
                                    ]
                                )
                            )
                        ).area
                        for kind in sorted({t for t, _, z in env[0][2]})
                    },
                )
                parcels[i] = data
            if i in near:
                link = near[i]
                refscreen = fact["screen"][k]
                assert all(link[key] == refscreen[key] for key in link)
                link["roles"] = refscreen["roles"]
                if link["gap_m"] > 0:
                    gap = sh.shortest_line(site, lot)
                    link["strip"] = dict(
                        line=back(gap),
                        status="unknown",
                        crossings=[
                            (t, wid, label)
                            for t, w, wid, label in ways
                            if t in ("waterway", "highway")
                            and w.intersects(core.from_metres(gap, crs))
                        ],
                    )
                    strips[i] = fact["ref"]
        base = a["point"]
        assert base == a["lift"][0] == c["station"]["point"]
        road = r.b.access(base, roads, details=True)
        assert abs(road["distance_m"] - a["road"]) < 1e-6, (road, a["road"])
        hits = roads.query(sh.Point(base).buffer(0.025))
        nearest = sh.distance(
            project(roads.geometries.take(hits)), project(sh.Point(base))
        ).argmin()
        _, _, wid, kind = roadways[hits[nearest]]
        road.update(way=wid, highway=kind, gsi=r.b.access(base, public, details=True))
        p["road"] = [base, road["point"]]
        deps = {}
        other = set()
        assert all(area.covers(sh.LineString(xy)) for xy in p.values())
        for path, xy in p.items():
            line = project(sh.LineString(xy))
            corridor = sh.LineString(xy).buffer(0.00001)
            hits = {
                i: project(x)
                for i, (x, _, _) in parts.items()
                if x.intersects(corridor)
            }
            lengths = {
                i: line.intersection(h).length
                for i, h in hits.items()
                if line.intersects(h)
            }
            other.update(i for i in lengths if i not in lots and lengths[i] > 0)
            deps[path] = dict(
                lots=[
                    dict(**parts[i][1], m=d, external=i not in lots)
                    for i, d in lengths.items()
                ],
                hazard_m=line.intersection(project(geos["A33 土砂"])).length,
                unmapped_m=line.difference(sh.union_all(list(hits.values()))).length,
            )
        travel = r.p.whole.getting_there(g, table, k)
        assert {key: t[1] for key, t in travel.items()} == a["travel"]
        resorts = sorted(
            [
                dict(
                    name=f["name"],
                    status=f.get("status", "unknown"),
                    distance_m=site.distance(project(x)),
                    overlap_m2=site.intersection(project(x)).area,
                )
                for f, x in ski
                if f.get("name")
            ],
            key=lambda x: x["distance_m"],
        )
        density = {}
        for label, region in [
            ("site", site),
            ("outer500", site.buffer(500).difference(site)),
        ]:
            bs = [
                project(buildings.geometries[i])
                for i in buildings.query(
                    core.from_metres(region, crs), predicate="intersects"
                )
            ]
            region_geo = core.from_metres(region, crs)
            residential = [
                wid
                for tag, w, wid, value in ways
                if tag == "landuse"
                and value in ("residential", "construction", "commercial")
                and w.is_ring
                and sh.Polygon(w).buffer(0).intersects(region_geo)
            ]
            density[label] = dict(
                development_ways=sorted(residential),
                count=len(bs),
                per_ha=10000 * len(bs) / region.area,
                m2=region.intersection(sh.union_all(bs)).area,
            )
        questions = [
            "Registry and affiliation",
            "Independent snow",
            "Avalanche field review",
            "Subdivision and building coverage",
            "Valuation",
            "Sale",
            "Winter service",
            "Legal public access",
        ]

        def has(name):
            return any(parcels[i]["zones"][name] > 0 for i in lots)

        if has("private_plan"):
            questions.append("Forest permit")
        if has("A12 agriculture") or has("A12 farmland"):
            questions.append("Agricultural review")
        if has("A09 市街化調整区域") or has("A29 用途地域"):
            questions.append("Planning consent")
        if (
            has("A33 土砂")
            or has("A30a5 mesh")
            or any(y["hazard_m"] for y in deps.values())
        ):
            questions.append("Mapped hazard")
        if other:
            questions.append("Crossing other parcels")
        if any(d["unmapped_m"] > 0 for d in deps.values()):
            questions.append("Public access across the strip unverified")
        assert not has("hoan") and all(
            parcels[i]["kind"] == "clearable" and not parcels[i]["building_m2"]
            for i in lots
        )
        assert (
            not density["site"]["m2"]
            and not a["area_overlap"]
            and not c["piste_contact"]
            and not any(t["overlap_m2"] for t in resorts)
        )
        fields = "original point median p25 road ski_m piste_m above_lift above_return longest steep lower notice lots verdict".split()
        out.append(
            dict(
                id=k,
                **{i: a[i] for i in fields},
                roles=c["roles"],
                lift=c["lift"],
                paths=p,
                access=road,
                dependencies=deps,
                terrain=terrain(g, a, p),
                travel=travel,
                neighbours=near,
                questions=questions,
                resorts=resorts[:4],
                density=density,
                snow=a["methods"]["G02-22 difference"]["adjusted_cm"],
                years=a["frequency"]["pooled"][2],
            )
        )
    assert seen == set(n["neighbours"])
    out.sort(key=rank)
    for x in out:
        x["delta"] = [a - b for a, b in zip(rank(x)[:-1], rank(out[0])[:-1])]
    return dict(
        rows=out,
        parcels=parcels,
        strips=strips,
        trials=n["trials"],
        trial_evidence={
            key: {
                field: t[field]
                for field in (
                    "pieces",
                    "gaps_m",
                    "land_blocks",
                    "profiled",
                    "fit_count",
                    "capped",
                    "relief",
                )
            }
            for key, t in n["reports"].items()
        },
        rdcl=rdcl,
        archive={k: pin[k] for k in ["bytes", "sha256"]},
        hazards={
            k: sh.geometry.mapping(g)
            for k, g in geos.items()
            if k.startswith(("A33", "A30")) and not g.is_empty
        },
        ski_sha=SKI.stem,
    )


def pins():
    sources = json.loads(
        Path(__file__).with_name("snowrecon_otaru_r142_sources.json").read_bytes()
    )
    for key, x in sources.items():
        assert r.view.digest(D / key) == x["sha256"]
    for code in ["A12", "A13"]:
        name = code + "-15_01_GML.zip"
        sha = r.b.read(inp.PERMITS)["_sources"][name]
        assert r.view.digest(r.b.japan.CACHE / name) == sha
        sources[name] = dict(
            url=f"https://nlftp.mlit.go.jp/ksj/gml/data/{code}/{code}-15/{name}",
            sha256=sha,
            date="2026-12-31",
        )
    for name in [
        "A10-15_01.zip",
        "A11-15_01.zip",
        "A15-15_01.zip",
        "W09-05.zip",
        "hokkaido.pbf",
    ]:
        sources[name] = dict(
            date="2026-12-31", sha256=r.b.read(inp.LANDUSE)["sources"][name]["sha256"]
        )
    sources["OpenSkiMap"] = dict(
        date="2026-12-31",
        url="https://tiles.openskimap.org/geojson/ski_areas.geojson",
        sha256=SKI.stem,
    )
    table = r.b.japan.TABLE
    sources["道有林"] = dict(
        date=table["fetched"], url=table["source"], sha256=table["sha256"]
    )
    return sources


def packet(d, private=False):
    def ref(x):
        return ("小樽市", x["所在"], x["地番"])

    def refs(rows):
        return {ref(d["parcels"][i]["ref"]) for x in rows for i in x["lots"]}

    selected = d["rows"][:3]
    public = refs(selected)
    if not private:
        with OUT.with_suffix(".csv").open("w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["市町村", "所在", "地番"])
            w.writerows(sorted(public))
        return
    folder = Path.home() / "snowrecon_private"
    with (folder / "r141_registry_request.csv").open() as f:
        prior = {ref(x) for x in csv.DictReader(f) if x["市町村"] == "小樽市"}

    def dependencies(rows):
        return {
            ref(q)
            for x in rows
            for t in x["dependencies"].values()
            for q in t["lots"]
            if q["external"] and q["m"] > 0
        }

    total = public | dependencies(selected)
    path = folder / "r142_otaru_registry_plan.csv"
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
    ) as f:
        w = csv.writer(f)
        w.writerow(["市町村", "所在", "地番", "scope", "prior list", "gap opposite"])
        for i in sorted(total):
            w.writerow([*i, "site" if i in public else "access", i in prior, ""])
        for q in d["strips"].values():
            w.writerow(
                [
                    "小樽市",
                    q["所在"],
                    "",
                    "unknown strip • identify first",
                    "",
                    q["地番"],
                ]
            )
    print(
        "primary, with access, shortlist, total, repeated, new, gaps",
        len(refs(selected[:1])),
        len(refs(selected[:1]) | dependencies(selected[:1])),
        len(public),
        len(total),
        len(total & prior),
        len(total - prior),
        len(d["strips"]),
    )


def publish(d, source):
    d["sources"] = source
    OUT.write_text(
        json.dumps(
            inp.stamped(inp.OTARU_R142, d), ensure_ascii=False, separators=(",", ":")
        )
        + "\n"
    )
    packet(d)


def replay():
    T.mkdir(exist_ok=True, parents=True)
    source = pins()
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        data = prev.source()
        m.controls(data, prev.parts_of(data))
        for _, a, _, g, _ in sites():
            result = belt.station_measurer(g, lidar.surface(g))(a["point"])
            assert result["median"] == a["median"] and result["p25"] == a["p25"]
        return build(), source


if __name__ == "__main__":
    publish(*replay())
