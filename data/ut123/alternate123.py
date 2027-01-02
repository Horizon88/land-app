from lane123 import *
import re

if __name__ == "__main__":
    with live():
        for c in counties:
            data = requests.get(
                "https://www.arcgis.com/sharing/rest/search",
                params=dict(
                    q=f'"{c} County" AND (parcel OR parcels OR cadastral) AND type:"Feature Service"',
                    num=100,
                    f="json",
                ),
            ).json()
            for v in data["results"]:
                if "extent" not in v or not v["extent"]:
                    continue
                (x, y), (r, t) = v["extent"]
                if f.transform(f.grid.inv, f.grid.counties()[c]).intersects(
                    f.sh.box(x, y, r, t)
                ) and re.search("parcel|cadastr", v["title"], re.I):
                    print(c, v.get("url"), flush=True)
