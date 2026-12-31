from catalog72 import listing, BASE
from select71 import PRODUCTS
from geometry81 import *
from records import status

edges.W = W


def run():
    prior = read("data/nv78/report.json")["gap"]
    old = read("data/gate76d/seams.json")

    def scan(prefix):
        return [
            BASE + k
            for k in listing(prefix)
            if re.search(r"(?:_11|_meter)_x66y455.*\.tif$", k, re.I)
        ]

    dirs = list(listing("StagedProducts/Elevation/1m/Projects/NV", "/"))
    with ThreadPoolExecutor(4) as pool:
        tiles = sorted(u for result in pool.map(scan, dirs) for u in result)
    print(len(dirs), len(tiles), flush=True)
    assert tiles == sorted(u for v in old.values() for u in v)
    p = transform(project(32611, 4326), sh.box(*prior["bounds"]).buffer(1200))
    out = dict(
        footprints=prior["footprints"],
        missing=prior["missing"],
        directories=len(dirs),
        index=tiles,
        added=[],
        status="pending_lidar_final",
    )
    try:
        d = edges.get(
            PRODUCTS,
            params=dict(
                datasets="Digital Elevation Model (DEM) 1 meter",
                bbox=",".join(map(str, p.bounds)),
                max=100,
                outputFormat="JSON",
            ),
        ).json()
        assert len(d["items"]) == d["total"] and not d["errors"]
        out["tnm"] = [v["title"] for v in d["items"]]
    except Exception as e:
        out["error"] = status(e)
    save("east", out)


if __name__ == "__main__":
    run()
