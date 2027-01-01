"""Apply Run 143 to the mapped route with native samples and counted WorldCover ranges."""

from snowrecon_b71_r17_sources import *
import snowrecon_b71_r13_flow as flow
import hashlib, requests


def ranged(asset, start, size, live):
    try:
        return flow.original(asset, start, size, False)
    except ValueError:
        pass
    url = asset["href"]
    key = hashlib.sha256(f"{url}:{start}:{size}".encode()).hexdigest()
    if (
        len(source.log) >= 21
        or any(
            t["name"] == key or (t["url"] == url and t.get("status") in [401, 403]) for t in source.log
        )
        or (flow.a.cache / (key + ".error")).exists()
    ):
        raise ValueError("range unavailable")
    subprocess.run(["df", "-h", "."], check=True)
    disk()
    item = dict(name=key, url=url, start=start, size=size)
    source.log.append(item)
    try:
        with requests.get(
            url,
            headers={"Range": f"bytes={start}-{start+size-1}", "Accept-Encoding": "identity"},
            stream=True,
            allow_redirects=False,
            timeout=20,
        ) as res:
            item["status"] = res.status_code
            if res.status_code != 206 or not res.headers.get("Content-Range", "").startswith(
                f"bytes {start}-{start+size-1}/"
            ):
                raise ValueError("no range")
            b = res.raw.read(size + 1)
            if len(b) != size:
                raise ValueError("short range")
            item["sha256"] = sha(b)
            (flow.a.cache / key).write_bytes(b)
            return b
    except requests.RequestException as e:
        raise ValueError("range unavailable") from e
    finally:
        write(source.manifest, source.log)


def cover(ll):
    if not ll:
        return np.array([]), None
    url = read(v.m.inp.R144)["snow"]["cover"][0]["url"].replace("N42E138", "N39E138")
    assert all(138 <= x < 141 and 39 <= y < 42 for x, y in ll)
    asset = {
        "href": url,
        "header": 262144,
        "proj:transform": [1 / 12000, 0, 138, 0, -1 / 12000, 42],
        "raster:bands": [{}],
    }
    with patch.object(flow.a.melt, "window", ranged), patch.object(
        flow.a.melt.Image, "MAX_IMAGE_PIXELS", 1400000000
    ):
        return flow.a.melt.pixels(asset, np.asarray(ll), True)


def acquire(keys):
    used = read(R / "used17")
    want = [u for u in keys if not locate17(u).exists()]
    fetch17(want[: 1200 - len(used)], "17")


if __name__ == "__main__":
    setup17()
    startweb()
    rows = read(R / "ao")["rows"]
    h = min(rows, key=lambda h: rows[h]["distance"])
    x = read(W / ("risk" + h) / "routed")[0]
    with patch.object(flow, "T", R), patch.object(flow, "path", locate17), patch.object(
        flow, "acquire13", acquire
    ), patch.object(flow.previous, "cover", cover):
        flow.audit(x)
