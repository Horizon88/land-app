from collect import *
from urllib.parse import urljoin
import re
from bs4 import BeautifulSoup

pages = {
    "county": "https://www.carbonwy.com/SiteMap",
    "county2": "https://www.carboncountywy.gov/SiteMap",
    "sos": "https://wyobiz.wyo.gov/Business/FilingSearch.aspx",
    "glo": "https://glorecords.blm.gov/PatentSearch/Default.aspx",
    "mlrs": "https://mlrs.blm.gov/",
    "exchange": "https://www.fs.usda.gov/r02/mbrtb/projects",
    "state": "https://lands.wyo.gov/resources/maps-records",
    "holder projects": "https://www.nature.org/en-us/about-us/where-we-work/united-states/wyoming/",
    "protected properties": "https://www.nature.org/en-us/get-involved/how-to-help/places-we-protect/",
    "winter": "https://www.wyoroad.info/highway/conditions/Dist1.html",
    "maintenance": "https://www.dot.state.wy.us/home/engineering_technical_programs/maintenance.html",
    "MVUM": "https://www.fs.usda.gov/r02/mbrtb/maps-guides",
    "OSV": "https://www.fs.usda.gov/r02/mbrtb/recreation/winter-sports",
    "avalanche": "https://api.avalanche.org/v2/public/products/map-layer",
    "forecast": "https://avalanche.org/",
    "listing1": "https://www.landwatch.com/wyoming-land-for-sale/carbon-county",
    "listing2": "https://www.land.com/Carbon-County-WY/all-land/",
    "listing3": "https://www.realtor.com/realestateandhomes-search/Carbon-County_WY/type-land",
    "listing4": "https://www.zillow.com/carbon-county-wy/land/",
}


def check(pages):
    out = D / "pages.json"
    result = read(out) if out.exists() else {}
    for k, url in pages.items():
        if k in result:
            continue
        if k == "sos" and any(e["tag"] == k for e in events):
            result[k] = dict(url=url, status=503)
            continue
        row = dict(url=url)
        try:
            r = get(url, tag=k, retry=k == "MVUM")
            if k == "avalanche":
                area = sh.union_all(list(t.shapes().values()))
                row["zones"] = sum(
                    sh.geometry.shape(f["geometry"]).intersects(area)
                    for f in r.json()["features"]
                    if f["geometry"]
                )
            elif "pdf" in r.headers.get("Content-Type", ""):
                import subprocess

                s = subprocess.run(
                    ["pdftotext", "-", "-"],
                    input=r.content,
                    stdout=subprocess.PIPE,
                    check=True,
                ).stdout.decode()
                row["pages"] = s.count("\f")
                row["terms"] = {
                    w: s.lower().count(w)
                    for w in [
                        "pass creek",
                        "elk mountain",
                        "conservation easement",
                        "snow removal",
                        "winter maintenance",
                        "ski resort",
                    ]
                }
            else:
                soup = BeautifulSoup(r.content, "html.parser")
                s = soup.get_text(" ", strip=True)
                row["visible_chars"] = len(s)
                row["identifier_hits"] = [s.count(i) for i in t.LOTS]
                row["terms"] = {
                    w: s.lower().count(w)
                    for w in [
                        "pass creek",
                        "elk mountain",
                        "conservation easement",
                        "snow removal",
                        "winter maintenance",
                        "ski resort",
                        "land exchange",
                        "sierra madre",
                        "snowy range",
                    ]
                }
                if k not in ["listing1", "listing2", "listing3", "listing4"]:
                    print(
                        k,
                        [
                            (a.get_text(strip=True)[:45], urljoin(url, a["href"]))
                            for a in soup.select("a[href]")
                            if re.search(
                                "zoning|subdivision|plann|bridge|snow removal|plow|easement|elk mountain|motor vehicle|over.snow|winter map|road map|pass creek|land exchange",
                                a.get_text(),
                                re.I,
                            )
                        ][:15],
                        flush=True,
                    )
        except Exception as e:
            row["error"] = type(e).__name__
        row["status"] = events[-1]["status"]
        print(k, row["status"], row.get("visible_chars"), row.get("zones"), flush=True)
        result[k] = row
        save(out, result)


if __name__ == "__main__":
    check(pages)
