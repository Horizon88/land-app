"""Look for public assessor layers exposed by the two county GIS directories."""

from lane123 import *
import re
from urllib.parse import urljoin, urlsplit
from bs4 import BeautifulSoup

if __name__ == "__main__":
    with live():
        for c, u in [
            ("Grand", "https://www.grandcountyutah.net"),
            ("San Juan", "https://sanjuancountyut.gov"),
        ]:
            try:

                def links(page):
                    r = requests.get(page)
                    return [
                        urljoin(page, a["href"])
                        for a in BeautifulSoup(r.content, "html.parser").select(
                            "a[href]"
                        )
                        if re.search(
                            "GIS|mapping|parcel|assessor|property search|interactive map|arcgis",
                            a.get_text() + " " + a["href"],
                            re.I,
                        )
                    ]

                items = sorted(set(links(u)))
                print(c, items[:9], flush=True)
                for page in [
                    p
                    for p in items
                    if p.startswith(u) and re.search("GIS|assessor", p, re.I)
                ][:2]:
                    print(c, sorted(set(links(page)) - set(items))[:12], flush=True)
            except Exception as e:
                print(c, type(e).__name__)
