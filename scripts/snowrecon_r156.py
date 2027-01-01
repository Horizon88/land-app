"""Native controls and direct contacts of the frozen Hokkaido sets."""

from snowrecon_r156_scope import *
import snowrecon_otaru_r142 as layers
import osmium

scope = read(SCOPE)
gs = load("geom01404")
seeds = scope["seeds"]
shapes = {h: sh.union_all([gs[k] for k in x["lots"]]) for h, x in seeds.items()}
folder = ROOT / "hok-b71-r5"


def checks():
    controls()
    assert read(T / "controls") == u["controls"]
    census = read(T / "r4_census")
    for i, v in u["closed"].items():
        j = int(i[1:])
        pool = load("geom" + census["rows"][str(j)]["towns"][0])
        g = sh.union_all([pool[census["ids"][n]] for n in census["groups"][j]])
        assert endpoint_bound(g, baseline["results"][i])["actual"] == v
    print("controls OK", flush=True)


def masks():
    p = folder / "hokkaido.osm.pbf"
    assert (
        digest(p) == "22298a262208d08ef33dcc3db88101d0239202f3df9e1c89ffe0160e935bde03"
    )
    mask = sh.box(*sh.total_bounds(list(gs.values()))).buffer(0.001)
    features = defaultdict(list)
    for w in (
        osmium.FileProcessor(p)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(
            osmium.filter.KeyFilter(
                "highway", "waterway", "building", "aerialway", "piste:type", "landuse"
            )
        )
    ):
        if (
            len(w.nodes) < 2
            or not 140 < w.nodes[0].lon < 141
            or not 43 < w.nodes[0].lat < 44
        ):
            continue
        line = sh.LineString([(n.lon, n.lat) for n in w.nodes])
        if not mask.intersects(line):
            continue
        t = w.tags
        if t.get("highway") in few.b.routes.ROADS | {
            "track",
            "service",
            "living_street",
        } or t.get("waterway") in {"river", "stream", "canal", "drain", "ditch"}:
            features["strip"].append(line)
        if t.get("piste:type") or t.get("aerialway"):
            features["piste"].append(line)
        if w.is_closed() and len(w.nodes) > 3:
            if t.get("building") not in (None, "no"):
                features["building"].append(sh.make_valid(sh.Polygon(line)))
            if t.get("landuse") == "winter_sports":
                features["resort"].append(sh.make_valid(sh.Polygon(line)))
    assert digest(layers.SKI) == layers.SKI.stem
    features["resort"].extend(
        sh.geometry.shape(f["geometry"])
        for f in read(layers.SKI)["features"]
        if f["geometry"]
        and f["properties"].get("status") == "operating"
        and mask.intersects(sh.geometry.shape(f["geometry"]))
    )
    f = folder / "A13-15_01_GML.zip"
    assert digest(f) == c["sources"][f.name]["sha256"]
    for k in ("hoan", "kokuyu"):
        features[k] = list(layers.load_kind(f, k, mask, simplify=False, windowed=True))
    f = layers.D / "A45shp.zip"
    assert digest(f) == c["sources"][f.name]["sha256"]
    features["A45"] = list(layers.layer(f, mask, code="SectionofUnit"))
    print({k: len(v) for k, v in features.items()})
    save("masks", features)


if __name__ == "__main__":
    checks()
    masks()
