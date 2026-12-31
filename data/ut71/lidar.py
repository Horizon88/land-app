from select71 import *
from hashlib import sha256


def window(url, a, b):
    path = W / url.split("/")[-1]
    mark = W / f"{path.name}.{a}-{b}"
    if not mark.exists():
        for i in range(2):
            try:
                r = get(url, headers={"Range": f"bytes={a}-{b}"})
                assert (
                    r.status_code == 206
                    and r.headers["Content-Range"].startswith(f"bytes {a}-{b}/")
                    and len(r.content) == b - a + 1
                )
                with path.open("r+b" if path.exists() else "wb") as fp:
                    fp.seek(a)
                    fp.write(r.content)
                mark.touch()
                break
            except requests.HTTPError as ex:
                if ex.response.status_code < 500 or i:
                    raise
            except requests.Timeout:
                if i:
                    raise
    return path


def header1(url):
    try:
        with rasterio.open(window(url, 0, 131071)) as ds:
            print(
                url.split("/")[-1],
                ds.res,
                ds.block_shapes,
                ds.crs,
                ds.transform.c % 1,
                ds.transform.f % 1,
                flush=True,
            )
    except Exception as e:
        print(type(e).__name__, str(e)[:55], flush=True)


def targets():
    ski = read(W / "ski")
    return [(i, k) for i, k in enumerate(order()[:30]) if not ski[k]["trigger"]][:15]


if __name__ == "__main__":
    urls = sorted({u for i, k in targets() for u in read(W / f"{i}.tiles")})
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(header1, urls))
