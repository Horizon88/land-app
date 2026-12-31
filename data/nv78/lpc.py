from gap import *
import subprocess
from snowrecon_jeff_lpc import PDAL, idw
from concurrent.futures import ThreadPoolExecutor


def fetch(i):
    url = i["downloadURL"]
    tile = W / url.split("/")[-1]
    if not tile.exists():
        tile.write_bytes(edges.get(url).content)
    return tile


from scipy.spatial import cKDTree


from controls78 import strict


def audit():
    items = json.load(open(W / "lpc"))["items"]
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(fetch, items))
    result = {}
    keys = [k for k in json.load(open("data/gate76d/nevada.json")) if "8340014" in k]
    bounds, z, m, (j, i) = gap(keys[0])
    x, b, r, y = m["bounds"]
    xy = np.c_[x + i + 0.5, y - j - 0.5]
    _, _, other, (jj, ii) = gap(keys[1])
    assert np.array_equal(
        xy, np.c_[other["bounds"][0] + ii + 0.5, other["bounds"][3] - jj - 0.5]
    )
    for name in ["EastCentral", "UpperHumboldt"]:
        points = []
        for tile in sorted(W.glob("*" + name + "*.laz")):
            out = W / "ground.csv"
            pipe = [
                str(tile),
                dict(type="filters.expression", expression="Classification == 2"),
                dict(type="filters.reprojection", out_srs="EPSG:32611"),
                dict(type="filters.crop", bounds="([666930,667590],[4545150,4545690])"),
                dict(
                    type="writers.text",
                    filename=str(out),
                    order="X,Y,Z,Classification",
                    keep_unspecified=False,
                    precision=6,
                ),
            ]
            subprocess.run(
                [PDAL, "pipeline", "--stdin"],
                input=json.dumps(pipe).encode(),
                check=True,
            )
            points.append(np.loadtxt(out, delimiter=",", skiprows=1, ndmin=2))
            out.unlink()
        pts = np.vstack([a for a in points if len(a)])
        count = int((cKDTree(pts[:, :2]).query(xy)[0] <= 1).sum())
        win = next(a for a in m["windows"] if name in a["url"])
        with rasterio.open(Path(".west/d76") / win["url"].split("/")[-1]) as ds:
            raw = ds.read(
                1, window=rasterio.windows.Window(*win["window"]), masked=True
            ).filled(np.nan)
        yy, xx = np.where(np.isfinite(raw))
        sel = (
            (x + xx > 666935)
            & (x + xx < 667585)
            & (y - yy > 4545155)
            & (y - yy < 4545685)
        )
        ax, ay = xx[sel][::10], yy[sel][::10]
        values, num = idw(pts, np.c_[x + ax + 0.5, y - ay - 0.5])
        err = np.abs(values - raw[ay, ax])[num > 0]
        assert not strict(count, len(xy), err)
        result[name] = dict(
            covered=count,
            controls=len(err),
            outside_half=int((err > 0.5).sum()),
            maximum=float(err.max()) if len(err) else None,
        )
    print(result)
    (W / "gap").write_text(
        json.dumps(
            dict(
                footprints=keys,
                bounds=bounds,
                missing=len(xy),
                products=[a["downloadURL"] for a in items],
                checks=result,
                result="pending_lidar_final",
            )
        )
    )


if __name__ == "__main__":
    audit()
