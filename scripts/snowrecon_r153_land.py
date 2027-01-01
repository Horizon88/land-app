"""Public map overlays for whole parcels, with no identity fields in output."""

from snowrecon_r153_belt import *
import snowrecon_otaru_r142 as layers
import requests, shutil


def retrieve(url, file):
    if file.exists():
        return
    for attempt in range(2):
        try:
            with requests.get(url, stream=True, timeout=60) as response:
                if response.status_code in (401, 403):
                    raise PermissionError(url)
                response.raise_for_status()
                with file.with_suffix(".part").open("wb") as f:
                    for b in response.iter_content(1024 * 512):
                        if shutil.disk_usage(T).free < 5.4 * 2**30:
                            raise RuntimeError("disk")
                        f.write(b)
            file.with_suffix(".part").replace(file)
            return
        except requests.RequestException:
            if attempt:
                raise


def osm():
    import osmium

    p = T / "tohoku.osm.pbf"
    retrieve("https://download.geofabrik.de/asia/japan/tohoku-latest.osm.pbf", p)
    assert digest(p) == read("docs/snowrecon_r153_census.json")["osm"]["osm"]
    zone = sh.union_all(
        [
            sh.box(*sh.from_wkb(x["wkb"]).bounds).buffer(0.002)
            for f in T.glob("sample0*")
            for x in read(f).values()
            if "wkb" in x
        ]
    )
    sh.prepare(zone)
    parts = defaultdict(list)
    for w in (
        osmium.FileProcessor(p)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(
            osmium.filter.KeyFilter("building", "aerialway", "piste:type", "landuse")
        )
    ):
        if len(w.nodes) < 2:
            continue
        t = w.tags
        if not (t.get("piste:type") or t.get("aerialway")) and not sh.contains_xy(
            zone, w.nodes[0].lon, w.nodes[0].lat
        ):
            continue
        g = sh.LineString([(n.lon, n.lat) for n in w.nodes])
        if not zone.intersects(g):
            continue
        if t.get("piste:type"):
            parts["piste"].append(g)
        if t.get("aerialway"):
            parts["lift"].append(g)
        if w.is_closed() and len(w.nodes) > 3:
            if t.get("building") not in (None, "no"):
                parts["building"].append(sh.Polygon(g).buffer(0))
            if t.get("landuse") in ("winter_sports", "residential"):
                parts["development"].append(sh.Polygon(g).buffer(0))
    assert digest(layers.SKI) == layers.SKI.stem
    parts["resort"] = [
        belt.shape(x["geometry"])
        for x in read(layers.SKI)["features"]
        if x["geometry"] and x["properties"].get("status") == "operating"
    ]
    print({k: len(v) for k, v in parts.items()})
    save("osm", dict(parts))
    dump(T / "osmpins", dict(osm=digest(p), areas=layers.SKI.stem))


def public(pref, zone):
    hs.configure()
    registry = read("scripts/snowrecon_r153_layers.json")
    for name, kind, suffix in [
        ("protection", "A13", "10.shp"),
        ("national", "A13", "08.shp"),
        ("A45", "A45", "sectionofunit.shp"),
        ("A13", "A13", "09.shp"),
        ("A12", "A12", "05.shp"),
        ("farm", "A12", "06.shp"),
        ("A09", "A09", ".shp"),
        ("A29", "A29", ".shp"),
    ]:
        belt.guard()
        if kind in ("A12", "A13"):
            n = f"{kind}-15_{pref}_GML.zip"
            p = next(
                root / n
                for root in (C, ROOT / "preserved-pr197-scan", T)
                if (root / n).is_file()
            )
            assert digest(p) == M["sha256"][n]
        else:
            n = next(
                k for k in registry if k.startswith(kind) and "_" + pref + "_" in k
            )
            p = T / n
            retrieve(registry[n]["url"], p)
            assert digest(p) == registry[n]["sha256"]
        data = (
            layers.layer(p, zone) if kind in ("A09", "A29") else vector(p, zone, suffix)
        )
        yield name, sh.STRtree(list(data))
    assert digest(C / (pref + ".gis")) == M["sha256"][pref + ".gis"]
    yield "forest2025", hs.g.forest(pref)[0]


def width(g):
    # Diameter of largest interior circle, resolved to one millimetre.
    a, b = 0.0, min(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1])
    while b - a > 0.001:
        m = (a + b) / 2
        if g.buffer(-m / 2).is_empty:
            b = m
        else:
            a = m
    return [a, b]


def overlay(rows, trees):
    ids = list(rows)
    geoarr = sh.from_wkb([rows[k]["wkb"] for k in ids])
    for name, tree in trees:
        gs = core.to_metres(geoarr, 6678) if name == "forest2025" else geoarr
        a, b = tree.query(gs, predicate="intersects")
        batch = defaultdict(list)
        for i, j in zip(a, b):
            batch[i].append(j)
        print(name, len(batch), flush=True)
        for i, idx in batch.items():
            g = sh.union_all(sh.intersection(tree.geometries[idx], gs[i]))
            if name != "forest2025":
                g = local(g)
            row = rows[ids[i]]
            if g.area > 0 or name in ("piste", "lift", "resort"):
                v = row["layers"][name] = dict(
                    m2=g.area, percent=100 * g.area / row["area"]
                )
                if name in (
                    "protection",
                    "national",
                    "A45",
                    "forest2025",
                    "building",
                    "development",
                    "resort",
                ):
                    v.update(strip=g.buffer(-2.5).is_empty)
                    if v["strip"] and g.area:
                        v["widthM"] = width(g)
                if name in ("piste", "lift"):
                    v["length"] = g.length


def apply(pref):
    rows = {}
    for f in sorted(T.glob("sample" + pref + "*")):
        for k, x in read(f).items():
            if "wkb" in x:
                rows[k] = dict(x, code=f.name[-5:], layers={})
    zone = sh.box(
        *sh.total_bounds(sh.from_wkb([x["wkb"] for x in rows.values()]))
    ).buffer(0.0001)
    overlay(rows, public(pref, zone))
    dump(T / ("land" + pref), rows)


if __name__ == "__main__":
    for pref in ["02", "05", "03"]:
        if not (T / ("land" + pref)).exists():
            apply(pref)
