from layout128 import *
from snowrecon_wy103 import distances


def surveys():
    parts = {i: sh.from_wkb(v) for i, v in read(m.W / "kept").items()}
    sites = {
        "A": dict(
            id="A · Survey window · WY|19820210000500", outline=load("carbon")["line"]
        )
    }
    regions = {}
    travel = {}
    for x in ends():
        k = ("AB" if x["region"] == "Absaroka" else "SR") + str(x["order"])
        g = transform(edge.ll, route(x))
        sites[k] = dict(
            id=k + " · Return trace · WY|" + "+".join(load("ends")[x["id"]]["lots"]),
            outline=sh.geometry.mapping(g),
        )
        regions[k] = sh.union_all(
            [
                sh.geometry.shape(v["geometry"])
                for v in read(m.W / "rows")
                if v["pid"] in load("ends")[x["id"]]["lots"]
            ]
        )
        travel[k] = x["id"]
    for j, v in enumerate(load("batch"), 1):
        k = "FC" + str(j).zfill(2)
        g = transform(edge.ll, parts[v["root"]])
        sites[k] = dict(
            id=k + " · Survey window · WY|" + v["root"], outline=sh.geometry.mapping(g)
        )
        regions[k] = g
        travel[k] = v["root"]
    for k, v in load("layouts").items():
        if v["status"] in ("covered", "component review", "separate footprint"):
            continue
        p = sh.union_all([parts[i] for i in v["lots"]])
        if "#" in k:
            p = sh.get_parts(p)[int(k.split("#")[-1]) - 1]
        regions[k] = transform(edge.ll, p)
    m.save("sites", sites)
    m.save("lookup", travel)
    m.save("travel", dict(distances(regions), A=load("carbon")["travel"]))


if __name__ == "__main__":
    surveys()
