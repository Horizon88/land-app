"""Map checks on the complete three-lot Cache review block."""

from live90 import *
import diligence81 as d


def run():
    ids = sorted(
        k.split("|")[-1]
        for k in read("data/nv90/review.json")["lots"]
        if "16-110" not in k
    )
    p = sh.union_all(list(get_geo("Cache", ids).values()))
    g = transform(project(32612, 4326), p)
    record = dict(
        id="+".join(ids),
        lots=["+".join(ids)],
        county="Cache",
        state="UT",
        geometry=sh.geometry.mapping(g),
    )
    u = d.u
    u.W = W / "title91"
    u.W.mkdir(exist_ok=True)
    u.Q = u.W / "queries"
    u.ID = record["id"]
    u.LOTS = record["lots"]
    u.best = lambda: record
    u.meter = d.get
    if not (u.W / "UT.zip").exists():
        (u.W / "UT.zip").symlink_to(Path(".west/close66/UT.zip").resolve())
    u.title()


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
