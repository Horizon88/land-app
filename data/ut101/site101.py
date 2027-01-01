"""Use the verified return end as the origin. Split the straight gap for rights review only."""

from refs101 import *
from types import SimpleNamespace
import diligence81 as d
from pathlib import Path
import sys

old = read("data/ut100/review.json")
key = "UT|Summit|CD-728+CD-729"
pair = old["options"][key]
u = d.u


def setup():
    c = read(D / "control.json")
    assert (
        outcome(
            read(D / "comparisons.json"),
            direct=c["signal"] or any(q["built_out"] for q in c["lots"].values()),
        )
        == "unresolved"
    )
    u.ID = "CD-728+CD-729"
    u.LOTS = PAIR
    u.W = W / "pair"
    u.W.mkdir(exist_ok=True)
    u.Q = u.W / "queries"
    u.Q.mkdir(exist_ok=True)
    u.best = lambda: dict(
        id=u.ID, lots=PAIR, county="Summit", state="UT", geometry=pair["outline"]
    )
    u.meter = d.get
    if not (u.W / "UT.zip").exists():
        (u.W / "UT.zip").symlink_to(Path(".west/close66/UT.zip").resolve())


def title():
    # The legacy title helper expects a single geometry. Supply the union for both query keys.
    jobs = u.top.jobs
    with patch.object(
        u.top,
        "jobs",
        lambda r, geom: jobs(r, {("UT", i): geom["UT", PAIR[0]] for i in PAIR}),
    ):
        u.title()
    u.sales()
    v = u.patents(read(u.W / "title")["survey"]["sections"])
    out = dict(
        glo=dict(
            snapshot=v["snapshot"],
            sections=len(v["sections"]),
            hits=sum(a["snapshot_hits"] for a in v["sections"].values()),
        ),
        **{k: read(u.W / k) for k in ["title", "ce", "sale"]}
    )
    safe(out)
    write(D / "title.json", out)


def road():
    h = u.h
    root = u.W / "roads"
    root.mkdir(exist_ok=True)
    path = root / (u.ID + ".path")
    end = pair["routes"]["return"]["line"]["polyline"][-1]
    w = h.roads.w
    original = w.build_graph

    def graph(rows, p, matched):
        return original(rows, SimpleNamespace(boundary=p), matched)

    if not path.exists():
        with patch.object(w, "build_graph", graph), patch.object(
            u.mt.requests, "get", u.meter
        ):
            h.roads.route((root, u.ID, "UT", sh.geometry.mapping(sh.Point(end))))
    data = read(path)
    if data["boundary_gap_m"]:
        gap = data["boundary_gap_m"]
        print("TIGER distance", gap, flush=True)
        assert abs(gap - pair["lidar"]["inputs"]["road_m"]) < 0.01
        data["segments"].insert(
            0,
            dict(
                line=[end, data["segments"][0]["line"][0]],
                length_m=gap,
                source=None,
                **{"class": "unmapped gap"}
            ),
        )
        data["boundary_gap_m"] = 0
        write(path, data)
    u.access()
    a = read(u.W / "access")
    for s in a["crossings"]:
        s["winter"] = {
            "plowed": "winter_maintained",
            "unknown": "unknown",
            "seasonal": "seasonal",
        }[s["winter"]]
    out = dict(
        checked=date.today().isoformat(),
        segments=[
            dict(
                kind=s["class"],
                length_m=s["length_m"],
                winter=sorted(
                    set(q["winter"] for q in a["crossings"] if q["segment"] == j)
                ),
            )
            for j, s in enumerate(data["segments"])
        ],
        **{
            k: a[k]
            for k in (
                "crossings",
                "terminal",
                "unknown_m",
                "legal",
                "total_m",
                "pending_retry",
                "network",
            )
            if k in a
        }
    )
    safe(out)
    write(D / "winter.json", out)
    print(out["segments"], out.get("terminal"), len(out["crossings"]))


if __name__ == "__main__":
    setup()
    with patch.object(edges.requests, "request", bounded):
        {"title": title, "road": road}[sys.argv[1]]()
