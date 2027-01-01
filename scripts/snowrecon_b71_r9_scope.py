"""Lane 9 source and boundary registration."""

from snowrecon_b71_r8_scope import *
import snowrecon_b71_r8_scope as prev
from unittest.mock import patch
from functools import partial

REF = "a66cd533b9bd38b98a11f0d5382ddac258387220"
F = Path("scripts/snowrecon_b71_r9_scope.json")
P = "docs/snowrecon_b71_r8"
rows = {d["id"]: d for d in read(P + ".json")["rows"]}
expanded = [x for x in points if rows[x["id"]]["verdict"] == "unresolved (hill window limit)"]
STORE = CACHE / "hok-b71-r9"
STORE.mkdir(exist_ok=True)


def disk():
    free = shutil.disk_usage(T).free
    with (T / "disk").open("a") as f:
        print(free, file=f)
    if free < 6 * 2**30:
        raise RuntimeError("disk pause", free)


def radius(x):
    p = sh.Point(x["point"])
    crs = core.local_crs(p)
    return core.from_metres(core.to_metres(p, crs).buffer(3000, quad_segs=64), crs)


def register():
    names = ["scripts/snowrecon_r156_scope.json", "docs/snowrecon_r156.json"]
    source = [subprocess.check_output(["git", "show", REF + ":" + p]) for p in names]
    s, d = map(json.loads, source)
    assert len(s["seeds"]) == 99 and len(d["sets"]) == 4878 and len(d["parcels"]) == 204
    reserved = sorted(set(d["parcels"]) | set(d["sets"]) | set(s["seeds"]))
    files = [P + m + ".json" for m in ["", "_ledger", "_census", "_lots", "_windows"]] + [
        "data/snowrecon_snowline.json",
        "scripts/snowrecon_site_rules.json",
        "scripts/snowrecon_b71_r9.md",
        "scripts/snowrecon_b71_r7_scope.json",
        "scripts/snowrecon_b71_r7_snow.py",
    ]
    write(
        F,
        dict(
            run156=REF,
            reserved=reserved,
            remote=dict(zip(names, map(sha, source))),
            pins={p: sha(Path(p).read_bytes()) for p in files},
            windows={x["id"]: fingerprint(mapping(radius(x))) for x in expanded},
        ),
    )


def tilekeys(x):
    with patch.object(prev, "circle", radius):
        return keys(x)


def path(k):
    p = coarse(k)
    return p if p.exists() else STORE / p.name


def fetch():
    import snowrecon_b71_r7_land as land

    land.guard = disk
    ks = sorted({k for x in expanded for k in tilekeys(x)})
    todo = [k for k in ks if not path(k).exists()]
    print(len(ks), len(todo), flush=True)

    def load(k):
        if not get(dem.GSI.format(layer="dem_png", z=14, x=k[0], y=k[1]), path(k)):
            path(k).write_bytes(b"")

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(load, todo))


if __name__ == "__main__":
    register()
