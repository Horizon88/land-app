from run import *
from desk import single

traces = e.paths()

kept = read(W / "new-kept")
roles = read(W / "variants")
native = read(D / "native.json")
shapes = read(W / "shapes")
checks = read(W / "rule10")
for control in checks["controls"]:
    control["land"] = "excluded · resort or club land"
for n, tag in enumerate(shapes):
    native[tag]["identity"] = read(W / f"grid{n}.identity")
    roles[tag]["reason"] = native[tag]["sweep"]["status"]
for name, value in dict(
    roles=roles,
    rule10=checks,
    native=native,
    rings={i: v for i, v in read(W / "rings").items() if i in kept},
    boundary=kept,
    requests=read(W / "log"),
    disk=read(W / "tiles"),
    fallback=read(W / "grid0.first"),
    inventory={i: v for i, v in ends.items() if v["range"] == "Crazies"},
).items():
    save(D / (name + ".json"), value)

rows = []
for k in read(W / "chosen"):
    rank = ends[blocks[k]["best"]]["rank"]
    tags = [t for t in shapes if roles[t]["rank"] == rank]
    base = str(rank) + "|base"
    v = roles[tags[0] if tags else base]
    g = (
        shapes[tags[0]]
        if tags
        else sh.geometry.mapping(
            transform(
                edge.ll,
                single(
                    [sh.from_wkb(kept[i]["retained"]) for i in v["lots"]],
                    transform(edge.xy, traces[v["trace"]][1]),
                ),
            )
        )
    )
    rows.append(
        dict(
            id=f"MT127-{rank}",
            rank=rank,
            parcels=v["lots"],
            parent=k,
            outline=g,
            fit=v["fit"],
            windows=tags,
            road_m=v["road_m"],
            result=v["reason"],
        )
    )
save(P / "layouts.json", rows)
