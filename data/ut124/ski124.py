"""Operating geometries from the pinned offline OpenSkiMap snapshot."""

from geo124 import *
from hashlib import sha256


def run():
    rows = list(layouts())
    result = {k: {} for k, _, _ in rows}
    cache = Path.home() / ".cache/snowrecon"
    stats = read("data/snowrecon_us_rank61/sites.json")[ad.A]["rule10"]["stats"]
    zones = {z: project(z) for _, z, _ in rows}
    for layer in ("ski_areas", "lifts", "runs"):
        path = (
            next((cache / "openskimap").glob("78b31b*.geojson"))
            if layer == "ski_areas"
            else cache / "honshu-retry" / (layer + ".geojson")
        )
        digest = sha256()
        features = []
        with path.open("rb") as src:
            for line in src:
                digest.update(line)
                if not line.startswith(b'{"geometry"') or not any(
                    t in line for t in (b"-112.", b"-113.", b"-116.", b"-115.")
                ):
                    continue
                item = json.loads(line.strip().rstrip(b","))
                if item["properties"]["status"] != "operating":
                    continue
                g = sh.make_valid(sh.force_2d(sh.geometry.shape(item["geometry"])))
                if layer == "ski_areas" and g.geom_type not in (
                    "Polygon",
                    "MultiPolygon",
                ):
                    continue
                features.append(g)
        assert digest.hexdigest() == stats[layer]["sha256"]
        for z, xy in zones.items():
            tree = sh.STRtree([f.transform(xy, g) for g in features])
            for k, zone, g in rows:
                if zone != z:
                    continue
                idx = tree.query(g, predicate="dwithin", distance=25000)
                result[k][layer] = dict(
                    count=len(idx),
                    gap_m=min(
                        (g.distance(tree.geometries[j]) for j in idx), default=None
                    ),
                )
        print(layer, len(features), flush=True)
        m.save("ski", result)


if __name__ == "__main__":
    run()
