"""Bounded shared GSI tile cache. No retries on refusals or missing tiles."""

from snowrecon_b71_r7_land import *
import snowrecon_hok_b71_r5 as v
from concurrent.futures import ThreadPoolExecutor
import threading

D = CACHE / "hok-b71-r7"
D.mkdir(exist_ok=True)


@lru_cache(None)
def locate(k):
    p = v.location5(k)
    if p.exists():
        return p
    for folder in (
        "hok-b71-r6",
        "r153",
        "r151",
        "r152",
        "honshu-amx-nearmiss",
        "tohoku-sweep",
        "honshu-belt-sweep",
        "honshu-amx-belt",
        "honshu-retry",
    ):
        f = CACHE / folder / p.name
        if f.is_file():
            return f
    return D / p.name


def init():
    v.h.location = locate
    v.h.init()


def acquire(keys):
    stop = threading.Event()

    def one(k):
        if stop.is_set():
            return
        p = locate(k)
        url = (
            v.m.r.dem.GSI.format(layer="dem1a_png", z=17, x=k.split("/")[1], y=k.split("/")[2])
            if k.startswith("17/")
            else scan.RDCL_URL.format(k)
        )
        try:
            if not get(url, p):
                p.write_bytes(b"")
            elif k.startswith("17/"):
                assert p.read_bytes().startswith(b"\x89PNG")
            else:
                assert read(p)["type"] == "FeatureCollection"
        except (PermissionError, RuntimeError):
            stop.set()
            raise
        except requests.RequestException:
            p.with_suffix(".error").write_text("transient failure after retry")
            return

    for z, glob, limit in [("17", "dem1a*", 3000), ("16", "16-*", 300)]:
        missing = [
            k
            for k in dict.fromkeys(keys)
            if k.startswith(z + "/")
            and not locate(k).exists()
            and not locate(k).with_suffix(".error").exists()
        ]
        room = limit - len(list(D.glob(glob)))
        assert room >= 0
        if not missing:
            continue
        with ThreadPoolExecutor(2) as pool:
            for i, _ in enumerate(pool.map(one, missing[:room])):
                if i % 100 == 0:
                    print(z, i, len(missing), flush=True)


def prefetch():
    init()
    keys = [k for x in seeds() for k in v.tilekeys(shape(x["window"]))]
    acquire(keys)


if __name__ == "__main__":
    prefetch()
