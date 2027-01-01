"""Restore only the four unmeasured Summit footprints from #641."""

from native92 import *
from retry92 import retry
from publish88 import decision

base94 = read("data/ut92/review.json")


def run():
    opts = {
        k: v for k, v in base94["options"].items() if "15-layout cap" in v["status"]
    }
    assert len(opts) == 4
    geo = get_geo("Summit", [k.split("|")[-1] for k in opts])
    checks({"UT|Summit|" + i: g for i, g in geo.items()})
    journeys = []
    for k, v in opts.items():
        lot = base94["lots"][k]
        assert lot["boundary_ok"] and not any(
            b["area_m2"] for b in lot["boundaries"].values()
        )
        p = sh.from_wkb(stem(k).with_suffix(".wkb").read_bytes())
        g = transform(project(32612, 4326), p)
        assert (
            all(
                gate.site_fit(g)[x] == v["fit"][x]
                for x in ["r2", "n", "stations", "floor_m"]
            )
            and abs(p.area - v["area_m2"]) < 0.001
        )
        journeys.append([k, None, None, sh.geometry.mapping(g)])
    data = access.build(
        Path.home() / ".cache/snowrecon/story/access", [("ut94", journeys)]
    )
    write(W / "chosen", list(opts))
    measure_new()
    retry()
    for k, v in opts.items():
        l = read(stem(k).with_suffix(".lidar"))
        v.update(
            lidar=l,
            travel=travel(data, k),
            status=decision(l, v, base94["lots"]) if "inputs" in l else "pending_lidar",
        )
        print(k, v["status"], l.get("error"), flush=True)
    write(W / "slots", opts)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
