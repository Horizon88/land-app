from lane124 import *
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import re

ag = "https://www.arcgis.com/sharing/rest/search"


def probe():
    for url in [old["source"], f.fl.sources("UT", "Iron")[0]]:
        d = requests.get(url, params=dict(f="json")).json()
        print(url, [x["name"] for x in d["fields"]], flush=True)
    for q in [
        '"Iron County" AND "Utah" AND parcel',
        '"Brian Head" AND (boundary OR master OR expansion)',
        '"Adams County" AND Idaho AND (plat OR zoning OR subdivision)',
        '"Payette" AND "ski" AND "permit"',
    ]:
        try:
            results = requests.get(ag, params=dict(q=q, num=80, f="json")).json()[
                "results"
            ]
            print(
                q,
                len(results),
                [x.get("url") for x in results if x["type"] == "Feature Service"][:10],
                flush=True,
            )
        except Exception as e:
            print(type(e).__name__)
    for url in [
        "https://www.brianheadtown.utah.gov/",
        "https://www.brianhead.com/",
        "https://www.co.adams.id.us/department/assessor/gis-maps",
        "https://www.co.adams.id.us/departments/planning-zoning",
    ]:
        try:
            soup = BeautifulSoup(requests.get(url).content, "html.parser")
            print(
                url,
                [
                    (a.get_text(strip=True)[:38], urljoin(url, a["href"]))
                    for a in soup.select("a[href]")
                    if re.search(
                        "plan|gis|map|plat|development|expan|subdivision|ordinance|zoning",
                        a.get_text() + " " + a["href"],
                        re.I,
                    )
                ][:18],
                flush=True,
            )
        except Exception as e:
            print(url, type(e).__name__)


if __name__ == "__main__":
    with live():
        probe()
