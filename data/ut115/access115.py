from check115 import *
import access111
from maps112 import WEB


def chain():
    key, base = next(iter(read("data/ut114/230070012-stops.json").items()))
    target = identify("Weber", pair[0], None)
    assert target and all(target)

    def lookup(c, i):
        if i in pair:
            return target
        if i == "230070009":
            return ("", "")
        return identify(c, i, None) or ("", "")

    with patch.object(access111, "targets", lambda _: target), patch.object(
        access111, "identity", lookup
    ), patch.object(
        access111, "read", lambda path: {key: dict(supported=base["inside"])}
    ):
        save("chain", access111.walk(key))
    import affiliation72

    save(
        "terms",
        dict(
            parent_or_development_term=affiliation72.terms(target[0]),
            mail_term=affiliation72.terms(target[1]),
        ),
    )
    u = fl.sources("UT", "Weber")[0].removesuffix("/query")
    rows = query(
        u,
        "PARCEL_ID,PROP_CLASS,BLDG_SQFT,BUILT_YR,HOUSE_CNT,TOTAL_MKT_VALUE,PARCEL_ACRES",
        s.ut63.clause(ids),
    )
    out = {}
    for f in rows:
        v = f["attributes"]
        flag = fl.valuation(v["TOTAL_MKT_VALUE"], v["PARCEL_ACRES"], None)
        out.setdefault(v["PARCEL_ID"], []).append(
            dict(
                assessment=v["PROP_CLASS"],
                built=bool(v["BLDG_SQFT"] or v["HOUSE_CNT"] or v["BUILT_YR"]),
                high=flag["high_assessed_value"],
            )
        )
    save("classes", out)
    catalog = {}
    for service in ["", "planning_layers/MapServer", "transportation/MapServer"]:
        try:
            r = fetch(WEB + service, params=dict(f="json")).json()
            catalog[service] = [
                a["name"]
                for a in r.get("services", []) + r.get("layers", [])
                if re.search(
                    "winter|snow|plow|road|easement|resort|ski|transport",
                    a["name"],
                    re.I,
                )
            ]
        except Exception as e:
            catalog[service] = error(e)
    save("county", catalog)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        chain()
