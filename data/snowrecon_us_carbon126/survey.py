"""Manual Carbon follow-up. Reuse the #805 readers and pinned grid."""

import sys, os
from pathlib import Path

E = Path(__file__).resolve().parent
prior = E.parent / "snowrecon_us_carbon125"
sys.path.insert(0, str(prior))
import collect as c
from collect import W, t, sh, save, read, projected
from blocks import fit, transform, Transformer, permitted_footprint

c.D = E
c.log = E / "requests.json"
c.events = read(c.log) if c.log.exists() else []


def survey():
    W.mkdir(exist_ok=True)
    import native as raw

    raw.D = E
    raw.acquire()
    assert read(W / "grid") == read(prior / "grid.json")
    if not (W / "block").exists():
        t.block()
    t.layers()
    t.wy_service = lambda n: c.sources["wy" + str(n)]
    t.conservation()
    assert read(W / "block")["flags"] == read(prior / "operating.json")["flags"]


if __name__ == "__main__":
    survey()
