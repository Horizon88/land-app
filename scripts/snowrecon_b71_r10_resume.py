"""Supplement the initial census only after matching Run 153’s complete Tohoku extract."""

from snowrecon_b71_r10_batch import town
from snowrecon_b71_r10_census import *


def resume(k):
    p = T / ("land" + k)
    d = read(p)
    if d["missing"]:
        assert d["missing"] == ["building", "piste", "lift", "winter"]
        gs = whole(k)
        flags = np.array(d["flags"], dtype="U20")
        for key, tree in osm(k, gs):
            flags[remove(gs, np.flatnonzero(flags == ""), tree, key)] = key
        for name in ("survey", "bound", "grain", "graph"):
            (T / (name + k)).unlink(missing_ok=True)
        write(p, dict(flags=flags.tolist(), missing=[]))
        del gs, flags
    if not (T / ("survey" + k)).exists():
        town(k)
        survey(k)


if __name__ == "__main__":
    assert read(T / "tohoku.pin")["sha256"] == read("docs/snowrecon_r153_census.json")["osm"]["osm"]
    codes = [k for k, t in read(T / "towns").items() if t["file"] and region(k) == "tohoku"]
    codes.sort(key=lambda k: -(T / ("whole" + k)).stat().st_size)
    with mp.get_context("fork").Pool(4, maxtasksperchild=1) as pool:
        list(pool.imap_unordered(resume, codes))
    assemble()
