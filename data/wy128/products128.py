from layout128 import *


def shortlist():
    d = load("coarse")
    parts = {k: sh.from_wkb(v) for k, v in read(m.W / "kept").items()}
    out = {}
    for k in sorted(d, key=lambda k: -d[k].get("kept_m", 0)):
        if d[k]["status"] != "shortlist":
            continue
        g = sh.geometry.shape(d[k]["line"])
        lengths = {
            i: g.intersection(parts[i]).length for i in load("layouts")[k]["lots"]
        }
        out[k] = dict(
            lengths_m=lengths,
            status=(
                "centroid_only"
                if min(lengths.values()) == 0
                else (
                    "native"
                    if sum(v["status"] == "native" for v in out.values()) < 12
                    else "pending cap"
                )
            ),
        )
    return out


def catalog():
    selected = shortlist()
    m.save("selection", selected)
    data = {}
    geos = read(m.W / "qualified")
    for k, v in selected.items():
        if v["status"] != "native":
            continue
        g = transform(edge.ll, sh.from_wkb(geos[k]).buffer(70))
        r = query(
            "tnm" + k,
            "https://tnmaccess.nationalmap.gov/api/v1/products",
            dict(
                datasets="Digital Elevation Model (DEM) 1 meter",
                bbox=",".join(map(str, g.bounds)),
                max=100,
                outputFormat="JSON",
            ),
        )
        data[k] = []
        if r:
            d = r.json()
            assert len(d["items"]) == d["total"]
            data[k] = [
                x["downloadURL"]
                for x in d["items"]
                if x["downloadURL"].startswith("https://prd-tnm.s3.amazonaws.com/")
                and x["downloadURL"].endswith(".tif")
            ]
        print(k, len(data[k]), flush=True)
        m.save("catalog", data)
        if (
            sum(
                row.get("status") == 504
                for row in load("disk")["requests"]
                if row["host"] == "tnmaccess.nationalmap.gov"
            )
            >= 2
        ):
            break


if __name__ == "__main__":
    catalog()
