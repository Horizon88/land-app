"""Metered requests shared by this run only."""

import batch88 as b
from batch88 import *

D = Path("data/nv90")
W = b.W = edges.W = lots.WORK = lidar.W = n.WORK = measure.W = mosaic.W = Path(
    ".west/nv90"
)
W.mkdir(parents=True, exist_ok=True)
prior = read("data/ut88/review.json")


def checked(*args, **kw):
    report = subprocess.check_output(["df", "-h", "/"]).decode().splitlines()[-1]
    with (W / "root").open("a") as f:
        print(report.split()[3], file=f)
    if (
        int(subprocess.check_output(["df", "-k", "/"]).splitlines()[-1].split()[3])
        < 6 * 2**20
    ):
        (W / "stop").touch()
        raise RuntimeError("disk stop")
    return guarded(*args, **kw)


def utah():
    b.base = dict(prior, backup={})
    if not (W / "chosen").exists():
        with patch.object(b, "get_geo", lambda c, ids: get_geo(c, ids) if ids else {}):
            b.prepare()
    b.run()


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        utah()
