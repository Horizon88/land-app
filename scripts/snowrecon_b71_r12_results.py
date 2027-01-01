"""Reconcile one outcome per shape and replay native survivors and closest misses."""

from snowrecon_b71_r12_native import *
from snowrecon_b71_r12_resume import priority
from snowrecon_b71_r10_report import facilities, travel
import snowrecon_b71_r12_caps as caps


def combined():
    configure()
    ledger = read(inp.B71_R10_LEDGER)
    c = read(CENSUS)
    rows = {}
    towns = {}
    for k in priority():
        t = c["towns"][k]
        x = read(T / ("resume" + k))
        assert sum(x["remaining"].values()) + len(x["queue"]) == x["total"]
        towns[k] = dict(
            name=t["name"],
            pending=x["remaining"],
            examined=x["total"],
            voids=ledger["bytown"].get(k, {}).get("unresolved (void)", 0),
            coarse=t["proofs"].get("coarse gap", 0),
            unproved=t["geometry"].get("unresolved", 0),
        )
        for q in x["queue"]:
            if q["shape"] in rows:
                prior = rows[q["shape"]]
                assert q["k"] == prior["k"] and q["keys"] == prior["keys"]
                towns[k].setdefault("sameGeometry", []).append(dict(shape=q["shape"], group=q["group"]))
                towns[k]["pending"]["same union, shared native result"] = len(towns[k]["sameGeometry"])
            else:
                rows[q["shape"]] = q
    for q in c["order"] + ledger["growth"]:
        if "cap" in ledger["results"][q["shape"]]:
            assert q["shape"] not in rows
            rows[q["shape"]] = dict(q, source="cap")
    for q in read(T / "altqueue"):
        rows[q["shape"]] = dict(q, source="alternate", also=q["shape"] in rows)
    # Shrink checks include subsets outside the retaining-member search.
    from snowrecon_b71_r12_dossier import shrink

    for h, q in shrink(selection(rows)[0]).items():
        rows.setdefault(h, q)
    return rows, towns


def result(q):
    p = T / (("cap" if q["source"] == "cap" else "trial") + q["shape"])
    return read(p)


def points(d):
    if d.get("fit", {}).get("attempt") and not d.get("votes"):
        a = d["fit"]["attempt"]
        d["reference"] = snow(a["line"][0], a["base_m"], False)
        d["basis"] = "failed lift start"
    return n.road.bases(d)


def prove(rows):
    bases = {q["shape"]: points(result(q)) for q in rows}
    while True:
        lookup = lru_cache(None)(n.road.nearest)
        needed = []
        roads = {}
        for h, ps in bases.items():
            rr = [dict(lookup(tuple(p)), index=i) for i, p in ps]
            # A road-only rejection needs proof at every successful base.
            roads[h] = sorted(
                rr,
                key=lambda t: (
                    0 if t["exact"] and t["m"] <= 1000 else 1 if t["lower"] <= 1000 else 2,
                    t["lower"],
                ),
            )
            needed.extend(r["needed"] for r in rr if r.get("needed"))
        if not needed:
            break
        before = len(list(DEST.glob("16-*")))
        acquire(needed)
        if len(list(DEST.glob("16-*"))) == before:
            break
    return roads


def verdict(rd):
    if rd["exact"] and rd["m"] <= 1000:
        return "pass"
    if rd["lower"] > 1000:
        return "road review"
    return "unresolved (road proof)"


def selection(rows):
    good = []
    misses = []
    for h, q in rows.items():
        d = result(q)
        if d["verdict"] == "road pending":
            good.append(q)
        if d["verdict"] == "fail":
            misses.append((d["relative"], h))
    top = [rows[h] for _, h in sorted(misses)[:20]]
    return good, top


def replay(q):
    d = result(q)
    z = caps.continued(q) if q["source"] == "cap" else measure(q)
    assert fingerprint(d) == fingerprint(z), q["shape"]
    return q["shape"], fingerprint(z)


def finish(rows):
    configure()
    good, top = selection(rows)
    roads = prove(good)
    roads.update(prove(top))
    write(T / "proofs", roads)
    verified = read(T / "verifiedAlt") if (T / "verifiedAlt").exists() else {}
    if (T / "verifiedNorth").exists():
        verified.update(read(T / "verifiedNorth"))
    checks = [q for q in good + top[:10] if q["shape"] not in verified]
    if any(q["source"] == "cap" for q in checks):
        caps.init()
        configure()
    for k in sorted({q["k"] for q in checks}):
        lots(k)
        with mp.get_context("fork").Pool(2) as pool:
            write(T / ("verified" + k), dict(pool.map(replay, [q for q in checks if q["k"] == k])))
    write(T / "top", [q["shape"] for q in top])


def publish(rows, towns):
    roads = read(T / "proofs")
    replays = read(T / "verifiedAlt") if (T / "verifiedAlt").exists() else {}
    for p in T.glob("verified?????"):
        replays.update(read(p))
    top = read(T / "top")
    out = {}
    hashes = {}
    for k in sorted(towns):
        group = [q for q in rows.values() if q["k"] == k]
        if not group:
            continue
        hs = ids(lots(k))
        hashes[k] = {
            i: hs[i]
            for i in sorted({i for q in group + towns[k].get("sameGeometry", []) for i in q["group"]})
        }
        for q in group:
            h = q["shape"]
            d = result(q)
            assert d["id"] == h
            r = dict(
                k=k,
                group=q["group"],
                source=q["source"],
                also=q.get("also", False),
                **{
                    key: d[key]
                    for key in (
                        "verdict",
                        "reason",
                        "margin",
                        "actual",
                        "unit",
                        "limit",
                        "relative",
                        "missing",
                    )
                    if key in d
                }
            )
            if q["source"] == "cap":
                r.update(
                    available=d["fit"]["fit_count"],
                    tested=len(d["votes"]),
                    best=max(t["median"] for t in d["votes"]),
                )
            if h in replays:
                assert replays[h] == fingerprint(d)
                r["replay"] = replays[h]
            if d["verdict"] == "road pending":
                rd = roads[h][0]
                i = rd["index"]
                t = d["votes"][i]
                r.update(
                    verdict=verdict(rd),
                    reason="rule-10 registry check pending",
                    road=rd.get("m") if rd["exact"] else None,
                    roadExact=rd["exact"],
                    lower=rd["lower"],
                    median=t["median"],
                    p25=t["p25"],
                    votes=t["votes"],
                    snow=t["base"]["cm"],
                    point=t["base"]["point"],
                    lift=d["lines"][i],
                )
                r["discretion"] = max(0, 150 - t["median"], 135 - t["p25"])
                if r["verdict"] == "road review":
                    r["reason"] = "confirmed road beyond 1000 m"
                    r["excess"] = rd["lower"] - 1000
                if r["verdict"] == "unresolved (road proof)":
                    r["reason"] = "road tile budget"
            out[h] = r
    pools = facilities()
    for r in out.values():
        if "point" in r:
            r["travel"] = travel(r["point"], pools)
    for h in top:
        t = result(rows[h])
        points(t)
        rd = roads[h][0]
        b = t["reference"] if rd["index"] is None else t["votes"][rd["index"]]["base"]
        out[h].update(
            point=rd["base"],
            basis=t.get("basis") if rd["index"] is None else "lift base",
            road=rd.get("m") if rd["exact"] else None,
            lower=rd["lower"],
            snow=b["cm"],
            travel=travel(rd["base"], pools),
            view=None,
        )
    for k, t in towns.items():
        here = [
            r
            for r in out.values()
            if r["k"] == k and (r["source"] in ("room", "unresolved") or r["also"])
        ]
        t["outcomes"] = collections.Counter(r["verdict"] for r in here)
        assert len(here) + sum(t["pending"].values()) == t["examined"], k
    write(T / "ledger12", dict(towns=towns, results=out, members=hashes, top=top))


if __name__ == "__main__":
    rows, towns = combined()
    if "verify" in sys.argv:
        finish(rows)
    if "publish" in sys.argv:
        publish(rows, towns)
