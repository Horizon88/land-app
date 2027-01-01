from check115 import *
from maps112 import DA, WEB, AG
from snowrecon_top_leads import UT_CE, ce
from row114 import viewer
import sale112, access111


def evidence():
    lots = {i: sh.from_wkb(g) for i, g in read(W / "raw").items()}
    p = sh.union_all([lots[i] for i in pair])
    line = sh.LineString(
        next(iter(read("data/ut114/230070012-stops.json").values()))["inside"][
            "connector"
        ]
    )
    out = {}
    for name, u in [
        ("NCED", ce.NCED),
        ("UGRC", UT_CE),
        ("agreements", DA),
        (
            "UDOT",
            read("data/ut94/review.json")["pair"]["checks"]["winter"]["terminal"][
                "source"
            ][:-6],
        ),
    ]:
        u = u.removesuffix("/query")
        v = out[name] = dict(url=u)
        try:
            meta = fetch(u, params={"f": "json"}).json()
            col = next(
                f["name"] for f in meta["fields"] if f["type"] == "esriFieldTypeOID"
            )
            rows = shapes(u, line.buffer(25) if name == "UDOT" else p.union(line), col)
            q = sh.union_all([h for _, h in rows])
            v.update(
                count=len(rows),
                area_m2=p.intersection(q).area,
                connector_m=line.intersection(q).length,
                near12_m=line.intersection(q.buffer(12)).length,
                nearest_m=None if q.is_empty else q.distance(p),
            )
        except Exception as e:
            v.update(error=error(e))
        save("layers", out)
    for term in [
        "Weber County Utah snow plow routes",
        "Weber County Utah conservation easements",
        "Weber County Utah land exchange",
    ]:
        try:
            r = fetch(AG, params=dict(f="json", q=term, num=50)).json()
            out[term] = dict(
                total=r["total"],
                relevant=[
                    a["id"]
                    for a in r["results"]
                    if re.search(
                        "plow|snow route|easement|land exchange", a["title"], re.I
                    )
                ],
            )
        except Exception as e:
            out[term] = dict(error=error(e))
    save("layers", out)
    with patch.object(sale112, "CACHE", "UT|Weber|" + "+".join(pair)), patch.object(
        sale112, "D", D
    ), patch.object(sale112, "geos", lambda key: {i: lots[i] for i in pair}):
        with patch.object(sale112.market, "sales", weber_sales):
            sale112.run()


def weber_sales(rows):
    rows[0]["county"] = "Weber"
    return original(rows)


original = sale112.market.sales


def extra():
    v = dict(url=viewer, block="ownership_unverified")
    try:
        v["available"] = "fields" in fetch(viewer, params=dict(f="json")).json()
    except Exception as e:
        v["error"] = error(e)
    save("wasatch", v)
    key = "00-0000-2111"
    k, r = next(iter(read("data/ut114/" + key + "-stops.json").items()))
    stop = r["supported"]
    assert stop["start_m"] >= r["fit"]["floor_m"] and stop["road_m"] <= 1000
    ring = read("data/ut114/" + key + "-ring.json")["edges"]
    keys = parts(k)
    lots = s.get_geo("Morgan", keys)
    groups = {}
    out = {}
    for i, g in lots.items():
        v = identify("Morgan", i, g)
        out[i] = groups.setdefault(v, len(groups) + 1) if v and all(v) else None
    save(
        "morgan",
        dict(
            blocks=out,
            supported=stop,
            fit=r["fit"],
            vertical_short_m=150 - r["prior"]["vertical_m"],
            excluded=r["longest"],
            below=r["closest"],
            external=len(ring),
        ),
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        evidence()
        extra()
