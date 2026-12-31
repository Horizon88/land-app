from collect66 import *
import snowrecon_rank_nw as nw
from snowrecon_dd_west import PAD_URLS
from shapely.ops import transform

ORDER = [370, 396, 356, 389]


def geo(r):
    return {i: sh.geometry.shape(g) for i, g in read(WORK / str(r)).items()}


def candidates(r):
    rows = read(WORK / f"{r}.blocks")
    parent = roots(r)
    return {
        i: g
        for i, g in geo(r).items()
        if i in parent
        or (
            rows[i]["block"]
            and rows[i]["block"] in {rows[k]["block"] for k in parent}
            and rows[i]["private"] is not False
        )
    }


def fetch(r):
    area = sh.union_all(list(candidates(r).values()))
    for layer, url in [
        ("dem", nw.TNM),
        ("state", nw.STATE if r != 356 else u.dd.top.SMA),
    ]:
        path = WORK / f"{r}.{layer}"
        if path.exists():
            continue
        try:
            if layer == "dem":
                d = get(
                    url,
                    bbox=",".join(map(str, area.buffer(0.005).bounds)),
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    max=500,
                ).json()
                assert len(d["items"]) == d["total"]
                save(path, [x["downloadURL"] for x in d["items"]])
                print(r, len(d["items"]), flush=True)
            else:
                box = area.buffer(0.001)
                rows = request(
                    url,
                    f="geojson",
                    where="1=1",
                    geometryType="esriGeometryEnvelope",
                    geometry=",".join(map(str, box.bounds)),
                    inSR=4326,
                    outSR=4326,
                    spatialRel="esriSpatialRelIntersects",
                    outFields="ADMIN_AGENCY_CODE" if r == 356 else "OBJECTID",
                    returnGeometry="true",
                )
                out = []
                for v in rows["features"]:
                    a = v["properties"].get("ADMIN_AGENCY_CODE")
                    if r == 356 and a in (
                        "PVT",
                        "UNK",
                        "Private",
                        "Unk",
                        "P",
                        "PRIVATE",
                        None,
                    ):
                        continue
                    p = sh.make_valid(sh.geometry.shape(v["geometry"])).intersection(
                        box
                    )
                    if p.area:
                        out.append(
                            dict(forest=a == "USFS", geometry=sh.geometry.mapping(p))
                        )
                save(path, out)
                print(r, layer, len(out), flush=True)
        except Exception as e:
            print(r, layer, type(e).__name__, flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch, ORDER))
    if not (WORK / "UT.zip").exists():
        (WORK / "UT.zip").write_bytes(get(PAD_URLS["UT"]).content)
