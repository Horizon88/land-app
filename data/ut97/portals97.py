from sources97 import *
from bs4 import BeautifulSoup
from urllib.parse import urljoin

pages = [
    "https://www.landercountynv.org/",
    "https://www.nyecountynv.gov/",
    "https://www.humboldtcountynv.gov/",
    "https://www.elkocountynv.net/",
    "https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers?f=json",
    "https://gis.nyecountynv.gov/arcgis/rest/services?f=json",
    "https://gis.elkocountynv.net/arcgis/rest/services?f=json",
    "https://data.fs.usda.gov/geodata/edw/edw_resources/shp/S_USA.MVUMRoad.zip",
]


def checkpage(u):
    try:
        r = edges.get(
            u, **({"headers": {"Range": "bytes=0-1023"}} if u.endswith(".zip") else {})
        )
        if "f=json" in u:
            v = r.json()
            print(
                u,
                [
                    x["name"]
                    for x in v.get("services", [])
                    if "parcel" in x["name"].lower()
                ],
                v.get("folders", [])[:7],
                flush=True,
            )
        elif not u.endswith(".zip"):
            print(
                u,
                sorted(
                    {
                        urljoin(u, x.get("href"))
                        for x in BeautifulSoup(r.content, "html.parser").select(
                            "a[href]"
                        )
                        if re.search("gis|parcel|assessor", x["href"], re.I)
                    }
                )[:7],
                flush=True,
            )
        return r.status_code
    except Exception as e:
        return status(e)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        4
    ) as pool:
        write(W / "portals", dict(zip(pages, pool.map(checkpage, pages))))
