"""Intersect only operating polygons and count public LIR geometries, never infer ownership."""

from refs101 import *
import fiona
from pathlib import Path

urls = {
    "Morgan": (
        "https://services5.arcgis.com/9zdKz4c9IFXMrlCe/arcgis/rest/services/TaxParcelQuery/FeatureServer/0",
        "OWNERNME1,OWNERNME2,PSTLADDRESS,PSTLCITY,PSTLSTATE,PSTLZIP5",
    ),
    "Wasatch": (
        "https://services3.arcgis.com/Zia6VWQ4RxQ1tr9G/arcgis/rest/services/WasatchCo_Parcels_Q42022/FeatureServer/74",
        "Name,Name2,MailAddres",
    ),
}


def run():
    raw = snap()
    targets = [person(raw[i]) for i in PAIR]
    with fiona.open("zip://" + str((CACHE / "tl_2025_us_county.zip").resolve())) as ds:
        counties = {
            v.properties["NAME"]: sh.geometry.shape(v.geometry)
            for v in ds
            if v.properties["STATEFP"] == "49"
            and v.properties["NAME"] in ("Summit", "Morgan", "Wasatch")
        }
    assert len(counties) == 3
    rows = []
    for line in next((CACHE.parent / "openskimap").glob("78b31b*.geojson")).open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        a = json.loads(line.rstrip(b",\n\r"))
        if a["properties"].get("status") != "operating":
            continue
        g = sh.make_valid(sh.force_2d(sh.geometry.shape(a["geometry"])))
        if not g.area:
            continue
        for county, geom in counties.items():
            if county not in urls or not g.intersects(geom):
                continue
            p = g.intersection(geom)
            if not p.area:
                continue
            rows.append((county, a["properties"].get("name") or "unnamed area", p))

    def count(job):
        c, name, p = job
        url, cols = urls[c]
        row = dict(county=c, area=name, source=url)
        try:
            keys = query(url, **spatial(p), returnIdsOnly="true").get("objectIds") or []
            row.update(records=0, complete=0, entity=False, mail=False)
            for j in range(0, len(keys), 80):
                q = query(
                    url,
                    objectIds=",".join(map(str, keys[j : j + 80])),
                    outFields=cols,
                    returnGeometry="true",
                    outSR=4326,
                )
                for f in q["features"]:
                    if (
                        not f.get("geometry")
                        or not sh.make_valid(geometry(f["geometry"]))
                        .intersection(p)
                        .area
                    ):
                        continue
                    a = f["attributes"]
                    names = [normalize(a[k] or "") for k in cols.split(",")[:2]]
                    if c == "Morgan":
                        t = " ".join(
                            ut63.tuple_key(
                                a["PSTLADDRESS"],
                                (a["PSTLCITY"] or "") + " " + (a["PSTLSTATE"] or ""),
                                a["PSTLZIP5"],
                            )
                            or ()
                        )
                    else:
                        t = ut63.postal((a["MailAddres"] or "").replace("#", " UNIT "))
                        t = re.sub(r"(\d{5}) ?\d{4}$", r"\1", t)
                        if not re.search(r" [A-Z]{2} \d{5}$", t) or len(t.split()) < 5:
                            t = ""
                    row["records"] += 1
                    row["complete"] += int(bool(t and any(names)))
                    row["entity"] |= any(n in names for n, _ in targets)
                    row["mail"] |= any(t == m for _, m in targets)
            row["status"] = "partial coverage"
        except Exception as e:
            row.update(status=status(e))
        print(
            c, name, row.get("records"), row.get("complete"), row["status"], flush=True
        )
        return row

    with ThreadPoolExecutor(3) as pool:
        out = list(pool.map(count, rows))
    safe(out)
    write(D / "supplement.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
