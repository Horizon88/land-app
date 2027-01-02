from lane124 import *
from probe124 import BeautifulSoup, urljoin, re
import snowrecon_rank61 as ad

town = "https://www.brianheadtown.utah.gov/"
county = "https://www.co.adams.id.us/"
permit = "https://services7.arcgis.com/F4iYwOOvXLYhkPXF/arcgis/rest/services/Ski_Area_Special_Use_Permit_Boundary/FeatureServer/1"
alt = "https://services1.arcgis.com/QsZ6YNp8DCrBlhlg/arcgis/rest/services/"
ic = "https://services.arcgis.com/xGNWaeXY0POVazgT/arcgis/rest/services/"


def get(u, **kw):
    return requests.get(u, params=dict(f="json", **kw)).json()


def run():
    for url in [
        alt + "Parcels_Iron_County/FeatureServer",
        ic + "Subdivisions_Public/FeatureServer",
        ic[:-1],
        alt + "Brian_Head/FeatureServer",
        permit,
        "https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_SpecialUses_01/MapServer",
    ]:
        try:
            a = get(url)
            print(
                url,
                [(r["id"], r["name"]) for r in a.get("layers", [])][:12],
                [
                    x["name"]
                    for x in a.get("services", [])
                    if "parcel" in x["name"].lower()
                ],
                a.get("name"),
                flush=True,
            )
            if "Parcels_Iron" in url:
                print(
                    [
                        r["name"]
                        for r in get(url + "/" + str(a["layers"][0]["id"]))["fields"]
                    ],
                    flush=True,
                )
        except Exception as e:
            print(url, type(e).__name__, flush=True)
    for url in [
        town + "maps",
        town + "brian-head-strategic-plan",
        town + "building-and-development-in-brian-head",
        county + "departments/planning-zoning",
        county + "department/assessor/gis-maps",
        "https://www.brianhead.com/trail-map/",
    ]:
        try:
            soup = BeautifulSoup(requests.get(url).content, "html.parser")
            print(
                url,
                [
                    (a.get_text(strip=True)[:38], urljoin(url, a["href"]))
                    for a in soup.select("a[href]")
                    if re.search(
                        "pdf|plat|pud|master|expan|subdivision|arcgis|general plan|comprehensive",
                        a.get_text() + " " + a["href"],
                        re.I,
                    )
                ][:15],
                flush=True,
            )
        except Exception as e:
            print(url, type(e).__name__)


if __name__ == "__main__":
    with live():
        run()
