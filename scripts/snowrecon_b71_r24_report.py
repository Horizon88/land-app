"""Uonuma survey dossier and audit data for the capped search."""

from snowrecon_b71_r24_measure import *
import snowrecon_b71_r23_replay as replay
import snowrecon_b71_r23_exact as exact


def packet():
    old = doc("b71_r22")
    ctx = old["context"]
    ids = ["77706", "215897"]
    members = {i: doc("b71_r22_census")["towns"]["15225"]["lots"][i]["hash"] for i in ids}
    adj = set().union(*(ctx["adj"][j] for j in ids)) - set(members.values())
    pair = {}
    for x in read(D24 / "complete"):
        x["town"] = "15225"
        x["trial"]["status"] = "survey hold"
        x["route"] = {
            k: (
                u
                if k == "gate"
                else {j: v0 for j, v0 in u.items() if j in ("metres", "connectors", "reason")}
            )
            for k, u in x["route"].items()
        }
        pair[x["id"]] = x
    p = v.local(sh.geometry.shape(x["members"][0]))
    former = []
    for a in doc("b71_r6")["cards"]:
        if a["pref"] != "15":
            continue
        d = p.distance(v.local(sh.Point(a["point"])))
        if d <= 15000:
            former.append(
                dict(m=d, **{k: a[k] for k in ("name", "classification", "sources", "status", "point")})
            )
    return dict(
        newSites=pair,
        context=read(D24 / "context"),
        former=former,
        land={i: ctx["plots"][h]["land"] for i, h in members.items()},
        members=members,
        neighbours={h: ctx["plots"][h] for h in sorted(adj)},
        risk=old["detail"]["risk"],
        sources=read(D24 / "public"),
        roadTile=read(D24 / "receipts"),
        worldCover=read(D24 / "ranges"),
    )


def replay24(item):
    i, k, g, h, r = item
    replay.polygon = exact.polygon = shape24
    _, raw = m.run((k, g, h))
    assert raw["reason"] == r["reason"] and abs(raw.get("margin", 0) - r.get("margin", 0)) < 1e-6, (
        i,
        raw,
        r,
    )
    if r["reason"] == "fit":
        return dict(group=g, trial=raw, **exact.projected((k, g, h, raw)))
    x = replay.witness(k, g, h, raw)
    line = v.local(sh.LineString(x["attempt"]["line"]))
    x.update(
        row=i,
        roles={j: line.intersection(lots24(k)[j]).length for j in g},
        voidPixels=raw["voidPixels"],
        keys=raw["keys"],
    )
    return x


def rows24():
    return {i: r for i, r in map(json.loads, (D24 / "out15225").open())}


def front24():
    c, jobs = stage24()
    write(D24 / "control", rep.control(doc("b71_r21")["corridor"]))
    roads24(c["towns"]["15225"])
    rows = rows24()
    trials = [(*j, rows[j[0]]) for j in jobs if j[0] in rows]
    ranked = sorted(
        (j for j in trials if j[-1]["reason"] in ("pitch", "cross")),
        key=lambda j: (j[-1]["margin"] / (30 if j[-1]["reason"] == "pitch" else 8), j[3]),
    )
    selected = ranked[:20] + [j for j in trials if j[-1]["reason"] == "fit"]
    print(len(selected), len(trials), flush=True)
    pool = replay.facilities()
    exact.crb.solver()
    todo = [j for j in selected if not (D24 / ("replay" + str(j[0]))).exists()]
    with mp.get_context("fork").Pool(2) as workers:
        for i, x in zip(todo, workers.imap(replay24, todo)):
            if "snow" in x:
                x["travel"] = replay.travel(x["snow"]["point"], pool)
            write(D24 / ("replay" + str(i[0])), x)
            print(i[0], i[-1]["reason"], i[-1].get("margin"), flush=True)
    write(D24 / "selected", [i[0] for i in selected])


if __name__ == "__main__":
    front24()
