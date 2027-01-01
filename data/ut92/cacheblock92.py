"""Extra map and assessment checks for the four new, distinct Cache parcels."""

from native92 import *
import flags90, title91


def run():
    keys = {k: {} for k in geos() if k.startswith("UT|Cache|")}
    write(W / "cache", dict(checks=keys))
    flags90.run()
    with patch.object(
        title91,
        "read",
        lambda f: dict(lots=keys) if str(f) == "data/nv90/review.json" else read(f),
    ):
        title91.run()


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
