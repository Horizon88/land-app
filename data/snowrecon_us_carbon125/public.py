from pages import *

permit = "https://services7.arcgis.com/F4iYwOOvXLYhkPXF/arcgis/rest/services/Ski_Area_Special_Use_Permit_Boundary/FeatureServer/1"


def overlays():
    a = t.shapes()["A"]
    bounds = sh.union_all(list(t.shapes().values())).bounds
    for k, url in [
        ("permit", permit),
        ("nced", sources["nced"]),
        ("wy0", sources["wy0"] + "/0"),
        ("wy2", sources["wy2"] + "/0"),
    ]:
        try:
            meta = api(url, dict(f="json"))
            names = [f["name"] for f in meta["fields"]]
            print(k, names, flush=True)
            if k == "permit":
                rows = t.query(url, names[0], a.buffer(2).bounds)
                save(
                    D / "permits.json",
                    dict(
                        url=url,
                        features=len(rows),
                        distances_m={
                            key: sorted(
                                projected(g).distance(projected(h)) for r, h in rows
                            )
                            for key, g in t.shapes().items()
                        },
                    ),
                )
            else:
                fields = [
                    s
                    for s in names
                    if re.search(
                        "acre|year|pub_acc|pubacc|duration|purpose|eholdtype|desig|fee_esmnt",
                        s,
                        re.I,
                    )
                ]
                rows = t.query(url, ",".join(fields), bounds)
                save(
                    D / (k + ".json"),
                    [
                        dict(
                            attributes=r,
                            area_acres_5070=projected(g).area / 4046.8564224,
                        )
                        for r, g in rows
                        if a.intersects(g)
                    ],
                )
        except Exception as e:
            print(k, type(e).__name__)


if __name__ == "__main__":
    overlays()
    check(
        {
            "county home": "https://www.carbonwy.com/",
            "county index": "https://www.carbonwy.com/sitemap.aspx",
            "WY surface": "https://lands.wyo.gov/trust-land-management/surface-leasing/easements",
            "BLM": "https://www.blm.gov/programs/lands-and-realty/land-tenure/land-exchanges",
            "road": "https://www.dot.state.wy.us/home/news_info/road--travel-information.html",
            "listing5": "https://www.landsearch.com/properties/carbon-county-wy",
            "listing6": "https://www.landandfarm.com/search/wyoming/carbon-county-land-for-sale/",
        }
    )
