from lane121 import *
import requests, re


def discover():
    out = {}
    for c in counties:
        out[c] = []
        try:
            items = requests.get(
                "https://www.arcgis.com/sharing/rest/search",
                params=dict(
                    q=f'"{c}" AND (parcel OR parcels OR cadastral) AND type:"Feature Service"',
                    num=100,
                    f="json",
                ),
            ).json()["results"]
            for a in items:
                u = (a.get("url") or "").rstrip("/")
                if not u.startswith("https://") or "99lidPhWCzftIe9K" in u:
                    continue
                if not re.search("parcel|taxlot|cadastr", a["title"] + u, re.I):
                    continue
                if c.lower() not in (u + a["title"] + str(a.get("snippet"))).lower():
                    continue

                out[c].append(u)
        except Exception as e:
            print(c, type(e).__name__)
        m.save("catalog-alternate", {k: len(v) for k, v in out.items()})


if __name__ == "__main__":
    with meter.metered():
        discover()
