"""Run 161 follow-up. Full gate diagnostics on permitted lot footprints."""

from snowrecon_r161_corridor import *
from snowrecon_r160_fit import native, map_coordinates
from snowrecon_r151_report import travel
import snowrecon_otaru_r142 as land
from pathlib import Path

CACHE = Path.home() / ".cache/snowrecon/hok-b71-r5"


def apply_remainders(gs, overlay):
    # Keep original parcel identifiers, but never restore excised land.
    for k, evidence in overlay.items():
        if "remainder" in evidence:
            gs[k] = sh.geometry.shape(evidence["remainder"])


def context():
    d, s, c, gs, codes = setup()
    r = read(inp.R161)
    base = read("docs/snowrecon_r161_census.json")
    for k in base["newRoad"] + r["newDEM"]:
        files[k] = D / (k.replace("/", "-") + (".png" if k.startswith("17/") else ""))
    return d, s, c, gs, codes, r, base


def close(value, limit):
    return 0 < limit - value <= 5


def detail(z, road, refs):
    # Force the full lift search independent of the relief prescreen.
    y = test(z, dict(bound=math.inf), road, refs)
    site = geo(z)
    src = m.lidar.surface(site)
    assert src[2] == 1
    pt = y["point"]
    grid, tf, _ = native.r3.masked(site, *src[:2], 3)

    def heights(xy):
        u, v = ~tf * tuple(xy.T)
        return map_coordinates(grid, [v - 0.5, u - 0.5], order=1, cval=np.nan)

    if "line" in y:
        a, b = sh.get_coordinates(local(sh.geometry.shape(y["line"])))
        length = float(np.linalg.norm(b - a))
        xy = np.linspace(a, b, math.ceil(length / 30) + 1)
        side = (b - a)[::-1] * [-1, 1] * 10 / length
        h = heights(xy)
        cross = np.degrees(np.arctan(abs(heights(xy + side) - heights(xy - side)) / 20))
        pitch = np.degrees(np.arctan(np.diff(h) * (len(h) - 1) / length))
        line = sh.LineString([a, b])
        gain = float(h[-1] - h[0])

        def finite(n):
            return float(n) if np.isfinite(n) else None

        y["profile"] = dict(
            length=length,
            gain=gain,
            average=math.degrees(math.atan2(gain, length)),
            minPitch=finite(pitch.min()),
            maxPitch=finite(pitch.max()),
            cross=finite(cross.max()),
            clearance=line.distance(z.boundary) if z.covers(line) else 0,
            covered=bool(z.covers(line)),
        )
    drops = native.batched(site, src, [pt])[0].tolist()
    stats = m.lidar.summary(drops)
    votes = m.free.s.crb_station_votes(stats)
    y["return"] = dict(
        drops=drops,
        median=stats["median"],
        p25=stats["p25"],
        votes=votes,
        medianGap=150 - stats["median"],
        p25Gap=135 - stats["p25"],
    )
    y["z"] = float(heights(sh.get_coordinates(local(sh.Point(pt))))[0])
    return y


def first():
    d, s, c, gs, codes, r, base = context()
    apply_remainders(gs, read(T / "public"))
    cases = {
        str(i): x
        for i, x in enumerate(r["growth"]["rows"])
        if close(x.get("bound", 0), 145)
    }
    tree, refs = network(
        [
            k
            for k in set(r["pins"]) | set(base["pins"]) | set(d["pins"])
            if k.startswith("16/")
        ],
        files,
    )
    for k, x in cases.items():
        site = sh.union_all([gs[i] for i in x["members"]])
        dest = T / ("review" + k)
        if not dest.exists():
            y = detail(local(site), tree, refs)
            write(dest, y)
            print(k, y["status"], y["return"]["median"], flush=True)


def maps():
    import osmium
    from collections import defaultdict

    src = CACHE / "hokkaido.osm.pbf"
    assert (
        m.digest(src)
        == "22298a262208d08ef33dcc3db88101d0239202f3df9e1c89ffe0160e935bde03"
    )
    assert m.digest(land.SKI) == land.SKI.stem
    d, s, c, gs, codes, r, base = context()
    # Cover the complete reopened road-tile neighbourhood and all close cases.
    mask = sh.union_all(
        [box(k).buffer(2100) for k in base["newRoad"]]
        + [
            local(gs[j]).buffer(1000)
            for x in r["growth"]["rows"]
            if close(x.get("bound", 0), 145)
            for j in x["members"]
        ]
    )
    w, b, e, n = geo(mask).bounds
    out = defaultdict(list)
    for way in (
        osmium.FileProcessor(src)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(
            osmium.filter.KeyFilter(
                "building",
                "piste:type",
                "aerialway",
                "landuse",
                "residential",
                "leisure",
                "tourism",
                "highway",
                "waterway",
            )
        )
    ):
        if len(way.nodes) < 2:
            continue
        p = way.nodes[0]
        if not (w - 0.05 <= p.lon <= e + 0.05 and b - 0.05 <= p.lat <= n + 0.05):
            continue
        t = way.tags
        labels = []
        if t.get("building") not in (None, "no"):
            labels.append("building")
        if t.get("piste:type"):
            labels.append("piste")
        if t.get("aerialway"):
            labels.append("lift")
        if t.get("landuse") == "winter_sports" or t.get("leisure") == "ski_resort":
            labels.append("winter")
        if (
            t.get("landuse") == "residential"
            or t.get("residential")
            or t.get("tourism") in ("chalet", "resort")
        ):
            labels.append("development")
        if t.get("highway") or t.get("waterway"):
            labels.append("strip")
        if not labels:
            continue
        line = sh.LineString([(v.lon, v.lat) for v in way.nodes])
        for tag in labels:
            g = (
                sh.make_valid(sh.Polygon(line))
                if tag in ("building", "winter", "development")
                and way.is_closed()
                and len(way.nodes) > 3
                else line
            )
            out[tag].append(g)
    out["ski"] = [
        (f["properties"].get("name"), sh.geometry.shape(f["geometry"]))
        for f in read(land.SKI)["features"]
        if f["geometry"]
        and f["properties"].get("status") == "operating"
        and sh.geometry.shape(f["geometry"]).intersects(
            geo(mask.envelope.buffer(20000))
        )
    ]
    print({k: len(v) for k, v in out.items()})
    save("mapdata", dict(out))


def land_masks():
    d, s, c, gs, codes, r, base = context()
    mask = sh.union_all(
        [geo(box(k).buffer(2100)).envelope for k in base["newRoad"]]
        + [
            gs[j].buffer(0.002).envelope
            for x in r["growth"]["rows"]
            if close(x.get("bound", 0), 145)
            for j in x["members"]
        ]
    )
    pins = read(inp.HOK_B71_CENSUS)["sources"]
    for name in ("hoan", "kokuyu", "A45"):
        src = land.D / "A45shp.zip" if name == "A45" else CACHE / "A13-15_01_GML.zip"
        assert sha(src.read_bytes()) == pins[src.name]["sha256"]
        geoms = (
            list(land.layer(src, mask, code="SectionofUnit"))
            if name == "A45"
            else land.load_kind(src, name, mask, simplify=False, windowed=True)
        )
        save(name, geoms)
        print(name, len(geoms), flush=True)


def diagnostics():
    from snowrecon_r160_report import view

    d, s, c, gs, codes, r, base = context()
    apply_remainders(gs, read(T / "public"))
    maps = load("mapdata")
    trees = {k: sh.STRtree(v) for k, v in maps.items() if k != "ski"}
    public = read(T / "pre")["overlay"]
    candidates = {}
    strips = {}
    for i, x in enumerate(r["growth"]["rows"]):
        if not close(x.get("bound", 0), 145):
            continue
        members = x["members"]
        geom = sh.union_all([gs[k] for k in members])
        z = local(geom)
        key = "growth/" + str(i)
        y = read(T / ("review" + str(i)))
        assert all(not public[k]["stops"] for k in members)
        ring = sorted(
            set().union(*(r["growth"]["contacts"][k] for k in members)) - set(members)
        )
        for k in ring:
            if k in strips:
                continue
            g = gs[k]
            hits = trees["strip"].query(g, predicate="intersects")
            strips[k] = dict(
                area=local(g).area,
                roadOrWaterContacts=len(hits),
                kind=(
                    "mapped road or water contact"
                    if len(hits)
                    else "function unresolved"
                ),
            )
        proxy = {}
        for tag, t in trees.items():
            if tag == "strip":
                continue
            near = t.query(geo(z.buffer(501)), predicate="intersects")
            distances = (
                sh.distance(local(t.geometries.take(near)), z)
                if len(near)
                else np.array([])
            )
            proxy[tag] = dict(
                on=int((distances == 0).sum()),
                ring=int(((distances > 0) & (distances <= 500)).sum()),
                nearestWithin500=(
                    float(distances.min())
                    if len(distances) and distances.min() <= 500
                    else None
                ),
            )
        areas = sorted(
            [
                [name, z.distance(local(g))]
                for name, g in maps["ski"]
                if z.distance(local(g)) <= 15000
            ],
            key=lambda a: a[1],
        )
        assert not any(v[1] == 0 for v in areas)
        y.update(
            id=m.r.gid(geom),
            members=members,
            area=z.area,
            areaGap=max(0, 30000 - z.area),
            roadHeadroom=1000 - y["road"],
            relief=x["bound"],
            gap=145 - x["bound"],
            label="discretion candidate",
            neighbours=ring,
            rule10=proxy,
            operatingKm15=areas,
            geometry=sh.geometry.mapping(geom),
        )
        candidates[key] = y
    rows = list(candidates.values())
    travel(rows, [])
    estimates = m.depths({m.opp.snow.mesh_code(*x["point"][::-1]) for x in rows})
    for x in rows:
        x["snow"] = m.snow(x["point"], x["z"], "Shiribeshi", estimates)
        cm = x["snow"]["mesh"]["G02-12"]
        x["snowMargin"] = None if cm is None else cm - 159.41
    write(
        T / "diagnostics",
        dict(
            cases=candidates,
            strips=strips,
            osm=m.digest(CACHE / "hokkaido.osm.pbf"),
            ski=land.SKI.stem,
        ),
    )
    print("saved", len(rows), flush=True)
    write(
        T / "triples",
        [
            dict(base=list(local(sh.Point(x["point"])).coords[0]), z=x["z"])
            for x in rows
        ],
    )
    view.views()
    for x, t in zip(rows, read(T / "ranked")):
        x["view"] = t["view"]
    write(
        T / "diagnostics",
        dict(
            cases=candidates,
            strips=strips,
            osm=m.digest(CACHE / "hokkaido.osm.pbf"),
            ski=land.SKI.stem,
        ),
    )


def publish_cases():
    d, s, c, gs, codes, r, base = context()
    data = read(T / "diagnostics")
    for key, x in data["cases"].items():
        g = sh.geometry.shape(x["geometry"])
        src = m.lidar.surface(g)
        z, tf, inside = native.r3.masked(g, *src[:2], 3)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
        mask = inside & (slope > 35)
        x.update(
            steepShare=int(mask.sum()) / int((inside & np.isfinite(slope)).sum()),
            longestM=float(m.lidar.terrain.steep_runs(z, mask, 3)[0]),
        )
        profile = x["profile"]
        x["checks"] = dict(
            length=300 <= profile["length"] <= 1200,
            gain=profile["gain"] >= 80,
            average=8 <= profile["average"] <= 27,
            pitch=profile["minPitch"] >= 0 and profile["maxPitch"] <= 30,
            cross=profile["cross"] <= 8,
            clearance=profile["covered"] and profile["clearance"] >= 10,
            area=x["area"] >= 30000,
            road=x["road"] <= 1000,
            snow=x["snowMargin"] >= 0,
            votes=x["return"]["votes"] >= 12,
            median=x["return"]["median"] >= 150,
            p25=x["return"]["p25"] >= 135,
        )
        assert not all(x["checks"].values())
        r["growth"]["rows"][int(key.split("/")[1])]["review"] = x["label"]
    for card in r["cards"]:
        if card["key"] not in data["cases"]:
            continue
        x = data["cases"][card["key"]]
        for k in ("point", "snow", "travel", "view"):
            card[k] = x[k]
        t = r["trials"][card["key"]]
        for k in ("point", "road", "end", "tile", "segment", "line"):
            t[k] = x[k]
    r["discretion"] = data
    write(T / "publish", r)
