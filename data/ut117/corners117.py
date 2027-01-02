"""Fresh SGID neighbourhoods around high-return PAD-US contacts, never mask-clipped."""

from edge117 import *
from source111 import identity
from block114 import identify
import block112 as b
import snowrecon_lot_flags as fl
from itertools import combinations
import compare as public71


def query(c, p):
    fs = edges.query(
        c,
        where="1=1",
        outFields="PARCEL_ID,OWN_TYPE",
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, p.bounds)),
        inSR=32612,
        outSR=32612,
        geometryPrecision=4,
        returnGeometry="true",
    )["features"]
    lots = defaultdict(list)
    for j, f in enumerate(fs):
        a = f["attributes"]
        i = a["PARCEL_ID"]
        if (
            not i
            or not re.fullmatch("[a-zA-Z0-9./ -]+", i)
            or not any(x.isdigit() for x in i)
        ):
            i = f"unkeyed:{j}"
        lots[i, a["OWN_TYPE"]].append(sh.make_valid(s.geometry(f["geometry"])))
    return {k: sh.union_all(v) for k, v in lots.items()}


def flags(c, group):
    from source111 import query as attrs

    out = {i: [] for i in group}
    try:
        for f in attrs(
            fl.sources("UT", c)[0].removesuffix("/query"),
            "PARCEL_ID,TOTAL_MKT_VALUE,PARCEL_ACRES,BLDG_SQFT,HOUSE_CNT,BUILT_YR,SUBDIV_NAME",
            s.ut63.clause(sorted(group)),
        ):
            a = f["attributes"]
            out[a["PARCEL_ID"]].append(
                dict(
                    built=bool(a["BLDG_SQFT"] or a["HOUSE_CNT"] or a["BUILT_YR"]),
                    subdivision=bool(a["SUBDIV_NAME"]),
                    signal=bool(
                        re.search(
                            "ski|resort|club|powder mountain|snowbasin",
                            a["SUBDIV_NAME"] or "",
                            re.I,
                        )
                    ),
                    high=fl.valuation(a["TOTAL_MKT_VALUE"], a["PARCEL_ACRES"], None)[
                        "high_assessed_value"
                    ],
                )
            )
    except Exception:
        pass
    return out


def token(c, i, g):
    if i.startswith("unkeyed"):
        return
    try:
        v = (
            identity(c, i)
            if c in ("Cache", "Summit")
            else identify(c, i, g) if c in ("Weber", "Morgan") else None
        )
        if v and all(v):
            return tuple(v)
    except Exception:
        pass


@lru_cache(None)
def trees(layer):
    with patch.object(public71, "W", grid.W):
        return public71.trees(layer)


def clip(g):
    pub = {"PAD-US": pad(g)[1]}
    for layer in public71.SERVICES:
        rect = g.envelope.buffer(100)
        ls = {code: bound.clipped(t, rect) for code, t in trees(layer).items()}
        if g.difference(sh.union_all(list(ls.values()))).area >= 0.1:
            url, col = b.SERVICES[layer]
            records = b.shapes(url, rect, col)
            if g.difference(sh.union_all([h for a, h in records])).area >= 0.1:
                raise ValueError("coverage")
            pub[layer] = sh.union_all(
                [
                    h.intersection(rect)
                    for a, h in records
                    if a[col] not in ("PVT", "Private")
                ]
            )
            continue
        pub[layer] = sh.union_all(
            [v for code, v in ls.items() if code not in ("PVT", "Private")]
        )
    return b.shared.permitted_footprint(g, pub)


def rank(p):
    try:
        return coarse(p)
    except Exception as e:
        return dict(pending_10m=type(e).__name__)


def run():
    old = exclusions()
    assert get117("calibration") == load116("calibration")
    batches = get117("corners") if (D / "corners.json").exists() else []
    shapes = read(W / "shapes") if (W / "shapes").exists() else {}
    for region, cs in regions.items():
        for c in cs:
            seeds = [
                v
                for v in read(W / "seeds")
                if v["county"] == c and v["gap_m"] == 0 and v["lot"] not in old
            ]
            seeds.sort(
                key=lambda v: (v["high_m"] < (v["fit"]["floor_m"] or 0), -v["proxy_m"])
            )
            for seed in seeds[: 2 if c in ("Cache", "Weber") else 1]:
                i = seed["lot"]
                key = "B%02d" % (len(batches) + 1)
                if any(x["county"] == c and x["anchor"] == i for x in batches):
                    continue
                r = dict(
                    region=region, county=c, anchor=i, block=key, ring=[], layouts=[]
                )
                batches.append(r)
                try:
                    g = cached(c)[i]
                    lots = query(c, g.buffer(100))
                    g = lots[i, "Private"]
                    if not cached(c)[i].buffer(99).envelope.covers(g):
                        lots = query(c, g.buffer(100))
                        g = lots[i, "Private"]
                    edge = pad(g)[0]
                    r.update(
                        public_gap_m=g.distance(edge),
                        sample_lots=len(lots),
                        fresh=sum(1 for j, _ in lots if j not in set_cache(c)),
                    )
                    r["fresh_private"] = []
                    for (j, kind), h in lots.items():
                        if kind == "Private" and j not in set_cache(c):
                            row = dict(lot=j)
                            if j in old:
                                row["status"] = "prior or excluded ID"
                            elif j.startswith("unkeyed"):
                                row["status"] = "unknown ID"
                            else:
                                row.update(rank(h))
                            r["fresh_private"].append(row)
                    t = token(c, i, g)
                    r["control_signal"] = (
                        bool(affiliation72.terms(t[0]) or t[0] in s.us72.operating())
                        if t
                        else None
                    )
                    r["identity"] = "available" if t else "unknown"
                    group = {i: g}
                    for (j, kind), h in sorted(lots.items(), key=lambda a: str(a[0])):
                        if i == j or g.distance(h) > 5:
                            continue
                        shared_m = g.boundary.intersection(h.boundary).length
                        reason = "public or other class"
                        if kind == "Private":
                            if j in old:
                                reason = "previously handled or excluded"
                            elif not shared_m:
                                reason = "no shared edge"
                            else:
                                u = token(c, j, h) if t else None
                                reason = (
                                    "unknown"
                                    if not u
                                    else (
                                        "same"
                                        if t == u
                                        else (
                                            "different"
                                            if all(x != y for x, y in zip(t, u))
                                            else "partial"
                                        )
                                    )
                                )
                                if reason == "same":
                                    group[j] = h
                        r["ring"].append(
                            dict(
                                lot=j,
                                edge_m=shared_m,
                                gap_m=g.distance(h),
                                overlap_m2=g.intersection(h).area,
                                relation=reason,
                            )
                        )
                    r["flags"] = flags(c, group)
                    r["gross"] = rank(sh.union_all(list(group.values())))
                    if not t or r["public_gap_m"] > 0:
                        r["status"] = "identity unavailable" if not t else "no contact"
                        continue
                    kept = {}
                    r["cuts"] = {}
                    for j, h in group.items():
                        kept[j], cuts = clip(h)
                        r["cuts"][j] = dict(checks=cuts, remaining_m2=kept[j].area)
                    for size in range(min(3, len(group))):
                        for more in combinations(sorted(set(group) - {i}), size):
                            ids = [i, *more]
                            p = sh.union_all([kept[j] for j in ids])
                            row = dict(lots=ids)
                            r["layouts"].append(row)
                            if p.is_empty or any(
                                kept[i].boundary.intersection(kept[j].boundary).length
                                == 0
                                for j in more
                            ):
                                row.update(status="no retained edge or area")
                                continue
                            fit = n.nw.snow(transform(grid.inv, p))
                            k = key + "-" + str(len(r["layouts"]))
                            row.update(
                                rank(p), fit=fit, key=k, area_m2=p.area, status="queued"
                            )
                            shapes[k] = p.wkb_hex
                    r["status"] = "screened"
                except Exception as ex:
                    r["status"] = "unresolved " + type(ex).__name__
                    import traceback

                    print(
                        [
                            (f.name, f.lineno)
                            for f in traceback.extract_tb(ex.__traceback__)
                        ],
                        flush=True,
                    )
                finally:
                    print(key, c, r["status"], len(r["layouts"]), flush=True)
                    save117("corners", batches)
                    write(W / "shapes", shapes)


@lru_cache(None)
def set_cache(c):
    return set(cached(c))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", request):
        run()
