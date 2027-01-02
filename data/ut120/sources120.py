"""Discover public county service endpoints without requesting owner records."""

from run120 import requests, m, metered
from urllib.parse import urlsplit
import re


def inspect():
    inventory = {}
    for c in ["Duchesne", "Daggett", "Uintah"]:
        rows = []
        try:
            data = requests.get(
                "https://www.arcgis.com/sharing/rest/search",
                params=dict(
                    q=f'"{c}" AND (parcel OR parcels OR cadastral) AND type:"Feature Service"',
                    num=100,
                    f="json",
                ),
            ).json()
            for a in data["results"]:
                u = a.get("url") or ""
                if (
                    not u.startswith("https://")
                    or "99lidPhWCzftIe9K" in u
                    or not re.search("parcel|cadastr", a["title"], re.I)
                ):
                    continue
                if (
                    c.lower()
                    not in (u + a["title"] + a.get("snippet", "").__str__()).lower()
                ):
                    continue
                print(
                    c, urlsplit(u).hostname, u.split("/services/")[-1][:78], flush=True
                )
                rows.append(urlsplit(u).hostname)
            inventory[c] = dict(matches=len(rows), hosts=sorted(set(rows)))
        except Exception as e:
            inventory[c] = dict(error=type(e).__name__)
        m.save("sources", inventory)


if __name__ == "__main__":
    with metered():
        inspect()
