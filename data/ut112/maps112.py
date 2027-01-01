from web112 import *
from summit108 import maps
import sys

SKI = "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/SkiAreaBoundaries/FeatureServer/0"
DA = WEB + "planning_layers/MapServer/20"


def geos(key):
    c, ids = key.split("|")[1:]
    return s.get_geo(c, ids.split("+"))


def distance(g, h):
    return dict(
        distance_m=g.distance(h),
        overlap_m2=g.intersection(h).area,
        intersects=g.intersects(h),
    )


def shapes(url, p, cols="*", where="1=1"):
    q = fetch(
        url + "/query",
        params=dict(
            where=where,
            outFields=cols,
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, p.bounds)),
            inSR=32612,
            outSR=32612,
            f="json",
            returnGeometry="true",
        ),
    ).json()
    if q.get("error") or q.get("exceededTransferLimit"):
        raise ValueError("no coverage")
    out = []
    for f in q["features"]:
        g = f.get("geometry")
        if not g:
            continue
        if "rings" in g:
            v = s.geometry(g)
        elif "paths" in g:
            v = sh.MultiLineString(g["paths"])
        elif "x" in g:
            v = sh.Point(g["x"], g["y"])
        else:
            raise ValueError("shape")
        out.append((f["attributes"], sh.make_valid(sh.force_2d(v))))
    return out


def surveys(key):
    lots = geos(key)
    p = sh.union_all(list(lots.values()))
    out = dict(operating=maps(lots), layers={})
    jobs = {"Utah ski areas": (SKI, 60000)}
    if key == CACHE:
        jobs.update(
            {
                i: (
                    ROOT
                    + "Planning/"
                    + i.split("/")[0]
                    + "/MapServer/"
                    + i.split("/")[1],
                    d,
                )
                for i, d in [
                    ("Whisper_Ridge/0", 50000),
                    ("Powder_Mountain_KMZ/3", 30000),
                    ("Powder_Mountain_KMZ/1", 30000),
                    ("Powder_Mountain_KMZ/0", 30000),
                    ("Zoning/0", 5),
                    ("Zoning/1", 5),
                    ("Subdivisions/0", 5),
                    ("Open_Space_Bond_Project_new/9", 5),
                    ("Right_of_Ways/0", 5),
                ]
            }
        )
        jobs["Weber development agreements"] = (DA, 35000)
    else:
        jobs.update(
            {
                "Zoning": (s.ROOT + "Zoning_Service/FeatureServer/3", 5),
                "Plats": (s.SUB, 5),
            }
        )

    def test(item):
        label, (url, radius) = item
        row = dict(url=url, buffer_m=radius)
        try:
            fields = (
                "NAME" if url == SKI else "name,link,link2" if url == DA else "OBJECTID"
            )
            features = shapes(url, p.buffer(radius), fields)
            row.update(count=len(features), lots={})
            for i, g in lots.items():
                if features:
                    row["lots"][i] = distance(g, sh.union_all([h for _, h in features]))
                else:
                    row["lots"][i] = dict(
                        intersects=False, distance_m=None, overlap_m2=0
                    )
            if url in (SKI, DA):
                row["operations"] = []
                for a, h in features:
                    name = a.get("NAME") or a.get("name") or ""
                    if url == SKI or re.search(
                        "powder|snowbasin|snow basin|ski resort|wolf creek", name, re.I
                    ):
                        rec = dict(
                            label=(
                                name
                                if url == SKI
                                else (
                                    "Powder Mountain"
                                    if "powder" in name.lower()
                                    else "other resort"
                                )
                            ),
                            **distance(p, h)
                        )
                        row["operations"].append(rec)
                        if url == DA:
                            print(
                                "exhibit",
                                [
                                    (
                                        urlsplit(a.get(k) or "").hostname,
                                        (a.get(k) or "").lower().endswith(".pdf"),
                                    )
                                    for k in ["link", "link2"]
                                ],
                                flush=True,
                            )
        except Exception as e:
            row["error"] = error(e)
        print(label, row.get("count"), row.get("error"), flush=True)
        return label, row

    with ThreadPoolExecutor(4) as pool:
        out["layers"] = dict(pool.map(test, jobs.items()))
    return out


if __name__ == "__main__":
    k = CACHE if sys.argv[1] == "Cache" else SUMMIT
    with patch.object(edges.requests, "request", guard102):
        write(D / (sys.argv[1] + ".json"), surveys(k))
