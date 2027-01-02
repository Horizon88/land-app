"""Run the prior lane's bounded reader in an isolated module instance."""

import importlib.util as util
from pathlib import Path
import json

spec = util.spec_from_file_location("meter121", "data/ut120/run120.py")
meter = util.module_from_spec(spec)
spec.loader.exec_module(meter)
m = meter.m
m.shared.append(m.W)
m.W = Path(".west/ut121-scratch")
m.marker = ".lane-UsaD121"
m.D = Path("data/ut121")
counties = ["Sanpete", "Sevier", "Beaver", "Piute", "Iron", "Garfield"]


def read(path):
    return json.loads(Path(path).read_text())


if __name__ == "__main__":
    assert not (m.D / "disk.json").exists()
    m.save("disk", dict(requests=[], bytes=0, cleanup=[]))
    m.cleanup("start")
    old = read("data/ut120/uintas-results.json")
    w = read("data/ut120/weber-results.json")
    assert all(
        not r.get("endpoints", {}).get("supported")
        for r in [*old.values(), *w.values()]
    )
    m.save(
        "prior",
        dict(
            source="#768",
            weber=len(w),
            uintas=len(read("data/ut120/uintas.json")),
            shortlist=len(old),
            measured=sum("endpoints" in r for r in old.values()),
            no_product=sum(not r["products"] for r in old.values()),
            partial=sum(r["status"] == "pending_lidar" for r in old.values()),
            qualified=0,
        ),
    )
    m.cleanup("Part 0")
