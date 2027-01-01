"""Cache and Weber reference retry. Export counts only."""

from public94 import *
from aff81 import fields

VIEW = "https://maps.webercountyutah.gov/arcgis/rest/services/gis/parcels_geogizmo2/MapServer/0"


def run():
    old = read("data/ut92/review.json")["cache"]
    ids = old["ids"] + ["16-012-0001", "16-012-0004"]
    hits = county(
        where="tax_id IN ("
        + ",".join(map(repr, ids + [i.replace("-", "") for i in ids]))
        + ")",
        returnGeometry="false",
    )
    targets = {
        i: identity(f["properties"])
        for f in hits
        for i in ids
        if f["properties"]["tax_id"].replace("-", "") == i.replace("-", "")
    }
    assert len(targets) == len(ids) and all(all(t) for t in targets.values())
    out = []
    for line in next(
        (Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson")
    ).open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        v = json.loads(line.rstrip(b",\n\r"))
        label = next(
            (
                n
                for n in ("Snowbasin", "Powder Mountain")
                if n.lower() in str(v["properties"].get("name")).lower()
            ),
            None,
        )
        if v["properties"].get("status") != "operating" or label not in (
            "Snowbasin",
            "Powder Mountain",
        ):
            continue
        p = sh.make_valid(sh.force_2d(sh.geometry.shape(v["geometry"])))
        if not sh.box(-113, 40, -110, 43).intersects(p):
            continue
        kw = dict(
            where="1=1",
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, p.bounds)),
            inSR=4326,
            outSR=4326,
            returnGeometry="true",
        )
        for c in ["Weber", "Cache"]:
            priorrow = old["areas"][label][c.lower()]
            slots = priorrow["incomplete_positions"]
            if not slots:
                continue
            base = us72.LIR.replace("Cache", c)
            data = get(base + "/query", f="json", outFields="PARCEL_ID", **kw)
            assert not data.get("exceededTransferLimit")
            lir = {
                f["attributes"]["PARCEL_ID"]
                for f in data["features"]
                if f.get("geometry")
                and sh.make_valid(geometry(f["geometry"])).intersection(p).area > 0
            }
            cols = [f["name"] for f in get(base, f="json")["fields"]]
            assert not any(re.search("OWNER|MAIL", a, re.I) for a in cols)
            row = dict(
                area=label,
                county=c,
                requested=len(slots),
                lir_hits=len(lir),
                lir_identity=False,
                date="2027-01-01",
                host=urlsplit(VIEW if c == "Weber" else base).hostname,
            )
            if c == "Cache":
                row.update(complete=0, status="not_checked")
            else:
                q = edges.query("Weber", outFields="PARCEL_ID", **kw)
                keys = sorted(
                    {
                        str(f["attributes"]["PARCEL_ID"])
                        for f in q["features"]
                        if f.get("geometry")
                        and sh.make_valid(geometry(f["geometry"])).intersection(p).area
                        > 0
                    }
                )
                assert len(keys) == priorrow["records"]
                needed = [keys[i] for i in slots]
                clean = lambda i: re.sub(r"\D", "", str(i)).lstrip("0")
                lookup = get(
                    VIEW + "/query",
                    f="json",
                    outFields="PARCEL_ID,NAME_ONE,STREET,CITY_STATE,ZIPCODE",
                    **dict(kw, returnGeometry="false")
                )
                assert not lookup.get("exceededTransferLimit")
                records = {}
                for f in lookup["features"]:
                    a = f["attributes"]
                    t = ut63.tuple_key(a["STREET"], a["CITY_STATE"], a["ZIPCODE"])
                    records.setdefault(clean(a["PARCEL_ID"]), []).append(
                        (normalize(a["NAME_ONE"] or ""), " ".join(t or ()))
                    )
                values = [records.get(clean(i), []) for i in needed]
                row.update(
                    viewer_hits=sum(bool(x) for x in values),
                    complete=sum(bool(x) and all(all(z) for z in x) for x in values),
                    lir_overlap=len(set(needed) & lir),
                )
                row["status"] = (
                    "checked" if row["complete"] == len(slots) else "not_checked"
                )
                for key, group in [("prior", ids[:3]), ("new", ids[3:])]:
                    row[key] = dict(
                        entity=any(
                            z[0] == targets[i][0]
                            for x in values
                            for z in x
                            for i in group
                        ),
                        mail=any(
                            z[1] == targets[i][1]
                            for x in values
                            for z in x
                            for i in group
                        ),
                    )
            print(row, flush=True)
            out.append(row)
    assert sum(r["requested"] for r in out) == 23
    safe(out)
    write(W / "alternate", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
