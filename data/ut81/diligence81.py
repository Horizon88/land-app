from geometry81 import *
from records import status
import sys

u = ut63


def best():
    p = sh.from_wkb(read(W / "Cache.geo")[ROOT])
    return dict(
        id=ROOT,
        lots=[ROOT],
        county="Cache",
        state="UT",
        geometry=sh.geometry.mapping(transform(project(32612, 4326), p)),
    )


def get(url, **kw):
    for key in ("stream", "timeout"):
        kw.pop(key, None)
    return edges.get(url, **kw)


def run(task):
    u.W = W
    u.Q = W / "queries"
    u.ID = ROOT
    u.LOTS = [ROOT]
    u.best = best
    u.meter = get
    if not (W / "UT.zip").exists():
        (W / "UT.zip").symlink_to(Path(".west/close66/UT.zip").resolve())
    if task == "access":
        u.access()
        with patch.object(
            u.lf, "get", lambda url, **kw: retrieve(url, **kw).json()
        ), patch.object(u.lf, "CACHE", ROOT):
            u.lf.plow(W)
    elif task == "title":
        u.title()
        u.minerals()
        write(W / "patents", u.patents(read(W / "title")["survey"]["sections"]))
    elif task == "sales":
        u.sales()


if __name__ == "__main__":
    run(sys.argv[1])
