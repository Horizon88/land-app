"""Recreate Honshu eligibility, exact grain order and the missing coarse cases offline."""

from snowrecon_b71_r10_batch import town
from snowrecon_b71_r10_census import *
from snowrecon_b71_r10_land import land
from snowrecon_b71_r10_archive import extract
from snowrecon_b71_r7_scope import fingerprint
import sys


def priority():
    elevations = {}
    for i in (7, 8, 9):
        for row in read(f"docs/snowrecon_b71_r{i}.json")["rows"]:
            k = row["code"]
            b = row.get("vote", {}).get("base") or row.get("reference") or {}
            if b.get("live") == "pass" and k and not k.startswith("01") and b.get("z") is not None:
                elevations[k] = max(elevations.get(k, 0), b["z"])
    towns = read(CENSUS)["towns"]
    return sorted(
        [
            k
            for k, t in towns.items()
            if t["file"] and (k in elevations or k[:2] in ("02", "03", "05", "06"))
        ],
        key=lambda k: (
            0 if k in elevations else 1 if k.startswith("03") else 2,
            -elevations.get(k, 0),
            k,
        ),
    )


def prepare(k):
    c = read(CENSUS)
    t = c["towns"][k]
    assert k in priority()
    extract((k, t))
    assert read(T / ("stats" + k))["sha256"] == t["sha256"]
    if not (T / ("land" + k)).exists():
        # Compute masks one town at a time to keep only one archive in memory.
        import snowrecon_b71_r10_land as mask
        from unittest.mock import patch

        def only(p):
            if p == T / "towns":
                return {k: t}
            return read(p)

        assert read(T / (region(k) + ".pin"))["sha256"] == c["osm"][region(k)]["sha256"]
        with patch.object(mask, "read", only):
            land(k[:2])
    f = read(T / ("land" + k))
    assert not f["missing"] and f["flags"].count("") == t["eligible"]
    if not (T / ("grain" + k)).exists():
        town(k)
    rows = read(T / ("grain" + k))
    assert fingerprint(rows) == t["grain"]
    print(k, "matched", len(rows), flush=True)


if __name__ == "__main__":
    with mp.get_context("fork").Pool(2, maxtasksperchild=1) as pool:
        list(pool.imap_unordered(prepare, sys.argv[1:] or priority()))
