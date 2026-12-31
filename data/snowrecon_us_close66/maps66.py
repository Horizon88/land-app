"""Regional replay of #523 operating areas. A negative never clears a site."""

from foot64 import WORK, MAP, BUFFER_M, hashlib, json
from collect66 import MT, UT, read, save, D
import shapely as sh
from shapely.ops import transform
from pyproj import Transformer
from affiliation import normalize


def index():
    areas = {}
    names = set()
    features = []
    stats = {}
    region = sh.box(-119, 37, -105, 51)
    for key in ("ski_areas", "lifts", "runs"):
        path = WORK / key
        h = hashlib.sha256()
        info = stats[key] = dict(
            url=MAP + key + ".geojson",
            kept=0,
            dropped=0,
            bytes=path.stat().st_size,
            regional_shapes=0,
        )
        with path.open("rb") as file:
            for line in file:
                h.update(line)
                if not line.startswith(b'{"geometry"'):
                    assert line == b",\n" or line.startswith(
                        (b'{"type": "FeatureCollection"', b"]}")
                    )
                    continue
                f = json.loads(line.rstrip(b",\r\n"))
                p = f["properties"]
                if p["status"] != "operating":
                    info["dropped"] += 1
                    continue
                info["kept"] += 1
                if p.get("operator"):
                    names.add(normalize(p["operator"]))
                if key == "ski_areas":
                    if p.get("name"):
                        names.add(normalize(p["name"]))
                    polygon = f["geometry"]["type"] in ("Polygon", "MultiPolygon")
                    areas[p["id"]] = polygon
                    if not polygon:
                        continue
                else:
                    links = [a["properties"]["id"] for a in p["skiAreas"]]
                    if links and not any(areas.get(i) is False for i in links):
                        continue
                g = sh.geometry.shape(f["geometry"])
                if region.intersects(g):
                    features.append((sh.make_valid(sh.force_2d(g)), key != "ski_areas"))
                    info["regional_shapes"] += 1
        info["sha256"] = h.hexdigest()
        print(key, info["kept"], info["regional_shapes"], flush=True)
    names.discard(None)
    return stats, names, features


def classify(area, footprints):
    distance = min(area.distance(g) for g in footprints)
    return dict(
        inside=any(area.intersection(g).area > 0 for g in footprints),
        within_5m=distance <= 5,
        nearest_m=distance,
    )


def measure(lots, features):
    tree = sh.STRtree([g for g, _ in features])
    results = {}
    for k, p in lots.items():
        x, y = p.centroid.coords[0]
        assert -119 < x < -105 and 37 < y < 51
        project = Transformer.from_crs(
            4326, 32601 + int((x + 180) // 6), always_xy=True
        ).transform
        area = transform(project, p)
        footprints = []
        for j in tree.query(p.buffer(6).envelope):
            g, line = features[j]
            projected = transform(project, g)
            footprints.append(projected.buffer(BUFFER_M) if line else projected)
        results[k] = classify(area, footprints)
        assert results[k]["nearest_m"] < 200000
    return results


if __name__ == "__main__":
    stats, _, features = index()
    results = {}
    for r in MT + list(UT):
        lots = {i: sh.geometry.shape(g) for i, g in read(WORK / str(r)).items()}
        results[str(r)] = measure(lots, features)
    save(D / "maps.json", dict(stats=stats, results=results))
