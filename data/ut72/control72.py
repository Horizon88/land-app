"""A failing subset of native pixel controls is sufficient to reject LAZ fill."""

from catalog72 import *
from select71 import PRODUCTS
from snowrecon_jeff_lpc import PDAL, idw
import subprocess, numpy as np, json, hashlib


def check():
    path = WORK / "laz"
    if not path.exists():
        k = pending()[19]
        d = get(
            PRODUCTS,
            params=dict(
                datasets="Lidar Point Cloud (LPC)",
                bbox=read(OUT / "alternates.json")[k]["bbox"],
                max=100,
                outputFormat="JSON",
            ),
        ).json()
        save(
            path,
            [
                (a["downloadURL"], a.get("sizeInBytes"))
                for a in d["items"]
                if "Central QL2" in a["title"]
            ],
        )
    urls = read(path)
    print(urls[:1], flush=True)
    x, b, r, y = read(WORK / "19/block.info")["bounds"]
    z = np.load(WORK / "19/block.npy")
    for url, size in urls:
        if not url.lower().endswith(".laz"):
            continue
        tile = WORK / url.split("/")[-1]
        if not tile.exists():
            tile.write_bytes(get(url).content)
        meta = json.loads(subprocess.check_output([PDAL, "info", "--metadata", tile]))[
            "metadata"
        ]
        l = max(x, int(meta["minx"]) + 5)
        h = min(y, int(meta["maxy"]) - 5)
        rr = min(r, int(meta["maxx"]) - 5)
        bb = max(b, int(meta["miny"]) + 5)
        if rr - l < 60 or h - bb < 60:
            continue
        yy, xx = np.nonzero(np.isfinite(z[y - h : y - bb, l - x : rr - x]))
        if len(yy) < 1000:
            continue
        j = len(yy) // 2
        cx = l + xx[j]
        cy = h - yy[j]
        pts = WORK / "ground.csv"
        pipe = [
            str(tile),
            dict(type="filters.expression", expression="Classification == 2"),
            dict(type="filters.reprojection", out_srs="EPSG:32612"),
            dict(type="filters.crop", bounds=f"([{cx-64},{cx+64}],[{cy-64},{cy+64}])"),
            dict(
                type="writers.text",
                filename=str(pts),
                order="X,Y,Z,Classification",
                keep_unspecified=False,
                precision=6,
            ),
        ]
        subprocess.run(
            [PDAL, "pipeline", "--stdin"], input=json.dumps(pipe).encode(), check=True
        )
        ground = np.loadtxt(pts, delimiter=",", skiprows=1)
        sel = (np.abs(l + xx - cx) < 62) & (np.abs(h - yy - cy) < 62)
        ax = l + xx[sel]
        ay = h - yy[sel]
        obs, n = idw(ground, np.c_[ax + 0.5, ay - 0.5])
        errors = np.abs(obs - z[y - ay, ax - x])[n > 0]
        if len(errors) and (errors > 0.5).any():
            result = dict(
                url=url,
                sha256=hashlib.sha256(tile.read_bytes()).hexdigest(),
                center=[int(cx), int(cy)],
                aligned_controls=len(errors),
                outside_half_m=int((errors > 0.5).sum()),
                max_abs_m=float(errors.max()),
                accepted=False,
            )
            save(OUT / "control.json", result)
            print(result)
            return
    raise ValueError("No verified rejection, full gate still required")


if __name__ == "__main__":
    check()
