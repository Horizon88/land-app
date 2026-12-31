from baseline import *
import edges, grid
from records import status, SOURCE, ut, patch
from select71 import PRODUCTS
from concurrent.futures import ThreadPoolExecutor
import shapely as sh
from shapely.ops import transform

W = Path(".west/d76")
edges.W = W


def lookup(job):
    k, p = job
    try:
        d = edges.get(
            PRODUCTS,
            params=dict(
                datasets="Digital Elevation Model (DEM) 1 meter",
                bbox=",".join(map(str, p.bounds)),
                max=500,
                outputFormat="JSON",
            ),
        ).json()
        assert not d["errors"] and d["total"] == len(d["items"])
        return k, dict(products=[a["downloadURL"] for a in d["items"]])
    except Exception as e:
        return k, dict(error=status(e))


def catalog():
    jobs = {}
    for s in ["NV", "AK"]:
        g = read(Path(".west/mask70") / (s + "-blocks"))["lots"]
        ll = grid.project(32611 if s == "NV" else 3338, 4326)
        if s == "NV":
            for k, v in read(OLD / "nevada.json").items():
                if v["result"] == "pending_lidar":
                    jobs[k] = transform(
                        ll,
                        sh.union_all([shape(g[i]) for i in k.split("+")]).buffer(1200),
                    )
        else:
            jobs["Kenai"] = transform(
                ll, sh.union_all([shape(v) for v in g.values()]).buffer(70)
            )
    with ThreadPoolExecutor(5) as pool:
        save(D / "catalog.json", dict(pool.map(lookup, jobs.items())))


def shape(v):
    return sh.geometry.shape(v)


if __name__ == "__main__":
    catalog()
