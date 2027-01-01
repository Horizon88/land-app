"""One dated public catalog check. No access to blocked assessors."""

from summit108 import *
from source102 import state, api
from datetime import datetime, timezone


def run():
    src = read("data/snowrecon_us_wy103/coverage.json")["sources"]
    url = "https://www.arcgis.com/sharing/rest/search"
    out = dict(date=str(date.today()), catalog=url, state=state, regions={})
    for c in ["Nevada", "Elko", "Nye", "Humboldt", "Lander", "Butte", "Lemhi"]:
        idaho = c in ("Butte", "Lemhi")
        region = "Idaho" if idaho else "Nevada"
        q = (
            (c + " County " if c != region else "")
            + region
            + ' AND (parcels OR cadastral) AND type:"Feature Service"'
        )
        row = out["regions"][c] = dict(
            query=q,
            status="no_open_parcel_geometry",
            scope="new coverage of residual gaps",
        )
        if idaho:
            row["state_count"] = api(
                state, where=f"County='{c}'", returnCountOnly="true"
            )["count"]
        response = get(url, q=q, num=100, f="json")
        items = []
        for v in response["results"]:
            if not re.search("parcel|cadastr", v["title"], re.I) or not v.get("extent"):
                continue
            (x, y), (r, t) = v["extent"]
            if r < -120.2 or x > -111 or t < 36 or y > 46:
                continue
            modified = str(
                datetime.fromtimestamp(v["modified"] / 1000, timezone.utc).date()
            )
            items.append(dict(item=v["id"], modified=modified))
            if modified >= "2026-12-29":
                print(c, v["id"], modified, flush=True)
        row.update(
            total=response["total"], inspected=len(response["results"]), items=items
        )
    out["existing"] = {k: v[0] for k, v in src.items() if k != "sma"}
    safe(out)
    write(D / "gaps.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
