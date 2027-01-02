from source128 import *
from pyproj import Transformer
from shapely.ops import transform

info = read("docs/snowrecon_us/carbon116/carbon.json")


def layer(key, u):
    r = query(key, u, {"f": "json"})
    if r:
        d = r.json()
        print(
            key,
            d.get("name"),
            [(i["id"], i["name"]) for i in d.get("layers", [])][:20],
            [i["name"] for i in d.get("fields", [])][:40],
            flush=True,
        )


def check(key, u, where="1=1"):
    v = carbon("native")[0]["fit"]
    lon, lat = v["lon"], v["lat"]
    params = dict(
        f="json",
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, [lon - 0.17, lat - 0.13, lon + 0.17, lat + 0.13])),
        inSR=4326,
        where=where,
        returnCountOnly="true",
        spatialRel="esriSpatialRelIntersects",
    )
    r = query(key, u + "/query", params)
    if r:
        rec = load("sources")
        rec[key].update(
            bounds=params["geometry"], count=r.json().get("count"), where=where
        )
        m.save("sources", rec)
        print(key, r.json().get("count"))


if __name__ == "__main__":
    state = read(m.W / "osli")[2][1]
    layer("stateLayers", state)
    layer("countyRoad", info["sources"]["roads"])
    check(
        "BLM",
        "https://nlsdbpubgis.blm.gov/arcgishub/rest/services/HUB/BLM_Natl_MLRS_LUA_ROW/FeatureServer/0",
    )
    catalog(
        "functional", "orgid:WI04Bd6haCzitbuQ AND (road OR classification OR route)"
    )
    catalog("lease", "orgid:wPANluuHr3B1qhK5 AND (lease OR easement OR right)")
    check(
        "EDW", "https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_MVUM_01/MapServer/1"
    )
