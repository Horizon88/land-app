"""Use the existing Sentinel-2 calibration without changing a snow gate."""

from snowrecon_hok_b71_r5 import *
import snowrecon_r144_melt as melt
import hashlib, requests

cache = D5 / "ranges"
cache.mkdir(exist_ok=True)


def window(asset, start, size, live):
    url = asset["href"]
    key = hashlib.sha256(f"{url}:{start}:{size}".encode()).hexdigest()
    p = cache / key
    shared = melt.C / key
    if shared.exists() and shared.stat().st_size == size:
        return shared.read_bytes()
    if p.exists():
        return p.read_bytes()
    if not live or (cache / (key + ".error")).exists():
        raise ValueError("unavailable range")
    old.guard()
    for attempt in range(2):
        try:
            with requests.get(
                url,
                headers={"Range": f"bytes={start}-{start+size-1}", "Accept-Encoding": "identity"},
                timeout=20,
                stream=True,
            ) as r:
                if r.status_code in (401, 403):
                    (cache / (key + ".error")).write_text(str(r.status_code))
                    raise PermissionError(url)
                if r.status_code != 206 or not r.headers.get("Content-Range", "").startswith(
                    f"bytes {start}-{start+size-1}/"
                ):
                    raise ValueError(str(r.status_code))
                raw = r.raw.read(size + 1)
                if len(raw) != size:
                    raise ValueError("short read")
                p.write_bytes(raw)
                return raw
        except (requests.RequestException, ValueError) as e:
            if attempt:
                (cache / (key + ".error")).write_text(str(e))
                raise ValueError("missing range")


def cover(ll):
    if not ll:
        return np.array([]), None
    pin = read(m.inp.R144)["snow"]["cover"][0]
    asset = {
        "href": pin["url"],
        "header": 262144,
        "proj:transform": [1 / 12000, 0, 138, 0, -1 / 12000, 45],
        "raster:bands": [{}],
    }
    with patch.object(melt, "window", window), patch.object(melt.Image, "MAX_IMAGE_PIXELS", 1400000000):
        return melt.pixels(asset, np.asarray(ll), True)


def diagnostic():
    q = read(T / "short")[:3]
    data = read(m.inp.R144)["snow"]
    samples = {x["id"]: dict(point=x["point"]) for x in q}
    masks = {}
    results = {}
    for x in q:
        p = local(sh.Point(x["point"]))
        a = local(shape5(x))
        xy = [
            (u * 20 + 10, v * 20 + 10)
            for u in range(int(p.x // 20) - 3, int(p.x // 20) + 4)
            for v in range(int(p.y // 20) - 3, int(p.y // 20) + 4)
            if p.distance(sh.Point(u * 20 + 10, v * 20 + 10)) <= 50
            and a.covers(sh.Point(u * 20 + 10, v * 20 + 10))
        ]
        trees, pin = cover(sh.get_coordinates(geo(sh.points(xy))).tolist())
        clear = [pt for pt, v in zip(xy, trees) if np.isfinite(v) and v != 10]
        masks[x["id"]] = dict(pixels=clear or xy, n=len(xy), open=len(clear), pin=pin)
    with patch.object(melt, "window", window), patch.object(melt, "samples", lambda: samples):
        scenes = []
        for job in melt.jobs():
            result = melt.scene(job, True, masks)
            print(result["day"], result["obs"], flush=True)
            scenes.append(result)
    for x in q:
        key = x["id"]
        meltout = {}
        for year, v in data["models"].items():
            r = melt.bracket(
                [
                    (s["day"], s["obs"][key])
                    for s in scenes
                    if s["day"].startswith(year) and key in s["obs"]
                ]
            )
            if "day" in r and v["model"]:
                r["prediction"] = v["model"][0] + v["model"][1] * r["day"]
            meltout[year] = r
        stations = sorted(
            (local(sh.Point(v["point"])).distance(local(sh.Point(x["point"]))), k, v["years"])
            for k, v in data["points"].items()
            if "years" in v and v["years"]
        )[:3]
        results[key] = dict(melt=meltout, stations=stations, mask=masks[key])
    dump(
        T / "snow5",
        dict(results=results, scenes=scenes, rmse=data["rmse"], covered=len(data["covered"])),
    )


if __name__ == "__main__":
    diagnostic()
