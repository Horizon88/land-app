from identity124 import *


def run():
    for name, col, cols in [
        ("Parcels_Public", "SERIAL", fields),
        ("Parcels", "SERIAL", fields),
        (
            "TaxParcels_ZoningSearch",
            "Parcel",
            "Parcel,Name_1,Mailing_Address,PO,City,State,Zip,Year",
        ),
    ]:
        try:
            fs = query(
                ic + name + "/FeatureServer/0",
                where=col + " IN (" + ",".join(map(repr, ids)) + ")",
                outFields=cols,
                returnGeometry="false",
            )
            print(
                name,
                len(fs),
                [
                    (k, sum(bool(ad.norm(x["attributes"][k])) for x in fs))
                    for k in cols.split(",")
                ],
            )
            if fs:
                zs = [str(x["attributes"][cols.split(",")[-2]]) for x in fs]
                print("zip formats", set(re.sub("[A-Za-z0-9]", "x", z) for z in zs))
                print(
                    "entity groups",
                    len({ad.norm(x["attributes"][cols.split(",")[1]]) for x in fs}),
                )
        except Exception as e:
            print(type(e).__name__)
    for page in [
        "maps/",
        "brian-head-strategic-plan/",
        "building-and-development-in-brian-head/",
    ]:
        try:
            soup = BeautifulSoup(requests.get(town + page).content, "html.parser")
            print(
                page,
                [
                    (a.get_text(strip=True)[:45], urljoin(town, a["href"]))
                    for a in soup.select("a[href]")
                    if re.search(
                        "pdf|master|general plan|zoning map|annex",
                        a.get_text() + " " + a["href"],
                        re.I,
                    )
                ][:12],
            )
        except Exception as e:
            print(type(e).__name__)


if __name__ == "__main__":
    with live():
        run()
