"""Window-level geometry inventory. No owner fields requested."""

from live90 import *
from intersect import SERVICE
from layers import call
from leaders import padtrees, local
import hashlib

queue = read("data/gate74d/NV-queue.json.gz")
for i, r in enumerate(queue):
    r["order"] = i


def region(r):
    return "Toiyabe" if r["area"].startswith("Toiyabe") else r["area"]


def square(r):
    x, y = r["x"], r["y"]
    return sh.box(x - 1000, y - 1000, x + 9000, y + 9000)


def query(r):
    p = square(r)
    kw = dict(
        where="1=1",
        geometry=",".join(map(str, p.bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=32611,
        spatialRel="esriSpatialRelIntersects",
        returnIdsOnly="true",
    )
    a = {}
    for service in ("parcels", "sma"):
        try:
            d = (
                edges.get(SERVICE + "/query", params=dict(f="json", **kw)).json()
                if service == "parcels"
                else call("sma", **kw)
            )
            if "error" in d:
                raise ValueError(d["error"]["code"])
            a[service] = d["objectIds"] or []
        except Exception as e:
            a[service + "_error"] = status(e)
    write(W / ("index-" + str(r["order"])), a)
    return a


def index():
    assert len({r["order"] for r in queue}) == len(queue)
    with ThreadPoolExecutor(4) as pool:
        data = list(
            pool.map(
                lambda r: (
                    read(W / ("index-" + str(r["order"])))
                    if (W / ("index-" + str(r["order"]))).exists()
                    else query(r)
                ),
                queue,
            )
        )
    for k in ("parcels", "sma"):
        print(
            k,
            len({i for a in data for i in a.get(k, [])}),
            Counter(a.get(k + "_error") for a in data),
        )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        index()
