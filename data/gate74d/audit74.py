"""Read-only catalog check and public evidence for the parcel shortlist."""

from native74 import *


def catalog():
    lots = read(PRE / "NV-blocks")["lots"]
    rows = {}
    for k in load(OUT / "NV-blocks.json.gz"):
        p = sh.union_all([sh.geometry.shape(lots[i]) for i in k.split("+")])
        geo = transform(project(CRS["NV"], 4326), p)
        try:
            d = edges.get(
                PRODUCTS,
                params=dict(
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    bbox=",".join(map(str, geo.bounds)),
                    max=100,
                    outputFormat="JSON",
                ),
            ).json()
            assert not d["errors"] and d["total"] == len(d["items"])
            rows[k] = dict(
                products=[i["downloadURL"] for i in d["items"]], status="pending_lidar"
            )
        except Exception as e:
            rows[k] = dict(error=status(e), status="pending_retry")
    save(OUT / "NV-catalog.json", rows)


def parcels74():
    jobs = []
    rows = {}
    for (s, k), p in sorted(held().items()):
        f = stem(s, k)
        v = read(f)
        if v["boundary_ok"]:
            p = sh.from_wkb(f.with_suffix(".wkb").read_bytes())
        key = s + "|" + k
        jobs.append(
            [
                key,
                None,
                None,
                sh.geometry.mapping(sh.make_valid(transform(project(CRS[s], 4326), p))),
            ]
        )
        rows[key] = v
        v["rule7"] = "Unknown — title, easement, winter access and sale not verified"
        if f.with_suffix(".lidar").exists():
            v["lidar"] = read(f.with_suffix(".lidar"))
            v["result"] = v["lidar"]["status"]
        elif v["fit"]["status"] != "qualified":
            v["result"] = v["fit"]["status"]
        elif not v["boundary_ok"]:
            v["result"] = "boundary_hold"
        elif v.get("neighbour_errors"):
            v["result"] = "pending_neighbours"
        else:
            v["result"] = "pending_lidar"
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", jobs)]
    )
    for k in rows:
        rows[k]["travel"] = n.travel(data, k)
    save(OUT / "lots.json", rows)


if __name__ == "__main__":
    catalog()
    parcels74()
