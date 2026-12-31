from follow import *
from grid import load
import re


def check():
    sites = read(Path("data/ut72/contacts.json"))["Davis"]
    root = ["040570001", "040580022"]
    rows = {}
    urls = [
        SOURCE.format("Davis"),
        SOURCE.format("Davis_LIR"),
        "https://services1.arcgis.com/2exN3kG1f2h7coIQ/arcgis/rest/services/Davis_County_Parcels/FeatureServer/0",
        "https://webportal.daviscountyutah.gov/App/PropertySearch/",
    ]

    def inspect(url):
        try:
            resp = edges.get(url, params=dict(f="json"))
            if "webportal" in url:
                return (
                    "interactive challenge"
                    if re.search("captcha|challenge|turnstile", resp.text, re.I)
                    else "interactive form"
                )
            d = resp.json()
            if "error" in d:
                return "service error " + str(d["error"]["code"])
            return [
                v["name"]
                for v in d["fields"]
                if re.search("owner|own|parcel|mail|name", v["name"], re.I)
            ]
        except Exception as e:
            return status(e)

    with ThreadPoolExecutor(4) as pool:
        rows["sources"] = dict(zip(urls, pool.map(inspect, urls)))
    portal = urls[-1] + "api/parcel/"
    try:
        edges.get(portal + root[0])
        raise RuntimeError(
            "Public response changed. Recheck identity in memory before publishing."
        )
    except edges.requests.RequestException as e:
        rows["sources"][portal] = status(e)
    try:
        with patch.object(ut.u, "get", edges.get):
            rows["irs_count"] = len(ut.entities())
    except Exception as e:
        rows["irs_error"] = status(e)
    tree = sh.STRtree([sh.from_wkb(x) for x in load(grid.W / "ski.gz")])
    p = sh.union_all([shape(load(grid.W / "blocks.gz")["Davis|" + i]) for i in root])
    q = edges.query(
        "Davis",
        where="1=1",
        geometry=",".join(map(str, p.buffer(20).bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=32612,
        outSR=32612,
        spatialRel="esriSpatialRelIntersects",
        outFields="PARCEL_ID,OWN_TYPE",
        returnGeometry="true",
        geometryPrecision=4,
    )
    from snowrecon_ak_matsu_land import geometry

    lots = {}
    for f in q["features"]:
        if not f.get("geometry"):
            continue
        k = f["attributes"]["PARCEL_ID"]
        g = sh.make_valid(geometry(f["geometry"]))
        if p.distance(g) <= 5:
            lots[k] = dict(
                ski_gap_m=g.distance(tree.geometries[tree.nearest(g)]),
                private=f["attributes"]["OWN_TYPE"] == "Private",
            )
    assert set(lots) == set(root + [v["parcel"] for v in sites])
    rows.update(
        lots=lots,
        identity="ownership_unverified",
        reference="unavailable without cadastral tuple",
        rule10="unresolved",
    )
    save(D / "davis.json", rows)


if __name__ == "__main__":
    check()
