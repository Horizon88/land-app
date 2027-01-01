"""Trace from the published endpoint, preserving service and legal uncertainty."""

from maps112 import *
from types import SimpleNamespace
import diligence81 as d
from snowrecon_lot_flags import PLOW


def route():
    u = d.u
    w = u.h.roads.w
    root = W / "access"
    root.mkdir(exist_ok=True)
    k = CACHE.split("|")[-1]
    f = root / (k + ".path")
    old = read("data/ut110/stops.json")[CACHE]["supported"]
    end = s.project(32612, 4326)(*old["connector"][0])
    original = w.build_graph

    def graph(rows, p, matched):
        return original(rows, SimpleNamespace(boundary=p), matched)

    if not f.exists():
        with patch.object(w, "build_graph", graph), patch.object(
            u.mt.requests, "get", d.get
        ):
            u.h.roads.route((root, k, "UT", sh.geometry.mapping(sh.Point(end))))
    data = read(f)
    assert abs(data["boundary_gap_m"] - old["road_m"]) < 0.01
    out = dict(
        gap_m=data["boundary_gap_m"], destination=data["destination"], segments=[]
    )
    for seg in data["segments"]:
        line = transform(s.project(4326, 32612), sh.LineString(seg["line"]))
        item = dict(
            kind=seg["class"],
            length_m=seg["length_m"],
            rights="unknown",
            winter="unknown",
        )
        for category, urls in [
            ("plow", [PLOW + "1", PLOW + "2"]),
            ("UDOT", [read("data/ut111/winter.json")[CACHE]["UDOT"]["url"]]),
        ]:
            try:
                gs = [
                    g
                    for url in urls
                    for _, g in shapes(url, line.buffer(20), "OBJECTID")
                ]
                item[category + "_within12_m"] = line.intersection(
                    sh.union_all(gs).buffer(12)
                ).length
            except Exception as e:
                item[category + "_error"] = error(e)
        out["segments"].append(item)
    write(D / "approach.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        route()
