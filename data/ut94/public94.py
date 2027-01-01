"""Only nonpersonal improvement fields and availability outcomes leave memory."""

from aff81 import ut63
from live90 import *
import snowrecon_lot_flags as lf
from datetime import datetime, timezone
from urllib.parse import urlsplit

NAIP = "https://planetarycomputer.microsoft.com/api/stac/v1/search"


def get(url, **params):
    return edges.get(url, params=params).json()


def run():
    ids = ["16-012-0001", "16-012-0004"]
    countyrows = get(
        us72.COUNTY,
        where="tax_id IN ("
        + ",".join(map(repr, ids + [i.replace("-", "") for i in ids]))
        + ")",
        outFields="tax_id,building_market_value,building_sqr_feet,zone_primary",
        f="json",
        returnGeometry="false",
    )
    state = get(
        us72.LIR + "/query",
        where=ut63.clause(ids),
        outFields="PARCEL_ID,HOUSE_CNT,BLDG_SQFT,BUILT_YR",
        f="json",
        returnGeometry="false",
    )
    info = get(lf.MS, f="json")
    meta = get(
        "https://www.arcgis.com/sharing/rest/content/items/" + info["serviceItemId"],
        f="json",
    )
    print({k: meta.get(k) for k in ["title", "created", "modified", "snippet"]})
    out = {}
    for i, p in get_geo("Cache", ids).items():
        g = transform(project(32612, 4326), p)
        c = next(
            x["attributes"]
            for x in countyrows["features"]
            if x["attributes"]["tax_id"].replace("-", "") == i.replace("-", "")
        )
        a = next(
            x["attributes"]
            for x in state["features"]
            if x["attributes"]["PARCEL_ID"] == i
        )
        row = dict(
            county_value=c["building_market_value"],
            county_sqft=c["building_sqr_feet"],
            county_count=None,
            zone=c["zone_primary"],
            houses=a["HOUSE_CNT"],
            lir_sqft=a["BLDG_SQFT"],
            year=a["BUILT_YR"],
            ms_item=info["serviceItemId"],
            published=datetime.fromtimestamp(meta["created"] / 1000, timezone.utc)
            .date()
            .isoformat(),
        )
        try:
            with patch.object(lf, "get", get):
                row["ms_m2"] = lf.footprints(sh.geometry.mapping(g))
        except Exception as e:
            row["ms_error"] = status(e)
        try:
            d = get(
                NAIP, collections="naip", bbox=",".join(map(str, g.bounds)), limit=100
            )
            row["naip"] = max(
                x["properties"]["datetime"][:10]
                for x in d["features"]
                if sh.geometry.shape(x["geometry"]).intersects(g)
            )
        except Exception as e:
            row["naip_error"] = status(e)
        out[i] = row
    print(out, flush=True)
    safe(out)
    write(W / "building94", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
