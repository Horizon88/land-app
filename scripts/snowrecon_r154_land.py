"""Whole-lot overlay audit for the remaining qualifying cells."""

from snowrecon_r154_lots import *
import snowrecon_kokuyu2025 as forest
import osmium


def layers154(code, g, pins):
    pref = code[:2]
    zone = sh.box(*g.bounds).buffer(0.001)
    for name, kind, suffix in [
        ("protection", "A13", "10.shp"),
        ("national", "A13", "08.shp"),
        ("A13", "A13", "09.shp"),
        ("A12", "A12", "05.shp"),
        ("farm", "A12", "06.shp"),
        ("A45", "A45", "sectionofunit.shp"),
        ("A09", "A09", ".shp"),
        ("A29", "A29", ".shp"),
    ]:
        if kind in ("A12", "A13"):
            file = P1.parent / f"{kind}-15_{pref}_GML.zip"
        else:
            template = next(
                v["url"]
                for k, v in read("scripts/snowrecon_r153_layers.json").items()
                if k.startswith(kind)
            )
            url = template.replace("_02_", "_" + pref + "_")
            file = fetch(url, T / url.split("/")[-1])
        pins[file.name] = digest(file)
        values = (
            layers.layer(file, zone)
            if kind in ("A09", "A29")
            else vector(file, zone, suffix)
        )
        yield name, sh.STRtree(list(values))
    pins[pref + ".gis"] = digest(hs.K / (pref + ".gis"))
    with patch.object(hs.g, "D", hs.K):
        tree = hs.g.forest(pref)[0]
        yield "forest2025", sh.STRtree(
            core.to_metres(tree.geometries, 6678, source=forest.crs(pref))
        )
    pins["ski"] = digest(layers.SKI)
    assert pins["ski"] == layers.SKI.stem
    yield "resort", sh.STRtree(
        [
            belt.shape(x["geometry"])
            for x in read(layers.SKI)["features"]
            if x["geometry"] and x["properties"].get("status") == "operating"
        ]
    )
    file = (
        fetch(
            "https://download.geofabrik.de/asia/japan/tohoku-latest.osm.pbf",
            T / "tohoku.pbf",
        )
        if pref == "06"
        else P1 / "chubu.pbf"
    )
    pins[file.name] = digest(file)
    parts = defaultdict(list)
    window = zone.buffer(0.03)
    for way in (
        osmium.FileProcessor(file)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(
            osmium.filter.KeyFilter("building", "aerialway", "piste:type", "landuse")
        )
    ):
        if len(way.nodes) < 2:
            continue
        if not sh.contains_xy(window, way.nodes[0].lon, way.nodes[0].lat):
            continue
        line = sh.LineString([(n.lon, n.lat) for n in way.nodes])
        if not zone.intersects(line):
            continue
        if way.tags.get("piste:type"):
            parts["piste"].append(line)
        if way.tags.get("aerialway"):
            parts["lift"].append(line)
        if way.is_closed() and len(way.nodes) > 3:
            if way.tags.get("building") not in (None, "no"):
                parts["building"].append(sh.Polygon(line).buffer(0))
            if way.tags.get("landuse") in ("winter_sports", "residential"):
                parts["development"].append(sh.Polygon(line).buffer(0))
    for key, arr in parts.items():
        yield key, sh.STRtree(arr)


def screen154():
    seen = previous()
    for path154, sha in spec["pins"].items():
        assert digest(path154) == sha, path154
        if path154.startswith("docs/"):
            for h in re.findall(rb'"([a-f0-9]{64})"', Path(path154).read_bytes()):
                seen.setdefault(h.decode(), path154)
    out = {}
    for f in sorted(T.glob("scan?????")):
        for k, row in read(f)["lots"].items():
            if "wkb" not in row:
                continue
            g = sh.from_wkb(row["wkb"])
            src = seen.get(k) or seen.get(row["fp"]) or seen.get(r.gid(g))
            if src:
                row.update(stop="prior", source=src)
            else:
                v = {}
                overlay({k: row}, layers154(row["code"], g, v))
                row["pins"] = v
                stops = [
                    a
                    for a in (
                        "protection",
                        "national",
                        "forest2025",
                        "A45",
                        "building",
                        "piste",
                        "resort",
                        "lift",
                        "development",
                    )
                    if a in row["layers"]
                ]
                row.update(stop=stops[0] if stops else None)
            out[k] = row
            print(k, row.get("stop"), row["layers"], flush=True)
            dump(T / "overlays", out)


if __name__ == "__main__":
    screen154()
