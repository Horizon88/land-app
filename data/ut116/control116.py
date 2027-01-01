"""Reconstruct the anonymous reference cohort without persisting identities."""

from check115 import *
from datetime import date
import affiliation72
from refs111 import webref
from maps112 import DA

D = Path("data/ut116")
prior = get
triple = prior("gates")["lots"]


def load116(k):
    return read(D / (k + ".json"))


def put(k, v):
    write(D / (k + ".json"), v)


def guard(*args, **kw):
    if int((W / "bytes").read_text() or 0) > 490 * 2**20:
        raise RuntimeError("reserve")
    return guard102(*args, **kw)


def refs(c, groups):
    hits = {}
    empty = []
    for gs in groups.values():
        region = sh.union_all(gs)
        for att, g in shapes(
            fl.sources("UT", c)[0].removesuffix("/query"), region.buffer(1), "PARCEL_ID"
        ):
            if g.intersection(region).length <= 0:
                continue
            i = att["PARCEL_ID"]
            if i and re.fullmatch("[0-9-]+", i):
                hits[i] = g
            else:
                empty.append(g)
    return hits, empty


def alt(c, g):
    u, k = {
        "Weber": (a.VIEW, "PARCEL_ID"),
        "Cache": (s.us72.COUNTY.removesuffix("/query"), "tax_id"),
        "Morgan": (urls["Morgan"][0], "OBJECTID"),
    }[c]
    geom = g.representative_point()
    fs = query(
        u,
        k,
        "1=1",
        True,
        geometryType="esriGeometryPoint",
        geometry=f"{geom.x},{geom.y}",
        inSR=32612,
        outSR=32612,
    )
    matches = []
    for f in fs:
        q = sh.make_valid(s.geometry(f["geometry"]))
        if q.intersection(g).area >= 0.99 * max(g.area, q.area):
            matches.append(f["attributes"][k])
    if len(matches) != 1 or not matches[0]:
        return None
    key = str(matches[0])
    if c == "Weber":
        return identify(c, key, g)
    if c == "Cache":
        return identity(c, key)
    return identify(c, key, g)


def supplement(c, i, g, src):
    # Require an unambiguous spatial join for a replacement identifier.
    src.append("SGID serial cross-check")
    pt = g.representative_point()
    fs = query(
        fl.sources("UT", c)[0].removesuffix("/query"),
        "SERIAL_NUM",
        "1=1",
        True,
        geometryType="esriGeometryPoint",
        geometry=f"{pt.x},{pt.y}",
        inSR=32612,
        outSR=32612,
    )
    keys = set()
    for f in fs:
        key = re.sub(r"[^0-9]", "", str(f["attributes"]["SERIAL_NUM"] or ""))
        if len(key) != 9 or key == i:
            continue
        q = sh.make_valid(s.geometry(f["geometry"]))
        if q.intersection(g).area >= 0.99 * max(g.area, q.area):
            keys.add(key)
    if len(keys) != 1:
        return None
    src.append("assessor via alternate parcel key")
    return webref(keys.pop())


def audit():
    raw = geometry()
    p = sh.union_all(list(raw.values()))
    members = [identify("Weber", i, None) for i in ids]
    t = members[0]
    assert t and all(t) and all(compare(t, v) == "match" for v in members)
    put(
        "screen",
        dict(
            checked=str(date.today()),
            block=len(members),
            parent=any(affiliation72.terms(v) for v in t),
            operating=t[0] in s.us72.operating(),
            exclusions=[
                compare(t, identify("Weber", i, None))
                for i in load("../ut108/review")["excluded"]["Weber #481/#496"]
            ],
        ),
    )
    lines = land114.runs(p)
    groups = {}
    for g in sh.get_parts(lines):
        groups.setdefault(
            tuple(int(x // 3000) for x in g.centroid.coords[0]), []
        ).append(g)
    table = []
    totals = {}
    for c in ["Weber", "Cache", "Morgan"]:
        hits, empty = refs(c, groups)
        print(c, len(hits), len(empty), flush=True)

        def check(job):
            i, g = job
            src = [
                "SGID LIR",
                dict(
                    Weber="Weber GeoGizmo and assessor",
                    Morgan="Morgan parcel service",
                    Cache="Cache parcel service",
                )[c],
            ]
            try:
                r = (
                    compare(t, identity(c, i) if c == "Cache" else identify(c, i, g))
                    if i
                    else "unknown"
                )
            except Exception as ex:
                src.append(error(ex))
                r = "unknown"
            initial = r
            if r == "unknown":
                src.append("county spatial join at 99% mutual coverage")
                try:
                    r = compare(t, alt(c, g))
                except Exception as ex:
                    src.append(error(ex))
            if r == "unknown" and c == "Weber":
                try:
                    r = compare(t, supplement(c, i, g, src))
                except Exception as ex:
                    src.append(error(ex))
            return dict(
                county=c,
                keyed=bool(i),
                initial=initial,
                date=str(date.today()),
                sources=src,
                outcome={"different": "no_match", "match": "match"}.get(
                    r, "unresolved"
                ),
                comparison=r,
            )

        with ThreadPoolExecutor(3) as pool:
            rows = list(
                pool.map(
                    check,
                    [(i, hits[i]) for i in sorted(hits)] + [(None, g) for g in empty],
                )
            )
        totals[c] = dict(
            distinct=len(hits),
            keyless=len(empty),
            initial=Counter(v["initial"] for v in rows),
            result=Counter(v["outcome"] for v in rows),
        )
        print(totals[c], flush=True)
        table.extend(v for v in rows if v["initial"] != "different")
        if any(v["outcome"] == "match" for v in table):
            break
    put("counts", totals)
    put("references", sorted(table, key=lambda r: r["outcome"] == "match"))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard):
        audit()
