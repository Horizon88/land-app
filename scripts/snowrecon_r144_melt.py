"""Download only requested COG windows, or reproduce them offline from the byte ranges."""

import io, json, tempfile, datetime, hashlib, shutil, threading
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import rasterio
import numpy as np
from pyproj import Transformer
from snowrecon_r144 import D, read, inp, d, u, akas, aka, dates, geom, sh

C = D / "cog"
lock = threading.Lock()


def samples():
    stations = read(inp.SNOW_OBS_R141)["stations"]
    out = {}
    for k, s in stations.items():
        years = {
            **s.get("years", {}),
            **{
                y: q["cm"]
                for y, q in d["snow"]["stations"].get(k, {}).get("years", {}).items()
            },
        }
        years = {
            y: v
            for y, v in years.items()
            if 2019 <= int(y) <= 2026 and isinstance(v, (int, float))
        }
        if years:
            out[k] = dict(point=s["point"], years=years)
    for x in [u.rows[0], *dates, *akas[:5], aka]:
        line = x["paths"]["return"]
        for band, point in [
            ("base", line[-1]),
            ("return", line[len(line) // 2]),
            ("upper", line[0]),
        ]:
            out[x["id"] + "/" + band] = dict(point=point)
    return out


def window(asset, start, size, live):
    url = asset["href"]
    key = hashlib.sha256(f"{url}:{start}:{size}".encode()).hexdigest()
    path = C / key
    with lock:
        if not path.exists():
            if not live:
                raise FileNotFoundError(path)
            if len(list(C.iterdir())) >= 1980 or shutil.disk_usage(C).free < 6 * 2**30:
                raise RuntimeError("reserve")
            path.touch()
        elif not path.stat().st_size:
            raise ValueError("unavailable range")
    if path.stat().st_size == 0 and live:
        import requests

        try:
            with requests.get(
                url,
                headers={"Range": f"bytes={start}-{start+size-1}"},
                timeout=20,
                stream=True,
            ) as resp:
                if resp.status_code in (401, 403):
                    raise RuntimeError("restricted S1")
                if resp.status_code == 206 and resp.headers.get(
                    "Content-Range", ""
                ).startswith(f"bytes {start}-"):
                    raw = resp.raw.read(size)
                    if len(raw) == size:
                        path.write_bytes(raw)
        except requests.RequestException:
            pass
    raw = path.read_bytes()
    if len(raw) != size:
        raise ValueError("unavailable range")
    return raw


def pixels(asset, xy, live):
    h = window(asset, 0, asset.get("header", 16384), live)
    with Image.open(io.BytesIO(h)) as a:
        tags = a.tag_v2
        w = tags[322]
        nx = (a.width + w - 1) // w
        offsets = tags[324]
        sizes = tags[325]
    tf = rasterio.Affine(*asset["proj:transform"][:6])
    i, j = np.floor(~tf * tuple(xy.T)).astype(int)
    keys = (j // w) * nx + i // w
    digest = hashlib.sha256(h)
    ranges = [[0, len(h)]]
    result = np.zeros(len(i))
    with tempfile.NamedTemporaryFile() as f:
        f.write(h)
        for z in np.unique(keys):
            pos, n = offsets[z], sizes[z]
            raw = window(asset, pos, n, live)
            ranges.append([pos, n])
            digest.update(raw)
            f.seek(pos)
            f.write(raw)
        f.flush()
        with rasterio.open(f.name) as ds:
            for z in np.unique(keys):
                mask = keys == z
                arr = ds.read(
                    1, window=rasterio.windows.Window(z % nx * w, z // nx * w, w, w)
                )
                result[mask] = arr[j[mask] % w, i[mask] % w]
    band = asset["raster:bands"][0]
    result[result == 0] = np.nan
    return result * band.get("scale", 1) + band.get("offset", 0), dict(
        url=asset["href"], ranges=ranges, sha256=digest.hexdigest()
    )


def jobs():
    pts = samples()
    transform = Transformer.from_crs(4326, 32654, always_xy=True)
    by = {}
    for k, v in pts.items():
        x, y = transform.transform(*v["point"])
        tile = "54TWP" if y >= 4800000 else "54TVN" if x < 499980 else "54TWN"
        by.setdefault(tile, {})[k] = (x, y)
    for year in range(2019, 2027):
        src = {}
        for tag in "nseh":
            path = D / f"cat{tag}{year}"
            if path.stat().st_size and read(str(path) + ".pin")["status"] == 200:
                src.update({f["id"]: f for f in read(path)["features"]})
        for tile, group in by.items():
            selected = set()
            intervals = [("03-01", "03-25"), ("03-26", "04-30"), ("05-01", "06-30")]
            # Additional coverage for missing early snow or poorly separated melt dates.
            if tile != "54TWP" and year in (2019, 2020):
                intervals.append(("03-26", "04-25"))
            if (tile == "54TWN" and year in (2019, 2022, 2025, 2026)) or (
                tile == "54TVN" and year == 2025
            ):
                intervals.append(("03-01", "03-20"))
            for start, end in intervals:
                options = [
                    f
                    for f in src.values()
                    if f["properties"]["datetime"][:10] not in selected
                    and f["properties"].get("s2:nodata_pixel_percentage", 100) < 20
                    and f["id"].split("_")[1] == tile
                    and start <= f["properties"]["datetime"][5:10] <= end
                ]
                if options:
                    chosen = min(
                        options,
                        key=lambda x: (x["properties"]["eo:cloud_cover"], x["id"]),
                    )
                    selected.add(chosen["properties"]["datetime"][:10])
                    yield chosen, group


def footprint(k):
    site = k.split("/")[0]
    if site == u.rows[0]["id"]:
        return sh.union_all(
            [
                sh.geometry.shape(u.old["parcels"][i]["geometry"])
                for i in u.rows[0]["lots"]
            ]
        )
    return geom(next(x for x in dates + akas if x["id"] == site))


def cover(live=False):
    from snowrecon_r144 import core
    from unittest.mock import patch

    masks = {}
    pins = []
    for east in (138, 141):
        ids = []
        xy = []
        for k, v in samples().items():
            if int(v["point"][0] // 3) * 3 != east:
                continue
            x, y = Transformer.from_crs(4326, 32654, always_xy=True).transform(
                *v["point"]
            )
            lot = core.to_metres(footprint(k), 32654) if "/" in k else None
            for a in range(int(x // 20) - 8, int(x // 20) + 9):
                for b in range(int(y // 20) - 8, int(y // 20) + 9):
                    q = (a * 20 + 10, b * 20 + 10)
                    if np.hypot(x - q[0], y - q[1]) <= (
                        50 if lot is not None else 150
                    ) and (lot is None or lot.covers(sh.Point(q))):
                        xy.append(q)
                        ids.append(k)
        ll = np.column_stack(
            Transformer.from_crs(32654, 4326, always_xy=True).transform(*np.array(xy).T)
        )
        url = f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N42E{east}_Map.tif"
        asset = dict(href=url, header=262144)
        asset.update(
            {
                "proj:transform": [1 / 12000, 0, east, 0, -1 / 12000, 45],
                "raster:bands": [{}],
            }
        )
        with patch.object(Image, "MAX_IMAGE_PIXELS", 1400000000):
            z, pin = pixels(asset, ll, live)
        pins.append(pin)
        for k in sorted(set(ids)):
            hits = [(pt, v) for i, pt, v in zip(ids, xy, z) if i == k]
            clear = [p for p, v in hits if v != 10 and np.isfinite(v)]
            masks[k] = dict(
                trees=sum(int(v == 10) for p, v in hits),
                n=len(hits),
                open=len(clear),
                pixels=clear or [p for p, v in hits],
            )
    return masks, pins


def scene(job, live, masks):
    f, group = job
    result = dict(id=f["id"], day=f["properties"]["datetime"][:10], assets={}, obs={})
    asset = f["assets"]["scl"]
    tf = rasterio.Affine(*asset["proj:transform"][:6])
    allxy = []
    owners = []
    for k, (x, y) in group.items():
        for point in masks[k]["pixels"]:
            i, j = ~tf * point
            if 0 <= i < 5490 and 0 <= j < 5490:
                allxy.append(point)
                owners.append(k)
    if not owners:
        return result
    data = {}
    try:
        for key in ["scl", "green", "swir16"]:
            a = f["assets"][key].copy()
            if f["properties"].get("earthsearch:boa_offset_applied"):
                a["raster:bands"] = [dict(a["raster:bands"][0], offset=0)]
            data[key], result["assets"][key] = pixels(a, np.asarray(allxy), live)
    except ValueError:
        result["missing"] = "incomplete range"
        return result
    g, s = data["green"], data["swir16"]
    valid = np.isin(data["scl"], [4, 5, 6, 11]) & (g + s > 0)
    snow = (g - s) >= 0.4 * (g + s)
    for k in group:
        sel = valid & (np.asarray(owners) == k)
        result["obs"][k] = [int(sel.sum()), int((sel & snow).sum())]
    return result


def scenes(live=False):
    C.mkdir(exist_ok=True)
    masks, _ = cover(live)
    with ThreadPoolExecutor(5) as pool:
        return list(pool.map(lambda x: scene(x, live, masks), jobs()))


if __name__ == "__main__":
    import sys

    print(len(samples()), len(list(jobs())))
    result = scenes("--acquire" in sys.argv)
    print(len(list(C.iterdir())), len(result), sum(bool(t["obs"]) for t in result))


def bracket(observations):
    snow = [t for t, (n, s) in observations if n and 2 * s >= n]
    if not snow:
        return dict(reason="no clear snow")
    last = max(snow)
    dry = [t for t, (n, s) in observations if n and 2 * s < n and t > last]
    if not dry:
        return dict(reason="no subsequent clear ground")
    end = min(dry)
    days = [datetime.date.fromisoformat(i).timetuple().tm_yday for i in (last, end)]
    return dict(last=last, ground=end, gap=days[1] - days[0], day=sum(days) / 2)


def fit(obs):
    if len(set(x for x, y in obs)) < 2:
        return None
    x, y = np.array(obs).T
    return np.linalg.lstsq(np.column_stack((np.ones(len(x)), x)), y, rcond=None)[
        0
    ].tolist()


def verdict(p, stations, rmse):
    if len(p) < 6 or stations < 40 or rmse is None or rmse > 30:
        return "methods disagree"
    return u.summary(dict(enumerate(p)))["verdict"]


def study():
    from snowrecon_r144 import core, lidar, prior

    scenes_used = scenes()
    points = samples()
    masks, coverpins = cover()
    for k, v in masks.items():
        points[k]["cover"] = {i: n for i, n in v.items() if i != "pixels"}
    errors = []
    models = {}
    for year in map(str, range(2019, 2027)):
        train = {}
        for k, v in points.items():
            obs = [
                (f["day"], f["obs"][k])
                for f in scenes_used
                if f["day"].startswith(year) and k in f["obs"]
            ]
            b = bracket(obs)
            v.setdefault("melt", {})[year] = b
            if "day" in b and year in v.get("years", {}):
                train[k] = (b["day"], v["years"][year])
        for k, (day, cm) in train.items():
            model = fit([p for i, p in train.items() if i != k])
            if model:
                err = model[0] + model[1] * day - cm
                points[k]["melt"][year]["held_out_error_cm"] = err
                errors.append(err)
        model = fit(list(train.values()))
        models[year] = dict(train=list(train), model=model)
        for k, v in points.items():
            b = v["melt"][year]
            if "/" in k and "day" in b and model:
                b["prediction"] = model[0] + model[1] * b["day"]
    for k, v in points.items():
        if "/" not in k:
            continue
        site, band = k.split("/")
        g = (
            geom(next(x for x in dates + akas if x["id"] == site))
            if site != u.rows[0]["id"]
            else sh.union_all(
                [
                    sh.geometry.shape(u.old["parcels"][i]["geometry"])
                    for i in u.rows[0]["lots"]
                ]
            )
        )
        crs = core.local_crs(g)
        disk = core.to_metres(sh.Point(v["point"]), crs).buffer(50)
        sample = core.from_metres(disk.intersection(core.to_metres(g, crs)), crs)
        raw = lidar.surface(sample)
        z, tf, inside = lidar.resample(sample, *raw[:2], 3)
        z = z[inside & np.isfinite(z)]
        v["elevation_m"] = [float(z.min()), float(z.max())] if len(z) else None
        p = [q["prediction"] for q in v["melt"].values() if "prediction" in q]
        v["summary"] = (
            dict(
                n=len(p),
                median=float(np.median(p)),
                p10=float(np.percentile(p, 10)),
                share=sum(i >= 159.41 for i in p) / len(p),
            )
            if p
            else dict(n=0)
        )
        v["verdict"] = verdict(
            p,
            len({i for m in models.values() for i in m["train"]}),
            float(np.mean(np.square(errors)) ** 0.5) if errors else None,
        )
    eligible = [k for k in points if "/" not in k]
    covered = sorted(set(i for m in models.values() for i in m["train"]))
    assert len(list(C.iterdir())) <= 1980
    return dict(
        cover=coverpins,
        points=points,
        models=models,
        stations=eligible,
        covered=covered,
        rmse=float(np.mean(np.square(errors)) ** 0.5) if errors else None,
        bias=float(np.mean(errors)) if errors else None,
        n=len(errors),
        scenes=scenes_used,
    )
