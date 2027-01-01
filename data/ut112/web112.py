"""Public planning and operating evidence. No response bodies leave memory."""

from source111 import *
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import subprocess

D = Path("data/ut112")
ROOT = "https://gis.cachecounty.gov/arcgis/rest/services/"
WEB = "https://maps.webercountyutah.gov/arcgis/rest/services/"
AG = "https://www.arcgis.com/sharing/rest/search"


def fetch(url, **kw):
    for j in range(2):
        try:
            return edges.get(url, allow_redirects=False, **kw)
        except Exception as e:
            if error(e) != "504" or j:
                raise


def probe(job):
    u, kind = job
    try:
        if kind == "ag":
            q = fetch(AG, params=dict(q=u, num=60, f="json")).json()
            print(
                u,
                q["total"],
                [
                    (v["title"], v.get("url"))
                    for v in q["results"]
                    if re.search(
                        "permit|ski area|powder mountain|snowbasin|master development|ski resort",
                        v["title"],
                        re.I,
                    )
                ][:9],
                flush=True,
            )
        elif kind == "gis":
            q = fetch(u, params=dict(f="json")).json()
            print(
                u,
                q.get("folders"),
                [
                    v["name"]
                    for v in q.get("services", [])
                    if re.search(
                        "ski|snow|zone|zoning|plan|easement|recreat|plat|development|landuse",
                        v["name"],
                        re.I,
                    )
                ],
                flush=True,
            )
        else:
            r = fetch(u)
            p = BeautifulSoup(r.content, "html.parser")
            print(
                u,
                r.status_code,
                r.headers.get("Location", ""),
                [
                    urljoin(u, v["href"])
                    for v in p.select("a[href]")
                    if re.search(
                        "powder mountain|snowbasin|recreation zone|master development|planned development|ordinance|zone map|zoning|approved plat|permit boundary",
                        v.get_text(" ", strip=True),
                        re.I,
                    )
                ][:12],
                flush=True,
            )
    except Exception as e:
        print(u, error(e), flush=True)


if __name__ == "__main__":
    jobs = (
        [(u, "gis") for u in [ROOT, WEB, WEB + "gis"]]
        + [
            (u, "ag")
            for u in [
                '"ski area" AND "permit" AND type:"Feature Service"',
                '"ski" AND "special use permit"',
                '"Powder Mountain" AND Utah',
                '"Snowbasin" AND Utah',
                '"USFS" AND title:"special uses"',
            ]
        ]
        + [
            (u, "page")
            for u in [
                "https://www.cachecounty.gov/devservices/",
                "https://www.cachecounty.gov/planning/",
                "https://www.webercountyutah.gov/Planning/",
                "https://www.webercountyutah.gov/Planning/ogden_valley.php",
                "https://www.fs.usda.gov/r04/uinta-wasatch-cache/projects",
                "https://www.utah.gov/pmn/",
            ]
        ]
    )
    with patch.object(edges.requests, "request", guard102), ThreadPoolExecutor(
        4
    ) as pool:
        list(pool.map(probe, jobs))
