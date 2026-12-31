from lidar import *
from collections import defaultdict
import snowrecon_ut63 as ut
import snowrecon_weber_screen as web
import snowrecon_handoff_dd as dd
import snowrecon_ut_verify as u
from unittest.mock import patch
import re


def ids():
    result = defaultdict(set)
    for i, k in targets():
        c, id0 = k.split("|")
        result[c].add(id0)
        for pid, private, g in read(W / f"{i}.ring"):
            if (
                private
                and pid
                and re.fullmatch("[a-zA-Z0-9./ -]+", pid)
                and any(x.isdigit() for x in pid)
            ):
                result[c].add(pid)
    return result


def retrieve(url, **params):
    try:
        return get(url, params=params)
    except requests.Timeout:
        return get(url, params=params)


def status(e):
    return (
        "HTTP " + str(e.response.status_code)
        if isinstance(e, requests.HTTPError)
        else type(e).__name__
    )


def props(c):
    url = SOURCE.format(c.replace(" ", "") + "_LIR")
    try:
        d = retrieve(url, f="json").json()
        print(
            c,
            [
                a["name"]
                for a in d.get("fields", [])
                if re.search(
                    "OWN|PARCEL_ID|SUBDIV|HOUSE_CNT|TOTAL_MKT|BLDG_SQFT|ZON", a["name"]
                )
            ],
            flush=True,
        )
    except Exception as e:
        print(c, status(e))


if __name__ == "__main__":
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(props, ids()))


def audit(refresh=None):
    from snowrecon_owner_blocks import normalize
    import snowrecon_ut_follow as follow

    with patch.object(web, "get", retrieve), patch.object(
        u, "get", retrieve
    ), patch.object(dd, "public", lambda url, **kw: retrieve(url, **kw).content):
        if refresh:
            # Only counties without comparable identity fields can refresh flags alone.
            old = read(W / "records")
            assert not set(refresh) & set(dd.SOURCES)
            irs = []
            refs = []
        else:
            irs = ut.entities()
            try:
                with ThreadPoolExecutor(4) as pool:
                    controls = sorted(set.union(*pool.map(web.controls, web.TERMS)))
                    refs = list(pool.map(web.identity, controls))
                    assert len(refs) >= 77 and all(all(v) for v in refs)
                ref_status = len(refs)
            except Exception as e:
                refs = []
                ref_status = status(e)
            print("control count or error", ref_status, flush=True)

        def check(item):
            c, keys = item
            keys = sorted(keys)
            fields = {k: {} for k in keys}
            sources = {}
            names = {}
            pairs = {}
            try:
                if c == "Weber":
                    pairs = {k: web.identity(k) for k in keys}
                    names = {k: a for k, (a, b) in pairs.items() if a}
                elif c in dd.SOURCES:
                    names = dd.identities(c, keys)
                sources["identity"] = "checked" if names else "ownership_unverified"
            except Exception as e:
                sources["identity"] = status(e)
            try:
                url = SOURCE.format(c.replace(" ", "") + "_LIR")
                rows = ut.attrs(
                    url,
                    [
                        "PARCEL_ID",
                        "SUBDIV_NAME",
                        "HOUSE_CNT",
                        "TOTAL_MKT_VALUE",
                        "BLDG_SQFT",
                    ],
                    ut.clause(keys),
                )
                for v in rows:
                    k = v["PARCEL_ID"]
                    plat = v["SUBDIV_NAME"] or ""
                    fields[k].update(
                        has_plat=bool(plat.strip()),
                        plat_match=any(
                            s.lower() in plat.lower()
                            for s in (
                                *web.TERMS,
                                "Park City",
                                "Deer Valley",
                                "Ski Resort",
                                "Ski Club",
                                "Snowbird",
                                "Solitude",
                                "Brighton",
                                "Sundance",
                                "Eagle Point",
                                "Brian Head",
                                "Beaver Mountain",
                                "Cherry Peak",
                                "Woodward",
                            )
                        ),
                        built=(
                            bool(v["HOUSE_CNT"] or v["BLDG_SQFT"])
                            if v["HOUSE_CNT"] != None or v["BLDG_SQFT"] != None
                            else None
                        ),
                        high_assessed=(
                            v["TOTAL_MKT_VALUE"] >= 1000000
                            if v["TOTAL_MKT_VALUE"] != None
                            else None
                        ),
                    )
                sources["subdivision"] = "checked"
            except Exception as e:
                sources["subdivision"] = status(e)
            blocks = u.blocks(keys, names)
            for k in keys:
                record = pairs.get(k, (normalize(names.get(k)), None))
                fields[k].update(
                    blocks[k],
                    control=ut.comparison(record, refs) if refs and record[0] else None,
                    irs=ut.comparison(record, irs) if record[0] else None,
                    tuple_available=bool(all(record)),
                )
            sources["zone"] = "unknown"
            for i, key in targets():
                co, pid = key.split("|")
                if co != c:
                    continue
                try:
                    if c in ut.ZONES:
                        p = candidates()[key]
                        field = "ZONE_CODE" if c == "Weber" else "Class"
                        d = retrieve(
                            ut.ZONES[c] + "/query",
                            f="json",
                            geometry=",".join(map(str, p.bounds)),
                            geometryType="esriGeometryEnvelope",
                            inSR=32612,
                            spatialRel="esriSpatialRelIntersects",
                            outFields=field,
                            returnGeometry="false",
                        ).json()
                        fields[pid]["zone_records"] = len(d["features"])
                        sources["zone"] = "checked"
                    elif c == "Wasatch":
                        retrieve(ut.SERVICES[0], f="json")
                except Exception as e:
                    sources["zone"] = status(e)
            print(c, len(names), sources, flush=True)
            return c, dict(sources=sources, lots=fields)

        if refresh:
            for c in refresh:
                old["counties"][c] = check((c, ids()[c]))[1]
            save(W / "records", old)
            return
        with ThreadPoolExecutor(4) as pool:
            out = dict(pool.map(check, ids().items()))
    save(W / "records", dict(irs_rows=len(irs), reference=ref_status, counties=out))
