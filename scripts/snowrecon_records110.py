"""Public record discovery only. Never submit a request or persist a party."""

from snowrecon_report110 import (
    D,
    W,
    stage,
    base,
    save,
    read,
    prior,
    US,
    c,
    query,
    sh,
    transform,
    f,
    r,
)
from concurrent.futures import ThreadPoolExecutor
import sys, json, re
from bs4 import BeautifulSoup
from urllib.parse import urljoin


def catalogs():
    folder = stage("catalogs")

    def search(term):
        data = base.meter.fetch(
            "GIS catalogue",
            "https://www.arcgis.com/sharing/rest/search",
            dict(f="json", q=term, num=100),
        )
        if data:
            rows = [
                (v["title"], v.get("url"))
                for v in json.loads(data)["results"]
                if v.get("url")
            ]
            print(term, rows[:8], flush=True)

    with ThreadPoolExecutor(3) as pool:
        list(
            pool.map(
                search,
                [
                    '"road easements" AND (forest OR USFS)',
                    '"MDT" AND "jurisdiction" AND Montana',
                    '"Gallatin County" AND (petitions OR roads)',
                    "owner:USFSEnterprise AND (easements OR MVUM)",
                    'Montana AND "Road Log"',
                ],
            )
        )


def pages(archive=False):
    stage("archive" if archive else "pages")

    def page(item):
        label, url = item
        data = base.meter.fetch(label, url, limit=5 * 2**20)
        if data:
            soup = BeautifulSoup(data, "html.parser")
            links = [
                urljoin(url, t["href"])
                for t in soup.select("a[href]")
                if re.search(
                    "petition|road|minute|commission|agenda|plat|right.of.way",
                    t.get_text() + " " + t["href"],
                    re.I,
                )
            ]
            print(label, links[:25], flush=True)
        return label, dict(url=url, loaded=bool(data))

    urls = {
        "County": "https://www.gallatinmt.gov/",
        "Road inventory": "https://www.gallatinmt.gov/road-bridge-department",
        "Commission": "https://www.gallatinmt.gov/commission",
        "Archive": "https://gallatincomt.portal.civicclerk.com/",
        "County GIS": "https://gis.gallatin.mt.gov/",
        "USFS Custer Gallatin": "https://www.fs.usda.gov/r01/custergallatin/maps-guides",
        "GLO": "https://glorecords.blm.gov/",
        "USFS exchanges": "https://www.fs.usda.gov/sopa/forest-level.php?110111",
    }
    if archive:
        urls = {
            "County": "https://gallatinmt.gov/",
            "Commission minutes": "https://gallatinmt.gov/commission/pages/agendas-minutes",
            "Road petitions": "https://gallatinmt.gov/road-bridge-department/pages/road-petitions",
            "County records": "https://gallatincomt.portal.civicclerk.com/event",
            "Commission archive": "https://gallatin.granicus.com/ViewPublisher.php?view_id=1",
            "Easement scope": read(D / "grants.json")["USFS polygons"]["url"][:-2]
            + "?f=json",
        }
    with ThreadPoolExecutor(4) as pool:
        save(
            D / ("archive.json" if archive else "pages.json"),
            dict(pool.map(page, urls.items())),
        )


def archive():
    pages(True)


def static():
    folder = stage("static")
    url = read(US / "site93/static.json")["url"]
    data = base.meter.fetch("USFS static MVUM", url, limit=512 * 2**20)
    if data and data.startswith(b"PK"):
        (folder / "mvum.zip").write_bytes(data)
    save(
        D / "static.json",
        dict(url=url, bytes=len(data or b""), zip=(folder / "mvum.zip").exists()),
    )


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
