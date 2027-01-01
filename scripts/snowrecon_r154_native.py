"""Only run after publishing the pinned census."""

from snowrecon_r154_audit import *


def stage2():
    c = read(inp.R154_CENSUS)
    gs = load("stage2")
    replay.DEST = rep.DEST = cache154
    for k in c["queue"]:
        g = gs[k]
        keys = c["lots"][k]["keys"]
        assert few.c.digest(g) == k
        with patch.object(belt, "guard", guard154):
            assert acquire152(keys)
        x = measure(g, keys)
        print(k, str(x["fit"])[:330], str(x["trials"])[:170], flush=True)
        assert measure(g, keys) == x
        x["pins"] = {key: digest(path(key)) for key in keys}
        x["empty"] = [key for key in keys if not path(key).stat().st_size]
        x["samples"] = []
        if x["trials"]:
            raise ValueError("replay the CR-B lines before publishing")
        line = diagnostic(g, keys, x["fit"])
        if line:
            x["diagnostic"] = line
            x["samples"].append(attempt_void(line["line"], keys))
        dump(T / "new154", x)


if __name__ == "__main__":
    stage2()


def new_details(online=False):
    c = read(inp.R154_CENSUS)
    (k,) = c["queue"]
    g = load("stage2")[k]
    row = c["lots"][k]
    x = read(T / "new154")
    assert (
        x["fit"]["coverage"] == 1 and not x["trials"] and x["fit"]["reason"] == "cross"
    )
    a = x["diagnostic"]
    p = a["line"][0]
    cmkey = hs.climate.mesh_code(*p[::-1])
    with patch.object(hs.climate, "CACHE", ROOT / "closed"):
        cm = hs.climate.load_mesh(
            {cmkey}, read("scripts/snowrecon_g02_22.json")["sha256"], source="G02-22"
        )[cmkey]
    snow = dict(
        code=cmkey,
        mesh={"G02-22": cm},
        required=FLOOR["threshold"] + FLOOR["se"],
        live=hs.climate.verdict(cm, FLOOR["threshold"], FLOOR["se"]),
    )
    rep.DEST = replay.DEST = cache154
    with patch.object(belt, "guard", guard154):
        road = rep.road(p, x["pins"], online)
    card = dict(
        id=k,
        block=k,
        town=c["towns"][row["code"]]["name"],
        point=p,
        line=a["line"],
        count=1,
        reason="cross",
        limit=8,
        margin=x["fit"]["margin"],
        outcome="fail",
        origin="diagnostic base only",
        geometry=sh.geometry.mapping(g),
        road=road,
        snow=snow,
        view=row["view"],
    )
    travel([card], [])
    with patch.object(hs.g.c, "DIR", ROOT / "closed"):
        _, tree = hs.g.c.lots(row["code"])
    assert few.c.digest(tree.geometries[row["index"]]) == k
    neighbors = {}
    v = local(g)
    for j in tree.query(g.buffer(0.0002)):
        if j == row["index"]:
            continue
        w = tree.geometries[j]
        t = local(w)
        gap = v.distance(t)
        if gap > 5:
            continue
        cut = v.intersection(t)
        neighbors[few.c.digest(w)] = dict(
            gap=gap,
            area=t.area,
            shared=v.boundary.intersection(t.boundary).length,
            overlap=cut.area,
            width=width(cut) if cut.area else None,
        )
    x.update(
        cause="lift cross-slope",
        status="fail",
        towns=[card["town"]],
        neighbors=neighbors,
        land=row["layers"],
        reference=card,
    )
    dump(T / "niigata", x)
