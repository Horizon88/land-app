from aff81 import (
    county,
    identity,
    match,
    pair,
    web,
    CONFIRMED,
    retrieve,
    patch,
    us72,
    terms,
    normalize,
    csv,
    io,
)
from ring85 import *
from records import dd

edges.W = W


def allgeo():
    return {
        **inventory()[1],
        **{k: sh.from_wkb(h) for k, h in read(W / "extras").items()},
    }


def screen():
    geo = allgeo()
    groups = defaultdict(set)
    for key in geo:
        _, c, i = key.split("|")
        groups[c].add(i)
        if c == "Weber":
            for e in read(lots.stem("UT", key[3:]))["neighbours"]:
                if e["private"] and e["county"] == c and e["parcel"]:
                    groups[c].add(e["parcel"])
    control = "16-014-0002"
    ids = sorted(groups["Cache"] | {control})
    rows = county(
        where="tax_id IN ("
        + ",".join(map(repr, ids + [i.replace("-", "") for i in ids]))
        + ")",
        returnGeometry="false",
    )
    pairs = {
        "Cache": {
            i: identity(f["properties"])
            for i in ids
            for f in rows
            if f["properties"]["tax_id"].replace("-", "") == i.replace("-", "")
        }
    }
    with patch.object(web, "get", retrieve), ThreadPoolExecutor(4) as pool:
        checks = sorted(
            set.union(*pool.map(web.controls, web.TERMS))
            | CONFIRMED
            | {"230120138", "231530001"}
        )
        controls = dict(zip(checks, pool.map(pair, checks)))
        pairs["Weber"] = dict(
            zip(sorted(groups["Weber"]), pool.map(pair, sorted(groups["Weber"])))
        )
    confirmed = [controls[i] for i in CONFIRMED | {"230120138", "231530001"}] + [
        pairs["Cache"][control]
    ]
    assert all(all(p) for p in confirmed)
    names = us72.operating()
    exempt = list(
        csv.DictReader(
            io.StringIO(
                edges.get("https://www.irs.gov/pub/irs-soi/eo_ut.csv").content.decode(
                    "latin1"
                )
            )
        )
    )
    irs = [
        (normalize(v["NAME"]), " ".join(us72.postal(v) or ()), us72.category(v, names))
        for v in exempt
    ]
    out = {}
    for c, keys in groups.items():
        flags = {}
        try:
            q = retrieve(
                SOURCE.format(c + "_LIR") + "/query",
                where=ut.clause(sorted(keys)),
                outFields="PARCEL_ID,HOUSE_CNT,BLDG_SQFT,SUBDIV_NAME,TOTAL_MKT_VALUE",
                returnGeometry="false",
                f="json",
            ).json()
            for f in q["features"]:
                v = f["attributes"]
                plat = v["SUBDIV_NAME"] or ""
                flags[v["PARCEL_ID"]] = dict(
                    plat=bool(plat.strip()),
                    plat_signal=terms(plat)
                    or bool(
                        re.search(
                            "SKI CLUB|RESORT|PARK CITY|DEER VALLEY|BRIAN HEAD|SNOWBASIN|POWDER MOUNTAIN",
                            plat,
                            re.I,
                        )
                    ),
                    built=(
                        bool(v["HOUSE_CNT"] or v["BLDG_SQFT"])
                        if v["HOUSE_CNT"] != None or v["BLDG_SQFT"] != None
                        else None
                    ),
                    high=(
                        v["TOTAL_MKT_VALUE"] >= 1000000
                        if v["TOTAL_MKT_VALUE"] != None
                        else None
                    ),
                )
        except Exception as ex:
            print(c, status(ex))
        if c not in pairs and c in dd.SOURCES:
            try:
                with patch.object(
                    dd, "public", lambda url, **kw: retrieve(url, **kw).content
                ):
                    pairs[c] = {
                        i: (normalize(n), None)
                        for i, n in dd.identities(c, sorted(keys)).items()
                    }
            except Exception as ex:
                print(c, status(ex))
        for i in sorted(keys):
            p = pairs.get(c, {}).get(i, (None, None))
            co = match(p, confirmed)
            linked = any(co.values())
            out["UT|" + c + "|" + i] = dict(
                comparable=bool(all(p)),
                identity="checked" if p[0] else "ownership_unverified",
                same=sorted(
                    j
                    for j, b in pairs.get(c, {}).items()
                    if p[0] and p[0] == b[0] and j in keys
                ),
                confirmed=co,
                controls=match(p, list(controls.values())),
                signal=bool(p[0] and (terms(p[0]) or p[0] in names)),
                irs=sorted(
                    {
                        code
                        for n, a, code in irs
                        if (n and p[0] == n) or (a and p[1] == a)
                    }
                ),
                flags=flags.get(i),
                land=gate.EXCLUDED if linked else "unresolved",
            )
    write(W / "flags", dict(checks=out, references=len(controls), irs_rows=len(irs)))
    print(Counter(v["land"] for v in out.values()))


if __name__ == "__main__":
    screen()
