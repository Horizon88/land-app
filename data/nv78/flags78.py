from checks import *
from records import retrieve
from grid import CACHE


def utah_flags():
    rows = {}
    for c in ["Cache", "Utah", "Tooele", "Summit"]:
        keys = [
            k.split("|")[-1]
            for k in inventory("UT")[1]
            if k.startswith("UT|" + c + "|")
        ]
        try:
            url = edges.SOURCE.format(c + "_LIR")
            v = edges.get(
                url + "/query",
                params=dict(
                    f="json",
                    where=ut63.clause(keys),
                    returnGeometry="false",
                    outFields="PARCEL_ID,SUBDIV_NAME,HOUSE_CNT,TOTAL_MKT_VALUE,BLDG_SQFT",
                ),
            ).json()
            assert not v.get("exceededTransferLimit")
            for a in v["features"]:
                t = a["attributes"]
                plat = t["SUBDIV_NAME"] or ""
                rows[c + "|" + t["PARCEL_ID"]] = dict(
                    has_plat=bool(plat.strip()),
                    plat_signal=bool(
                        re.search(
                            "SKI|RESORT|POWDER MOUNTAIN|PARK CITY|DEER VALLEY|BRIGHTON|SUNDANCE",
                            plat.upper(),
                        )
                    ),
                    built=(
                        bool(t["HOUSE_CNT"] or t["BLDG_SQFT"])
                        if t["HOUSE_CNT"] != None or t["BLDG_SQFT"] != None
                        else None
                    ),
                    high_market=(
                        t["TOTAL_MKT_VALUE"] >= 1000000
                        if t["TOTAL_MKT_VALUE"] != None
                        else None
                    ),
                )
        except Exception as e:
            rows[c] = status(e)
    write(W / "utflags", rows)


def ski():
    sites = []
    labels = {}
    rect = sh.box(-119, 37, -113.7, 43)
    for kind in ["ski_areas", "runs", "lifts"]:
        path = (
            next((CACHE.parent / "openskimap").glob("78b31b*.geojson"))
            if kind == "ski_areas"
            else CACHE.parent / "honshu-retry" / (kind + ".geojson")
        )
        for line in path.open("rb"):
            if not line.startswith(b'{"geometry"'):
                continue
            a = json.loads(line.rstrip(b",\r\n"))
            prop = a["properties"]
            if prop.get("status") != "operating":
                continue
            g = sh.force_2d(sh.geometry.shape(a["geometry"]))
            if not rect.intersects(g):
                continue
            if kind == "ski_areas" and prop.get("name"):
                labels[prop["name"]] = g.geom_type
            sites.append(sh.make_valid(transform(project(4326, 32611), g)))
    print(
        [a for a in labels if re.search("ruby|elko|sno bowl|lamoille", a, re.I)],
        flush=True,
    )
    assert sites
    tree = sh.STRtree(sites)
    shapes = inventory("NV")[1]
    shapes.update({k: sh.from_wkb(h) for k, h in read(W / "additions.gz").items()})
    write(
        W / "skigaps",
        {k: p.distance(sites[tree.nearest(p)]) for k, p in shapes.items()},
    )


if __name__ == "__main__":
    utah_flags()
    ski()
