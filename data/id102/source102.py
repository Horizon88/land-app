"""Separate parcel geometries and public masks. Never request names for cached batches."""

from refs101 import W, edges, patch, bounded, read, write, Path, CACHE, sh
from concurrent.futures import ThreadPoolExecutor
import fiona, json
from snowrecon_fs_edge_id_counties import SERVICES, COMPARE
from snowrecon_fs_edge_corners import xy, ll, transform, polygon

D = Path("data/id102")
US = Path("docs/snowrecon_us")
exclude = {"Ada", "Boise", "Gem", "Owyhee", "Valley", "Kootenai"}
REGIONS = {
    "Panhandle": ["Boundary", "Bonner", "Benewah", "Shoshone"],
    "Clearwater": ["Clearwater", "Latah", "Idaho", "Nez Perce"],
    "Payette": ["Adams", "Washington"],
    "Salmon-Challis": ["Lemhi", "Custer", "Butte", "Clark"],
    "Sawtooth north / Boise": ["Elmore", "Camas", "Blaine"],
}
IDL = "https://services2.arcgis.com/1cvrwLhZRFh3okEF/arcgis/rest/services/Idaho_Surface_Management_Agency/FeatureServer/6"
SMA = "https://services1.arcgis.com/gGHDlz6USftL5Pau/arcgis/rest/services/Surface_Management_Agency_WesternUS/FeatureServer/0"
state = "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Public_Idaho_Parcels_/FeatureServer/7"
with fiona.open("zip://" + str(CACHE / "tl_2025_us_county.zip")) as src:
    counties = {
        r.properties["NAME"]: sh.geometry.shape(r.geometry)
        for r in src
        if r.properties["STATEFP"] == "16" and r.properties["NAME"] not in exclude
    }
urls = {
    k: r["source"]
    for g in read(US / "retry90/unions.json")["groups"].values()
    for k, r in g["counties"].items()
    if "source" in r
}
urls.update(
    {
        k: v["url"]
        for k, v in read(US / "id95/sources.json")["counties"].items()
        if k in ["Custer", "Lemhi", "Clark"]
    }
)


def guard102(*args, **kw):
    import fcntl

    with edges.lock, (W / "bytes").open("a+") as fp:
        fcntl.flock(fp, fcntl.LOCK_SH)
        fp.seek(0)
        if int(fp.read() or 0) >= 2**30 - 64 * 2**20:
            raise RuntimeError("reserve")
    from live90 import checked

    return checked(*args, **kw)


def api(url, **kw):
    d = edges.get(
        url + "/query", method="POST", data={"f": "json", "where": "1=1", **kw}
    ).json()
    if d.get("error"):
        raise ValueError(d["error"]["code"])
    if d.get("exceededTransferLimit"):
        raise ValueError("partial")
    return d


def jobs():
    for reg, cs in REGIONS.items():
        for c in cs:
            assert c in counties
            u = urls.get(c, SERVICES.get(c, [state])[0])
            yield c, u, "County='" + c + "'" if u == state else "1=1", None
        a = sh.union_all([counties[c].envelope for c in cs])
        for tag, u, sql in [
            ("idl", IDL, "MGMT_AGNCY='PRIVATE'"),
            ("sma", SMA, "ADMIN_AGENCY_CODE NOT IN ('PVT','UND','UNK')"),
        ]:
            yield tag + reg.split()[0], u, sql, a.bounds


def one(job):
    k, u, sql, b = job
    folder = W / ("v2" + k if k in ("Custer", "Lemhi", "Clark") else k)
    folder.mkdir(exist_ok=True)
    try:
        if (folder / "done").exists():
            return
        if not (folder / "ids").exists():
            geo = (
                dict(
                    geometry=",".join(map(str, b)),
                    geometryType="esriGeometryEnvelope",
                    inSR=4326,
                )
                if b
                else {}
            )
            ids = sorted(
                api(u, where=sql, returnIdsOnly="true", **geo)["objectIds"] or []
            )
            write(folder / "ids", ids)
        ids = read(folder / "ids")
        print(k, len(ids), flush=True)
        if not ids:
            return
        meta = edges.get(u, params={"f": "json"}).json()
        oid = next(f["name"] for f in meta["fields"] if f["type"] == "esriFieldTypeOID")
        write(folder / "fields", [f["name"] for f in meta["fields"]])
        for j in range(0, len(ids), 800):
            p = folder / str(j)
            if p.exists():
                continue
            batch = ids[j : j + 800]
            fs = api(
                u,
                objectIds=",".join(map(str, batch)),
                outFields=oid,
                outSR=4326,
                geometryPrecision=7,
                returnGeometry="true",
                f="geojson",
            )["features"]
            for f in fs:
                f["id"] = int(f["properties"][oid])
            assert len(fs) == len(batch) and set(int(f["id"]) for f in fs) == set(batch)
            write(p, [[f["id"], f["geometry"]] for f in fs])
        (folder / "done").touch()
        print(k, "done", flush=True)
    except Exception as e:
        print(k, type(e).__name__, str(e)[:65], flush=True)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102), ThreadPoolExecutor(
        9
    ) as pool:
        list(
            pool.map(
                one,
                sorted(
                    jobs(),
                    key=lambda j: j[0][:3] not in ("idl", "sma")
                    and j[0] not in ("Boundary", "Bonner"),
                ),
            )
        )
