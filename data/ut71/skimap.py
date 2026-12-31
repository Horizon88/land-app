from grid import *
from collections import Counter
import hashlib


def run():
    points = set()
    areas = []
    info = {}
    labels = {}
    for kind in ("ski_areas", "lifts", "runs"):
        path = (
            next(CACHE.glob("previous-builder*/carson-cache/ski_areas"))
            if kind == "ski_areas"
            else CACHE.parent / "honshu-retry" / (kind + ".geojson")
        )
        n = len(areas)
        sha = hashlib.sha256()
        for line in path.open("rb"):
            sha.update(line)
            if not line.startswith(b'{"geometry"'):
                continue
            f = json.loads(line.rstrip(b",\r\n"))
            a = f["properties"]
            if a.get("status") != "operating":
                continue
            if kind != "ski_areas":
                links = [v["properties"]["id"] for v in a.get("skiAreas", [])]
                if links and not any(i in points for i in links):
                    continue
            g = sh.force_2d(sh.geometry.shape(f["geometry"]))
            if not sh.box(-115, 36, -108, 43).intersects(g):
                continue
            if kind == "ski_areas":
                if a.get("name"):
                    labels[a["name"]] = g.geom_type
                if "Polygon" not in g.geom_type:
                    points.add(a["id"])
                    continue
            p = sh.make_valid(transform(xy, g))
            areas.append(p if kind == "ski_areas" else p.buffer(25))
        info[kind] = dict(sha256=sha.hexdigest(), shapes=len(areas) - n)
    print(info, flush=True)
    print(
        [
            name
            for name in labels
            if any(
                i in name.lower()
                for i in ("powder", "nordic", "snowbasin", "eagle point")
            )
        ]
    )
    tree = sh.STRtree(areas)
    out = {}
    for k, v in load(W / "inside.gz").items():
        p = sh.geometry.shape(v)
        d = p.distance(tree.geometries[tree.nearest(p)])
        out[k] = dict(gap_m=d, trigger=d <= 5)
    save(W / "ski", out)
    save(D / "ski.json", info)
    dump(W / "ski.gz", [p.wkb_hex for p in areas])


if __name__ == "__main__":
    run()
