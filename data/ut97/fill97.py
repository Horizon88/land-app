"""Check independent public geometry on the exact gaps. No ownership attributes."""

from nv97 import *
from public94 import get

layers = {
    "5cf6e3": ("Lander", "APN", "OBJECTID"),
    "b03700": ("Nye", "PIN", "OBJECTID"),
    "d308d2": ("Humboldt", "PIN", "FID"),
    "146188": ("Elko", "PARCELNUMB", "FID"),
    "001b39": ("Lander", "PARCEL", "OBJECTID"),
}


def candidates():
    for c, items in read(W / "nvitems").items():
        for a in items:
            k = a["item"][:6]
            if k in layers:
                (x, y), (r, t) = a["extent"]
                extent = transform(project(4326, 32611), sh.box(x, y, r, t))
                for q in targets():
                    i = q["order"]
                    if archive["windows"][i]["missing_by_county_m2"].get(
                        c, 0
                    ) > 0 and extent.intersects(square(q)):
                        yield k, i, a["url"] + "/0"


def collect(job):
    k, i, url = job
    file = W / f"alt-{k}-{i}.gz"
    if file.exists():
        return
    c, f, oid = layers[k]
    try:
        data = get(
            url + "/query",
            f="json",
            where="1=1",
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, square(queue[i]).bounds)),
            inSR=32611,
            outSR=32611,
            returnGeometry="true",
            outFields=f + "," + oid,
        )
        assert not data.get("error") and not data.get("exceededTransferLimit")
        rows = []
        for x in data["features"]:
            if not x.get("geometry"):
                continue
            val = str(x["attributes"][f] or "")
            if not re.fullmatch("[0-9A-Za-z./ -]+", val) or not any(
                t.isdigit() for t in val
            ):
                continue
            rows.append([val, sh.make_valid(geometry(x["geometry"])).wkb_hex])
        write(file, dict(rows=rows))
        print(k, i, len(rows), flush=True)
    except Exception as e:
        write(file, dict(error=status(e), rows=[]))
        print(k, i, status(e), flush=True)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        3
    ) as pool:
        list(pool.map(collect, candidates()))
