"""1 m product discovery for the two positive reliefs, even though returns fail."""

from surface70 import *

TNM = "https://tnmaccess.nationalmap.gov/api/v1/products"


def lookup():
    targets = {k for k, r in read(D / "AK-triage.json").items() if r["relief_m"] >= 150}
    out = {}
    for k, g in parcels("AK"):
        if k not in targets:
            continue
        data = get(
            TNM,
            params=dict(
                bbox=",".join(map(str, g.bounds)),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
                outputFormat="JSON",
            ),
        ).json()
        assert not data["errors"] and data["total"] == len(data["items"])
        out[k] = dict(
            source=TNM,
            products=[i["downloadURL"] for i in data["items"]],
            status="pending_lidar",
        )
        print(k, data["total"])
    assert set(out) == targets
    save(D / "lidar.json", out)


if __name__ == "__main__":
    lookup()
