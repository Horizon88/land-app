"""Rank 389 only. No terrain source is admitted on a partial or unvalidated return."""

from measure68 import TEMP, OUT, D, read, save, private, sh, nw
from collect import guarded
from snowrecon_rank_mt61 import MT, TILES, independent
import subprocess


def eligible(quality, controls):
    return (
        quality == "QL2"
        and independent(controls)
        and all(
            c["same_steep"]
            and abs(c["delta"]["return_m"]) <= 0.5
            and abs(c["delta"]["vert_above_floor_m"]) <= 0.5
            for c in controls
        )
    )


def query():
    raw = private(389)
    fits = {}
    for key, v in read(D / "389.json")["layouts"].items():
        g = sh.union_all([raw[i] for i in key.split("+")])
        fits[key] = nw.snow(g)
        assert fits[key] == v["fit"] and fits[key]["floor_m"] is not None
    bbox = ",".join(map(str, sh.union_all(list(raw.values())).buffer(0.005).bounds))
    import collect

    collect.WORK = TEMP

    def fetch(k, url, params):
        path = TEMP / k
        if not path.exists():
            subprocess.run(["df", "-k", "."], check=True)
            response = guarded(url, params=params, timeout=60)
            response.raise_for_status()
            data = response.json()
            if data.get("error") or data.get("exceededTransferLimit"):
                raise ValueError(str(data.get("error")))
            save(path, data)
        return read(path)

    out = {"bbox": bbox, "layouts": len(fits), "sources": [nw.TNM, MT, TILES]}
    for k, ds in [
        ("dem", "Digital Elevation Model (DEM) 1 meter"),
        ("lpc", "Lidar Point Cloud (LPC)"),
    ]:
        d = fetch(k, nw.TNM, dict(bbox=bbox, datasets=ds, max=500, outputFormat="JSON"))
        assert d["total"] == len(d["items"])
        out[k] = [v["title"] for v in d["items"]]
        print(k, len(out[k]), flush=True)
    for k, url, fields in [
        (
            "msl",
            MT,
            "ProjectName,QualityLevel,CollectionStatus,ProjectDownload,Year_Collected",
        ),
        ("tiles", TILES, "Tile_ID,ProjName,AcquisitionDate"),
    ]:
        d = fetch(
            k,
            url + "/query",
            dict(
                f="json",
                geometry=bbox,
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnGeometry="false",
                outFields=fields,
            ),
        )
        out[k] = [f["attributes"] for f in d["features"]]
        print(k, len(out[k]), out[k][:3], flush=True)
    save(OUT / "source389.json", out)


if __name__ == "__main__":
    query()
