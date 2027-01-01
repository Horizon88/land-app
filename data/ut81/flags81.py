from geometry81 import *
from records import status
from urllib.parse import urlsplit


def get(url, **kw):
    return retrieve(url, **kw).json()


def flags():
    keys = cache_ids()
    q = get(
        us72.COUNTY,
        where="tax_id IN ("
        + ",".join(map(repr, keys + [i.replace("-", "") for i in keys]))
        + ")",
        outFields="tax_id,zone_primary,building_sqr_feet,building_market_value,conservation_easement_entry",
        returnGeometry="false",
        f="json",
    )
    county = {
        v["attributes"]["tax_id"].replace("-", ""): v["attributes"]
        for v in q["features"]
    }
    lir = get(
        us72.LIR + "/query",
        where=ut63.clause(keys),
        outFields="PARCEL_ID,PROP_CLASS,HOUSE_CNT,BLDG_SQFT,SUBDIV_NAME,TOTAL_MKT_VALUE,LAND_MKT_VALUE,PARCEL_ACRES",
        returnGeometry="false",
        f="json",
    )
    state = {v["attributes"]["PARCEL_ID"]: v["attributes"] for v in lir["features"]}
    assert set(keys) == set(state)
    g = {
        i: transform(project(32612, 4326), sh.from_wkb(h))
        for i, h in read(W / "Cache.geo").items()
    }
    polys = get(
        us72.SUB + "/query",
        where="1=1",
        inSR=4326,
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, sh.total_bounds(list(g.values())))),
        outFields="objectid",
        outSR=4326,
        f="geojson",
    )
    assert not polys.get("exceededTransferLimit")
    polys = [sh.make_valid(sh.geometry.shape(v["geometry"])) for v in polys["features"]]
    baseline = read(ut63.lf.OUT / "lots.json")
    cohorts = {
        r["land_use"]: r["median_per_ha"]
        for k, r in baseline["lots"].items()
        if k.startswith("17-")
    }
    out = {}
    for i in keys:
        v = state[i]
        a = county[i.replace("-", "")]
        b = bool(a["building_market_value"] or a["building_sqr_feet"])
        h = bool(v["HOUSE_CNT"] or v["BLDG_SQFT"])
        label = v["PROP_CLASS"]
        if label not in cohorts:
            print("cohort needed", label, flush=True)
            with patch.object(ut63.lf, "get", get):
                cohorts[label] = ut63.lf.cohort("UT", "Cache", label, None)[
                    "median_per_ha"
                ]
        val = ut63.lf.valuation(
            v["TOTAL_MKT_VALUE"],
            v["PARCEL_ACRES"],
            cohorts[label],
            v["TOTAL_MKT_VALUE"] - v["LAND_MKT_VALUE"],
        )
        out[i] = dict(
            zone=a["zone_primary"],
            subdivision=sum(p.intersection(g[i]).area > 0 for p in polys),
            plat=bool(v["SUBDIV_NAME"]),
            entry=bool(a["conservation_easement_entry"]),
            county_built=b,
            state_built=h,
            building="conflicting" if b != h else "built" if b else "no indicator",
            ratio=val["ratio"],
            high=val["high_assessed_value"],
            triggers=val["triggers"],
        )
    print(out[ROOT])
    save("flags", out)


def probes():
    if (D / "probes.json").exists():
        return
    result = {}
    for url in [
        "https://businessregistration.utah.gov/",
        "https://www.cachecounty.gov/recorder/",
        ut63.lf.GATES,
    ]:
        try:
            a = edges.get(url)
            result[url] = dict(
                http=a.status_code,
                login=bool(re.search("sign in|log in|captcha", a.text, re.I)),
            )
        except Exception as e:
            result[url] = status(e)
    save("probes", result)


if __name__ == "__main__":
    probes()
    flags()
