"""Freeze reservations and gather public coarse evidence before native testing."""

from snowrecon_b71_r7_tiles import *
import numpy as np
import re
import snowrecon_dem as dem
from itertools import product

ROOT = CACHE / "hok-b71-r8"
ROOT.mkdir(exist_ok=True)
BASE = "5b925f5f3ca1f0c1f2faa2c4d9cbc1de01ba2196"
S8 = Path("scripts/snowrecon_b71_r8_scope.json")
C8 = Path("docs/snowrecon_b71_r8_census.json")
Y = "B71-R6-ef4c692cb508"
L7 = "docs/snowrecon_b71_r7_ledger.json"
R7 = "docs/snowrecon_b71_r7.json"
points = [x for x in seeds() if not x["lifts"]]


def circle(x):
    p = sh.Point(x["point"])
    crs = core.local_crs(p)
    return core.from_metres(core.to_metres(p, crs).buffer(2000, quad_segs=64), crs)


def freeze():
    files = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", BASE]).decode().splitlines()
    held = set()
    pins = {}
    for name in files:
        if re.search(r"/snowrecon_r15[234](?:_\w+)?\.json$", name):
            b = subprocess.check_output(["git", "show", BASE + ":" + name])
            pins[name] = sha(b)
            held.update(m.decode() for m in re.findall(rb"\b[0-9a-f]{64}\b", b))
    assert set(read(L7)["reserved"]) <= held
    assert not set(read(L7)["cover"]["lots"]) & held
    write(
        S8,
        dict(
            base=BASE,
            files=pins,
            count=len(held),
            digest=fingerprint(sorted(held)),
            pins={
                p: sha(Path(p).read_bytes())
                for p in (
                    L7,
                    R7,
                    "scripts/snowrecon_b71_r8.md",
                    "scripts/snowrecon_b71_r7_scope.json",
                    "docs/snowrecon_b71_r7_archives.json",
                )
            },
            windows={
                x["id"]: fingerprint(mapping(circle(x)) if not x["lifts"] else x["window"])
                for x in seeds()
            },
        ),
    )


def keys(x):
    a, b, c, d = circle(x).bounds
    u, v = map(int, core.tile_xy(d, a, 14))
    w, z = map(int, core.tile_xy(b, c, 14))
    return list(product(range(u, w + 1), range(v, z + 1)))


def coarse(k):
    name = "14-%s-%s.png" % k
    for folder in [
        CACHE / "r153-coarse",
        CACHE / "r151",
        CACHE / "r154",
        scan.resorts.CACHE,
        scan.routes.CACHE,
        ROOT,
    ]:
        if (folder / name).is_file():
            return folder / name
    return ROOT / name


def acquire_coarse():
    ks = sorted({k for x in points for k in keys(x)})
    missing = [k for k in ks if not coarse(k).exists()]
    print(len(ks), len(missing), flush=True)

    def one(k):
        p = coarse(k)
        if not get(dem.GSI.format(layer="dem_png", z=14, x=k[0], y=k[1]), p):
            p.write_bytes(b"")

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(one, missing))


if __name__ == "__main__":
    freeze()
