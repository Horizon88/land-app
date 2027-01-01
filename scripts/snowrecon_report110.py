"""Isolated refresh and calibrated #689 replay for the Gallatin loop."""

import sys
import snowrecon_reach109 as old
import snowrecon_land109 as land
import snowrecon_sweep109 as sweep
from snowrecon_reach109 import (
    D as prior,
    base,
    read,
    save,
    ids,
    key,
    site,
    f,
    b,
    sh,
    edge,
    transform,
    native,
    patch,
    r,
    query,
    c,
    np,
)

US = prior.parent
D = US / "report-ready/mt96"
W = base.meter.ROOT / ".west/report110"
pair = "+".join(ids[1:])


def stage(name):
    D.mkdir(parents=True, exist_ok=True)
    base.D = D
    base.W = W
    return base.stage(name)


def refresh():
    stage("extra")
    with patch.multiple(old, D=D, W=W), patch.multiple(land, D=D, W=W):
        old.inventory()
        land.screen()
        land.refresh()
    south()


def south():
    save(D / "short.json", read(prior / "short.json"))
    with patch.multiple(old, D=D, W=W), patch.multiple(land, D=D, W=W):
        land.southern()


def control():
    with patch.multiple(old, D=D, W=W), patch.multiple(sweep, D=D, W=W):
        old.acquire()
        v = sweep.screen(list(old.options).index(pair), pair)
        assert (
            v["best"]["drop_m"] == 157.9189453125
            and v["best"]["road_m"] == 784.0867941459047
        )
        save(D / "loop.json", v)


def compare():
    """Separate scratch so screening the two replay groups cannot change MT96."""
    import snowrecon_close104 as close

    sub = D / "regional"
    scratch = W / "regional"
    sub.mkdir(exist_ok=True)
    folder = scratch / "mtblocks"
    folder.mkdir(parents=True, exist_ok=True)
    geo = {
        k: dict(geometry=v)
        for name in ["madison", "meagher"]
        for k, v in read(D / name / "upper-polygons.json").items()
    }
    save(folder / "ring", dict(records=geo))

    def local(name):
        base.D = sub
        base.W = scratch
        return base.stage(name)

    with patch.multiple(close, D=sub, W=scratch, stage=local):
        close.screen()
    assert set(read(sub / "land.json")) == set(geo)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
