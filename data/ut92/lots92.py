"""Whole-lot sources. Retain every contact regardless of the result."""

from select92 import *
from compare import trees
from functools import lru_cache
import screen85, operating88
import compare
from records import ut


def stem(k):
    return lots.stem("UT", k[3:])


def geos():
    out = read(W / "anchors.gz")
    if (W / "extras").exists():
        out.update(read(W / "extras"))
    return {k: sh.from_wkb(h) for k, h in out.items()}


@lru_cache(None)
def local_layer(name):
    with patch.object(compare, "W", Path(".west/ut71")):
        table = trees(name)
    if name == "state":
        for agency in ["Private", "SITLA"]:
            table[agency] = sh.STRtree(sh.get_parts([g for _, g in features(agency)]))
    return table


def checks(geo):
    lots.WORK = edges.W = W
    areas()
    lots.ski()
    lots.fee("UT")
    for name in lots.SERVICES:
        local_layer(name)
    with patch.object(lots, "local_layer", local_layer), patch.object(
        lots, "budget", win.budget
    ), ThreadPoolExecutor(4) as pool:
        list(pool.map(lots.one, [(("UT", k[3:]), p) for k, p in geo.items()]))


def extension(geo):
    used = earlier()
    by = defaultdict(set)
    for k in geo:
        _, c, i = k.split("|")
        if c not in ("Cache", "Weber"):
            continue
        a = read(stem(k))
        by[c].add(i)
        by[c].update(
            e["parcel"]
            for e in a["neighbours"]
            if e["parcel"] and e["connected"] and e["private"] and e["county"] == c
        )
    extras = {}
    ledger = {}
    for c, ids in by.items():
        ids = sorted(ids)
        if c == "Cache":
            values = {}
            for j in range(0, len(ids), 50):
                groupids = ids[j : j + 50]
                rows = county(
                    where="tax_id IN ("
                    + ",".join(
                        map(repr, groupids + [i.replace("-", "") for i in groupids])
                    )
                    + ")",
                    returnGeometry="false",
                )
                values.update(
                    {
                        i: identity(f["properties"])[0]
                        for f in rows
                        for i in groupids
                        if f["properties"]["tax_id"].replace("-", "")
                        == i.replace("-", "")
                    }
                )
        else:

            def look(i):
                try:
                    return pair(i)[0]
                except Exception:
                    return None

            with patch.object(web, "get", retrieve), ThreadPoolExecutor(4) as pool:
                values = dict(zip(ids, pool.map(look, ids)))
        for key in geo:
            if key.split("|")[1] != c:
                continue
            i = key.split("|")[-1]
            for e in read(stem(key))["neighbours"]:
                j = e["parcel"]
                if (
                    j not in ids
                    or e["county"] != c
                    or not e["connected"]
                    or not e["private"]
                ):
                    continue
                k = "UT|" + c + "|" + j
                why = (
                    "ownership_unverified"
                    if not (values.get(i) and values.get(j))
                    else (
                        "different"
                        if values[i] != values[j]
                        else (
                            gate.EXCLUDED
                            if k in blocked or j in blocked
                            else "prior ledger" if k in used or cited(k) else "same"
                        )
                    )
                )
                ledger.setdefault(key, {})[k] = why
                if why == "same" and k not in geo:
                    extras[k] = None
    if extras:
        parts = defaultdict(list)
        for c in by:
            for i, g in features(c):
                k = "UT|" + c + "|" + i
                if k in extras:
                    parts[k].append(g)
        for k in list(extras):
            if k in parts:
                extras[k] = sh.union_all(parts[k])
            else:
                for row in ledger.values():
                    if k in row:
                        row[k] = "missing geometry"
                del extras[k]
        checks(extras)
    write(W / "extension", ledger)
    write(W / "extras", {k: g.wkb_hex for k, g in extras.items()})


def flags():
    screen85.W = W
    screen85.allgeo = geos
    with patch.object(
        dd,
        "SOURCES",
        {
            k: v
            for k, v in dd.SOURCES.items()
            if k not in ("Morgan", "Summit", "Davis", "Iron", "Grand")
        },
    ):
        screen85.screen()
    operating88.W = W
    with patch.object(operating88, "configure", lambda: None):
        operating88.operating()


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        geo = geos()
        checks(geo)
        if not (W / "extras").exists():
            extension(geo)
        flags()
