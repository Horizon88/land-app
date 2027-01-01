"""Rebuild pinned public-coordinate inventory and index inputs without network access."""

from snowrecon_b71_r12_readmit import *
import snowrecon_b71_r10_archive as archive
import snowrecon_b71_r10_osm as index
import snowrecon_b71_r10_land as land
from snowrecon_b71_r12_permit import follow


def run(k):
    t = read(CENSUS)["towns"][k]
    assert not k.startswith("01") and hashfile(archive.verified(t["file"])) == t["sha256"]
    archive.extract((k, t))
    print(k, "ready", flush=True)


def flags(k):
    c = read(CENSUS)
    t = c["towns"][k]
    assert read(T / ("stats" + k))["sha256"] == t["sha256"]
    assert read(T / (region(k) + ".pin"))["sha256"] == c["osm"][region(k)]["sha256"]
    with patch.object(land, "read", lambda p: {k: t} if p == T / "towns" else read(p)):
        land.land(k[:2])
    f = read(T / ("land" + k))
    assert not f["missing"] and f["flags"].count("") == t["eligible"]


if __name__ == "__main__":
    if "flags" in sys.argv:
        follow(
            flags,
            "land",
            lambda k: (T / ("stats" + k)).exists() and (T / (region(k) + ".pin")).exists(),
            2,
        )
    elif "index" in sys.argv:
        name = sys.argv[-1]
        src = (
            Path.home() / ".cache/snowrecon/hok-b71-r10/tohoku.osm.pbf"
            if name == "tohoku"
            else T / "chubu.pbf"
        )
        assert hashfile(src) == read(CENSUS)["osm"][name]["sha256"]
        index.build(name, src)
    else:
        baseline = read("docs/snowrecon_b71_r12_forest.json")["towns"]
        order = sorted(priority(), key=lambda k: len(baseline[k]), reverse=True)
        print([(k, len(baseline[k])) for k in order], flush=True)
        towns = read(CENSUS)["towns"]
        write(T / "towns", {k: towns[k] for k in order})
        with mp.get_context("fork").Pool(4, maxtasksperchild=1) as pool:
            list(pool.imap_unordered(run, order))
