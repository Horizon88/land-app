"""Separate mapped line intersections from whole approach parcels."""

from snowrecon_b71_r19_queue import *


def routes():
    s = read(C / "newSite")
    ways = pickle.loads((C / "chubu/local").read_bytes())
    out = {}
    for h, t in s["variants"].items():
        path = sh.LineString(t["route"]["line"])
        land = north15.previous.nearby(path)
        areas = sorted(
            (v.local(path).distance(v.local(g)), name, v.local(path).intersection(v.local(g)).length)
            for name, g in land
            if v.local(path).distance(v.local(g)) <= 15000
        )
        hits = [
            dict(
                way=i,
                lift=tags.get("aerialway"),
                piste=tags.get("piste:type"),
                length=v.local(path).intersection(v.local(g)).length,
            )
            for i, tags, g in ways
            if (tags.get("piste:type") or tags.get("aerialway")) and path.intersects(g)
        ]
        crossed = {
            i: m for i, m in t["crossed"]["mapped"]["lots"].items() if s["accessScreen"][i]["inside"]
        }
        out[h] = dict(areas=areas, hits=hits, crossed=crossed)
        print(h[:6], areas[:1], hits, len(crossed))
    write(C / "lines", out)


if __name__ == "__main__":
    routes()
