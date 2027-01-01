"""Publish failures and unresolved footprints separately, without a lead."""

from snowrecon_r151_native import *
import snowrecon_access as access
from snowrecon_r151_backup import backup


def travel(cards, misses):
    folder = Path.home() / ".cache/snowrecon/story/access"
    access.sources(folder)
    origins = {x["id"]: x["point"] for x in cards}
    bases = {
        x["id"]: x["base"]["point"]
        for x in read(inp.HOK_B71)["ledger"]
        if x.get("stage") == "road"
    }
    for x in misses:
        if not x["travel"]:
            origins[x["ref"]] = bases[x["ref"]]
            x["travelOrigin"] = "measured lift base"
    with patch.object(
        access,
        "centers",
        lambda rows: {i: {"survey": tuple(pt)} for i, pt in origins.items()},
    ):
        table = access.build(folder, [])
    for x in [*cards, *misses]:
        if x.get("travel"):
            continue
        i = x.get("id") or x["ref"]
        row = table["plots"][i]
        x["travel"] = {}
        for name, j in zip(
            ("strip", "public", "airline", "major", "centre", "50k", "100k"),
            (0, 1, 3, 5, 6, 9, 10),
        ):
            p = table["points"][row[2 * j]]
            x["travel"][name] = [
                p[1 if j < 6 else 0],
                access.distance(origins[i], p[-2:]),
            ]


def build():
    d = read(OUT)
    traces = read(T / "traces")
    gs = load("blocks")
    cards = []
    results = {}
    pins = {}
    assert not d["lots"].keys() & exclusions()[0]
    for i in d["queue"]:
        z = read(T / f"trial-{i}")
        f = z["fit"]
        assert not f.get("capped")
        row = d["rows"][i]
        for k in row["keys"]:
            pins[k] = digest(locate(k))
        if z["trials"]:
            v = traces[str(i)]
            assert all(t["median"] < 145 for t in v)
            t = max(v, key=lambda t: t["median"])
            z.update(traces=v, reason="return", limit=150, margin=150 - t["median"])
            g = gs[i]
            cards.append(
                dict(
                    id=r.gid(g),
                    block=i,
                    point=t["base"]["point"],
                    geometry=sh.geometry.mapping(g),
                    line=f["lines"][t["index"]]["line"],
                    track=t["reference"],
                    median=t["median"],
                    p25=t["p25"],
                    votes=t["votes"],
                    count=len(row["members"]),
                    town=d["towns"][row["towns"][0]]["name"],
                )
            )
        else:
            reason = f.get("reason")
            limit = f.get("limit")
            if reason == "cross":
                limit = m.free.lift.TBAR_MAX_CROSS
            if reason == "land":
                limit = 300 if f.get("constraint") == "short" else 10
            z.update(
                reason=reason or f.get("pending"), limit=limit, margin=f.get("margin")
            )
        z["status"] = "pending" if f.get("pending") or f["coverage"] < 1 else "fail"
        results[i] = z
    cards.sort(key=lambda x: -x["median"])
    b = backup()
    travel(cards, b["rows"])
    summary = collections.Counter(x["status"] for x in results.values())
    out = dict(
        summary=summary,
        results=results,
        cards=cards,
        pins=pins,
        newKeys=sorted(k for k in pins if locate(k).parent == CACHE),
        backup=b,
        centres=CENTRES,
        band=sh.geometry.mapping(band().simplify(0.0001)),
        towns=d["towns"],
        scope=d["scope"],
        layerStatus=dict(
            cover="not triggered", road="not triggered", runout="not triggered"
        ),
        coverage=dict(
            roadKeys=0,
            archiveSource="MOJ pin index joined to N03 municipality codes",
            lane4=AFTER,
        ),
    )
    print(summary, len(pins), len(out["newKeys"]), len(b["rows"]), flush=True)
    dump(inp.R151, inp.stamped(inp.R151, out))


if __name__ == "__main__":
    build()
