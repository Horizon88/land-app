from areas81 import *
from records import dd, status
from cache78 import us72
import csv, io
import snowrecon_mt59_screen as mt

fields = "tax_id,owner_name,owner_address1,owner_address2,owner_city_state_zip"


def county(**kw):
    q = retrieve(
        dd.SOURCES["Cache"], f="geojson", outSR=4326, outFields=fields, **kw
    ).json()
    assert not q.get("exceededTransferLimit") and not q.get("properties", {}).get(
        "exceededTransferLimit"
    )
    return q["features"]


def identity(v):
    loc = (v["owner_city_state_zip"] or "").rsplit(None, 1)
    unit = (
        ut63.tuple_key(
            " ".join(filter(None, [v["owner_address1"], v["owner_address2"]])), *loc
        )
        if len(loc) == 2
        else None
    )
    return normalize(v["owner_name"]), ((" ".join(unit)) if unit else None)


from match81 import match


def district(job):
    name, p = job
    try:
        hits = county(
            where="1=1",
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            geometry=",".join(map(str, p.bounds)),
            spatialRel="esriSpatialRelIntersects",
            returnGeometry="true",
        )
        return (
            name,
            [
                identity(f["properties"])
                for f in hits
                if f.get("geometry")
                and p.intersection(sh.make_valid(sh.geometry.shape(f["geometry"]))).area
                > 0
            ],
            None,
        )
    except Exception as e:
        return name, [], status(e)


def run():
    keys = cache_ids()
    cand = {
        v["properties"]["tax_id"].replace("-", ""): identity(v["properties"])
        for v in county(
            where="tax_id IN ("
            + ",".join(map(repr, keys + [i.replace("-", "") for i in keys]))
            + ")",
            returnGeometry="false",
        )
    }
    vals = {i: cand[i.replace("-", "")] for i in keys}
    assert (
        all(all(v) for v in vals.values()) and len({v[0] for v in vals.values()}) == 1
    )
    areas = operating()
    jobs = [(n, p) for n, p in areas.values() if p.area]
    refs = {}
    out = {}
    with ThreadPoolExecutor(5) as pool:
        for name, group, err in pool.map(district, jobs):
            refs[name] = group
            out[name] = dict(
                records=len(group), complete=sum(all(v) for v in group), error=err
            )
    print(out, flush=True)
    with patch.object(web, "get", retrieve), ThreadPoolExecutor(5) as pool:
        controls = sorted(set.union(*pool.map(web.controls, web.TERMS)) | CONFIRMED)
        weber = list(pool.map(pair, controls))
        assert all(all(v) for v in weber)
        refs["Weber"] = weber
        refs["confirmed"] = [v for k, v in zip(controls, weber) if k in CONFIRMED]
    try:
        q = retrieve(
            dd.SOURCES["MT"],
            where="PARCELID IN (" + ",".join(map(repr, mt.PICKS)) + ")",
            outFields=mt.fields,
            returnGeometry="false",
            f="json",
        ).json()
        pairs = [mt.identity(f["attributes"]) for f in q["features"]]
        assert len(pairs) == 3 and all(all(v) for v in pairs)
        refs["YC"] = [(n, " ".join(a)) for n, a in pairs]
    except Exception as e:
        out["YC"] = dict(error=status(e))
    print("reference counts", len(weber), len(refs.get("YC", [])), flush=True)
    irs = {}
    names = us72.operating()
    for state in ["ut", "id"]:
        r = edges.get("https://www.irs.gov/pub/irs-soi/eo_" + state + ".csv")
        rows = list(csv.DictReader(io.StringIO(r.content.decode("latin1"))))
        irs[state] = [
            (
                normalize(v["NAME"]),
                " ".join(us72.postal(v) or ()),
                us72.category(v, names),
            )
            for v in rows
        ]
    reports = {}
    for i, v in vals.items():
        hits = {k: match(v, rs) for k, rs in refs.items()}
        reports[i] = dict(
            matches={k: a for k, a in hits.items() if any(a.values())},
            affiliation_signal=terms(v[0]) or v[0] in names,
            irs={
                s: sorted(
                    {code for name, addr, code in rows if v[0] == name or v[1] == addr}
                )
                for s, rows in irs.items()
            },
        )
    print(reports[ROOT], flush=True)
    save(
        "affiliation",
        dict(
            lots=reports,
            operating=out,
            weber=len(weber),
            yc=len(refs.get("YC", [])),
            irs_rows={k: len(v) for k, v in irs.items()},
        ),
    )


def classify_block():
    keys = cache_ids()
    features = county(
        where="tax_id IN ("
        + ",".join(map(repr, keys + [i.replace("-", "") for i in keys]))
        + ")",
        returnGeometry="false",
    )
    names = {identity(f["properties"])[0] for f in features}
    assert len(features) == len(keys) and len(names) == 1 and all(names)
    name = next(iter(names)).upper()
    label = (
        "entity"
        if re.search(r"\b(L L C|LLC|LP|INC|CORP|COMPANY|LTD|LLP|CORPORATION)\b", name)
        else "trust" if "TRUST" in name else "other"
    )
    save("class", dict(kind=label, count=len(names), lots=len(features)))


if __name__ == "__main__":
    run()
    classify_block()
