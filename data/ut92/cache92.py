"""Anonymous Cache control comparisons. All names and mailing tuples stay local to run()."""

from live90 import *
from aff81 import district
from urllib.parse import urlsplit


def once(url, **params):
    return edges.get(url, params=params)


def run():
    a = read("data/nv90/review.json")
    ids = sorted(k.split("|")[-1] for k in a["lots"] if "16-110" not in k)
    touched = {
        e["parcel"]
        for i in ids
        for e in a["lots"]["UT|Cache|" + i]["neighbours"]
        if e["parcel"] and e["county"] == "Cache"
    }
    control = "16-014-0002"
    keys = sorted(touched | {control} | set(ids))
    hits = county(
        where="tax_id IN ("
        + ",".join(map(repr, keys + [i.replace("-", "") for i in keys]))
        + ")",
        returnGeometry="false",
    )
    vals = {
        i: identity(f["properties"])
        for i in keys
        for f in hits
        if f["properties"]["tax_id"].replace("-", "") == i.replace("-", "")
    }
    assert (
        all(all(vals[i]) for i in ids + [control])
        and len({vals[i][0] for i in ids}) == 1
    )
    targets = [vals[i] for i in ids]

    def compare(records):
        return dict(
            records=len(records),
            complete=sum(all(v) for v in records),
            entity=any(t[0] == v[0] for t in targets for v in records),
            mail=any(t[1] == v[1] for t in targets for v in records),
            missing_entity=sum(not v[0] for v in records),
            missing_mail=sum(not v[1] for v in records),
            both=any(t in records for t in targets),
        )

    out = dict(
        ids=ids,
        neighbours={
            i: (
                "ownership_unverified"
                if not vals.get(i, (None,))[0]
                else "same" if vals[i][0] == targets[0][0] else "different"
            )
            for i in sorted(touched - set(ids))
        },
        excluded_reference=compare([vals[control]]),
        areas={},
        irs={},
    )
    out["status"] = "unresolved"
    names = us72.operating()
    for state in ("ut", "id"):
        data = list(
            csv.DictReader(
                io.StringIO(
                    edges.get(
                        "https://www.irs.gov/pub/irs-soi/eo_" + state + ".csv"
                    ).content.decode("latin1")
                )
            )
        )
        out["irs"][state] = dict(
            rows=len(data),
            categories=sorted(
                {
                    us72.category(v, names)
                    for v in data
                    for t in targets
                    if t[0] == normalize(v["NAME"])
                    or t[1] == " ".join(us72.postal(v) or ())
                }
            ),
        )
    out["signal"] = any(terms(t[0]) or t[0] in names for t in targets)
    safe(out)
    write(W / "cache92", out)
    labels = ["Beaver Mountain", "Cherry Peak", "Powder Mountain", "Snowbasin"]
    for line in next(
        (Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson")
    ).open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        v = json.loads(line.rstrip(b",\n\r"))
        if v["properties"].get("status") != "operating":
            continue
        for label in labels:
            if label.lower() not in str(v["properties"].get("name")).lower():
                continue
            p = sh.make_valid(sh.force_2d(sh.geometry.shape(v["geometry"])))
            if not p.intersects(sh.box(-113, 40, -110, 43)):
                continue
            _, records, err = district((label, p))
            row = dict(cache=compare(records), error=err)
            row["cache"]["host"] = "gis.cachecounty.gov"
            row["cache"]["incomplete_positions"] = [
                i for i, v in enumerate(records) if not all(v)
            ]
            row["cache"]["status"] = (
                "not_checked" if any(not all(v) for v in records) else "checked"
            )
            out["areas"][label] = row
            if label in ("Snowbasin", "Powder Mountain"):
                q = edges.query(
                    "Weber",
                    where="1=1",
                    geometryType="esriGeometryEnvelope",
                    geometry=",".join(map(str, p.bounds)),
                    inSR=4326,
                    outSR=4326,
                    returnGeometry="true",
                    outFields="PARCEL_ID",
                )
                found = sorted(
                    {
                        str(f["attributes"]["PARCEL_ID"])
                        for f in q["features"]
                        if f.get("geometry")
                        and sh.make_valid(geometry(f["geometry"])).intersection(p).area
                        > 0
                    }
                )
                print(label, len(found), flush=True)
                with patch.object(web, "get", once), ThreadPoolExecutor(5) as pool:

                    def lookup(i):
                        if (W / "stop").exists():
                            return None, None
                        try:
                            return pair(i)
                        except Exception:
                            return None, None

                    rows = list(pool.map(lookup, found))
                    row["weber"] = compare(rows)
                    row["weber"]["host"] = urlsplit(web.BASE).hostname
                    row["weber"]["incomplete_positions"] = [
                        i for i, v in enumerate(rows) if not all(v)
                    ]
                    row["weber"]["status"] = (
                        "not_checked" if any(not all(v) for v in rows) else "checked"
                    )
            safe(out)
            write(W / "cache92", out)
    assert set(out["areas"]) == set(labels)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
