from run122 import util, Path, read, requests
from contextlib import contextmanager
from unittest.mock import patch
import forest120 as f, inventory120 as inv, maps112, dem120 as dem, recovery119 as replay

spec = util.spec_from_file_location("meter123", "data/ut120/run120.py")
meter = util.module_from_spec(spec)
spec.loader.exec_module(meter)
m = meter.m
m.shared.extend([m.W, Path(".west/ut121-scratch"), Path(".west/ut122-scratch")])
m.W = Path(".west/ut123-scratch")
m.marker = ".lane-UsaD123"
m.D = Path("data/ut123")
counties = ["Grand", "San Juan"]


@contextmanager
def live():
    with meter.metered(), patch.object(f.edges, "get", f.fetch), patch.object(
        maps112, "fetch", f.fetch
    ), patch.object(f, "m", m), patch.object(inv, "m", m), patch.object(
        inv, "COUNTIES", counties
    ), patch.object(
        dem, "m", m
    ), patch.object(
        replay.gates.sl, "fetch", replay.local
    ):
        yield


if __name__ == "__main__":
    assert not (m.D / "disk.json").exists()
    m.save("disk", dict(requests=[], bytes=0, cleanup=[]))
    m.cleanup("start")
    prior = read("data/ut122/rings.json")
    assert all(r["status"] == "no_untried_neighbour" for r in prior.values())
    m.save(
        "prior",
        dict(
            rings={k: v["status"] for k, v in prior.items()},
            uintas=read("data/ut122/coverage.json")["U10-1"]["missing"],
            qualified=0,
        ),
    )
