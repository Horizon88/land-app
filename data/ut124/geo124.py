from sources124 import *
from pyproj import Transformer

sh = f.sh


def project(zone):
    return Transformer.from_crs(4326, zone, always_xy=True).transform


def iron_geos():
    return {i: sh.geometry.shape(x["geometry"]) for i, x in m.load("lots").items()}


def query(url, **params):
    a = get(url + "/query", **params)
    assert not a.get("exceededTransferLimit")
    return a["features"]


def adams():
    a = query(
        ad.ADAMS,
        where="PARCEL_ID IN (" + ",".join(map(repr, ad.TRIPLE.split("+"))) + ")",
        outFields=ad.FIELDS,
        outSR=4326,
        returnGeometry="true",
    )
    assert len(a) == 3
    rows = {}
    for v in a:
        p = v["attributes"]
        rows[p["PARCEL_ID"]] = dict(
            geometry=sh.geometry.mapping(f.s.geometry(v["geometry"])),
            plat=bool(ad.norm(p["SubDivName"]) or ad.norm(p["SubNameLab"])),
            built=float(p["PM_IMP_VAL"]) > 0 if p["PM_IMP_VAL"] else None,
        )
    refs = [ad.record(x["attributes"]) for x in a]
    m.save(
        "adams",
        dict(
            source=ad.ADAMS,
            lots=rows,
            complete=all(all(t) for t in refs),
            same_tuple=all(all(t) for t in refs) and len(set(refs)) == 1,
        ),
    )


def layouts():
    g = iron_geos()
    a = m.load("adams")["lots"]
    for k in iron["layouts"]:
        yield k, 32612, sh.union_all([g[i] for i in k.split("+")])
    for k in [ad.PAIR, ad.TRIPLE]:
        yield k, 32611, f.transform(
            project(32611),
            sh.union_all([sh.geometry.shape(a[i]["geometry"]) for i in k.split("+")]),
        )


def scan():
    for name in [
        "Parcels_Public",
        "Parcels",
        "TaxParcels_ZoningSearch",
        "Iron_Parcels_2023_VIEW",
        "Subdivisions_Public",
    ]:
        try:
            url = ic + name + "/FeatureServer"
            a = get(url)
            for r in a["layers"][:1]:
                b = get(url + "/" + str(r["id"]))
                print(name, r["id"], [x["name"] for x in b["fields"]][:70], flush=True)
        except Exception as e:
            print(name, type(e).__name__, flush=True)


if __name__ == "__main__":
    with live():
        adams()
        scan()
