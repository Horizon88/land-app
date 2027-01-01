"""Montana only. Preserve private boundaries across the full national forest edge."""

import sys, json, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import snowrecon_corners97 as c
from snowrecon_park102 import lock, setup, W, read, save, r, sh, transform, edge, fetch
from snowrecon_mt_private91 import a, u

P = W / "strip"


def forest():
    setup("strip")
    meta, _, geo, cols = edge.pyogrio.raw.read(
        f"/vsizip/{edge.mt.CACHE/'bigbelt-seam/mt.zip'}/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        columns=["Mang_Name", "Unit_Nm", "Own_Type"],
    )
    fields = dict(zip(meta["fields"], cols))
    mgr, own, unit = (fields[key] for key in ("Mang_Name", "Own_Type", "Unit_Nm"))
    print(
        meta["fields"],
        meta["crs"],
        Counter(unit[mgr == "USFS"]).most_common(30),
        flush=True,
    )
    nf = sh.from_wkb(geo[mgr == "USFS"])
    line = sh.union_all(sh.make_valid(nf)).boundary
    (P / "edge").write_bytes(line.wkb)
    print(line.length, sh.get_num_coordinates(line), flush=True)
    np.save(P / "pad", geo[own != "PVT"])
    with edge.fiona.open(
        "zip://" + str(edge.mt.CACHE / "tl_2025_us_aiannh.zip")
    ) as src:
        np.save(
            P / "tribal",
            sh.to_wkb(
                [
                    transform(edge.xy, sh.geometry.shape(x.geometry))
                    for x in src.filter(bbox=(-117, 44, -104, 50))
                ]
            ),
        )


def query(key, url, method="GET", **params):
    for n in range(3):
        raw = fetch(
            key,
            url,
            dict({"f": "json", "where": "1=1"}, **params),
            limit=160 * 2**20,
            method=method,
        )
        if raw:
            try:
                data = json.loads(raw)
                if "error" not in data:
                    return data
                print(key, str(data["error"])[:110], flush=True)
            except ValueError:
                pass
        if any(x["http"] in (401, 403) and x["url"] == url for x in r.log["requests"]):
            break
        time.sleep(2**n)
    raise RuntimeError(key + " unavailable")


def ids():
    setup("strip")
    line = sh.from_wkb((P / "edge").read_bytes())
    pieces = list(edge.batches(line.simplify(10), 1800))
    print("edge batches", len(pieces), flush=True)

    def one(item):
        j, paths = item
        dest = P / f"{j}.ids"
        if dest.exists():
            return
        geo = json.dumps(
            dict(paths=paths, spatialReference=dict(wkid=5070)), separators=(",", ":")
        )
        data = query(
            "DNRC edge inventory",
            c.url,
            "POST",
            geometry=geo,
            geometryType="esriGeometryPolyline",
            inSR=5070,
            distance=1012,
            units="esriSRUnit_Meter",
            spatialRel="esriSpatialRelIntersects",
            returnIdsOnly="true",
            where="PropType IN ('Improved Property','Vacant Land')",
        )
        save(dest, data["objectIds"] or [])
        print(j, len(data["objectIds"] or []), flush=True)

    one((0, pieces[0]))
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(one, enumerate(pieces)))
    allids = sorted({i for j in range(len(pieces)) for i in read(P / f"{j}.ids")})
    save(P / "ids", allids)
    print("total", len(allids), flush=True)


def sma():
    setup("sma")
    w = W / "sma"
    url = u.SMA + "/query"
    data = query(
        "SMA inventory",
        url,
        geometry=",".join(map(str, a.state("MT").bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=5070,
        returnIdsOnly="true",
        where="ADMIN_AGENCY_CODE NOT IN ('PVT','UNK','UND')",
    )
    nums = data["objectIds"]
    save(w / "ids", nums)
    print("sma", len(nums), flush=True)

    def one(i):
        dest = w / str(i)
        if dest.exists():
            return
        v = query(
            "SMA geometry",
            url,
            f="geojson",
            where=f"OBJECTID={i}",
            outFields="ADMIN_AGENCY_CODE",
            outSR=5070,
            returnZ="false",
            returnM="false",
        )
        (g,) = v["features"]
        assert g["properties"]["ADMIN_AGENCY_CODE"] not in ("PVT", "UNK", "UND", None)
        dest.write_bytes(sh.from_geojson(json.dumps(g["geometry"])).wkb)
        print(i, dest.stat().st_size, flush=True)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, nums))


def parcels():
    setup("strip")
    nums = read(P / "ids")
    batches = list(a.chunks(nums, 800))
    names = {}

    def batch(j):
        ids = batches[j]
        data = query(
            "DNRC strip parcels",
            c.url,
            "POST",
            f="geojson",
            objectIds=",".join(map(str, ids)),
            outFields="OBJECTID,PARCELID,OwnerName",
            outSR=5070,
            geometryPrecision=4,
            returnM="false",
            returnZ="false",
        )
        assert sorted(x["properties"]["OBJECTID"] for x in data["features"]) == ids
        result = []
        for x in data["features"]:
            z = x["properties"]
            name = z["OwnerName"] or ""
            group = c.comparable(name)
            with lock:
                token = names.setdefault(group, len(names) + 1) if group else None
            result.append(
                [z["OBJECTID"], z["PARCELID"], token, c.classify(name), x["geometry"]]
            )
        save(P / f"{j}.lots", result)
        print(j, len(result), flush=True)

    batch(0)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(batch, range(1, len(batches))))


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
