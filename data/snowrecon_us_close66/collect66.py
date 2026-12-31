"""Fetch only public geography. Compare identities before returning anonymous blocks."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from collections import defaultdict
import re
import snowrecon_ut_verify as u
import snowrecon_weber_screen as web
from affiliation import t, identity, fields, PICKS, match
from collect import WORK, guarded
from floors66 import D, SITES, read, save
from snowrecon_rule10_us34 import classify
from snowrecon_ut_verify import sh, n

MT = [338, 357, 370, 396, 389]
UT = {349: "Wasatch", 365: "Summit", 356: "Weber"}
PRIOR = "230110005 230110010 230110030".split()


def roots(rank):
    s = SITES[rank]
    if rank in (370, 396):
        (p,) = [
            v["properties"]
            for v in read("docs/mt_parcels.geojson")["features"]
            if v["properties"]["url"].endswith("#" + s["id"])
        ]
        prefixes = [
            v.replace("-", "")
            for v in re.findall(r"\d{2}-\d{4}-\d{2}-\d-\d{2}-\d{2}", p["name"])
        ]
        assert len(prefixes) == 2
        path = WORK / f"{rank}.ids"
        if not path.exists():
            where = " OR ".join(f"PARCELID LIKE '{k}%'" for k in prefixes)
            data = request(
                t.DNRC,
                f="json",
                where=where,
                outFields="PARCELID",
                returnGeometry="false",
            )
            ids = sorted(a["attributes"]["PARCELID"] for a in data["features"])
            print(rank, ids, flush=True)
            assert len(ids) == 2 and p["parcel"] in ids
            save(path, ids)
        return read(path)
    return s["lots"]


def get(url, **params):
    r = guarded(url, params=params, timeout=45)
    r.raise_for_status()
    return r


def request(url, **params):
    v = get(url + "/query", **params).json()
    if v.get("error") or v.get("exceededTransferLimit"):
        raise ValueError("incomplete response")
    return v


def parcels(rank):
    mt = rank in MT
    url = t.DNRC if mt else n.w.URLS["UT-" + UT[rank]]
    keys = fields.split(",") if mt else ["PARCEL_ID", "OWN_TYPE"]
    ids = roots(rank)

    def load(ids=None, box=None):
        where = keys[0] + " IN (" + ",".join(map(repr, ids)) + ")" if ids else "1=1"
        return list(n.w.raw(url, keys, where, box))

    anchors = load(ids)
    assert {a[keys[0]] for a, g in anchors} == set(ids)
    area = sh.union_all([g for a, g in anchors])
    rows = (
        load(box=area.buffer(0.0001).bounds)
        if rank in [370, 396, 389, 356]
        else anchors
    )
    geos = defaultdict(list)
    records = {}
    for j, (a, g) in enumerate(rows):
        if not g.intersects(area):
            continue
        pid = a[keys[0]]
        if not pid or pid == "99999999999999999":
            pid = f"unkeyed-{j}"
        geos[pid].append(g)
        records[pid] = a
    assert set(ids) <= geos.keys()
    geometry = {i: sh.union_all(gs) for i, gs in geos.items()}
    save(WORK / str(rank), {i: sh.geometry.mapping(g) for i, g in geometry.items()})
    print(rank, len(geometry), flush=True)
    return records


def anonymize(rank, records, control, refs):
    from aff64 import match as irs_match

    ids = roots(rank)
    order = ids + sorted(records.keys() - set(ids))
    if rank in MT:
        pairs = {i: identity(a) for i, a in records.items()}
        private = {i: None for i in records}
    elif rank == 356:
        with ThreadPoolExecutor(4) as pool:
            pairs = dict(zip(order, pool.map(web.identity, order)))
        private = {i: a["OWN_TYPE"] == "Private" for i, a in records.items()}
    else:
        pairs = {i: (None, None) for i in records}
        private = {i: a["OWN_TYPE"] == "Private" for i, a in records.items()}
    blocks = u.blocks(order, {i: p[0] for i, p in pairs.items()})
    for i, p in pairs.items():
        row = blocks[i]
        row.update(private=private[i], operator=classify(p[0] or ""))
        if rank in MT:
            row.update(yellowstone=match(p, control), irs=irs_match([p], refs))
        elif rank == 356:
            row.update(weber=match(p, control), prior=match(p, refs))
    return blocks


def main():
    from aff64 import IRS, reference
    import csv, io

    with patch.object(n.w, "request", request), patch.object(web, "get", get):
        with ThreadPoolExecutor(3) as pool:
            tasks = {r: pool.submit(parcels, r) for r in MT + list(UT)}
            picks = list(
                n.w.raw(
                    t.DNRC,
                    fields.split(","),
                    "PARCELID IN (" + ",".join(map(repr, PICKS)) + ")",
                )
            )
            assert {a["PARCELID"] for a, g in picks} == set(PICKS)
            control = [identity(a) for a, g in picks]
            assert all(all(v) for v in control)
            import json

            names = set()
            for key in ["ski_areas", "lifts", "runs"]:
                with (WORK / key).open("rb") as f:
                    for line in f:
                        if line.startswith(b'{"geometry"') and b"operating" in line:
                            p = json.loads(line.rstrip(b",\r\n"))["properties"]
                            if p["status"] == "operating":
                                names.add(n.ob.normalize(p.get("operator")))
                                if key == "ski_areas":
                                    names.add(n.ob.normalize(p.get("name")))
            names.discard(None)
            ref = reference(
                csv.DictReader(
                    io.StringIO(get(IRS.format("mt")).content.decode("utf-8-sig"))
                ),
                names,
            )
            for rank, task in tasks.items():
                try:
                    records = task.result()
                    if rank == 356:
                        ids = sorted(set.union(*pool.map(web.controls, web.TERMS)))
                        assert len(ids) >= 77
                        control = list(pool.map(web.identity, ids))
                        ref = list(pool.map(web.identity, PRIOR))
                        assert len(set(ref)) == 1 and all(all(v) for v in ref + control)
                        print("Weber controls", len(ids), flush=True)
                    result = anonymize(rank, records, control, ref)
                    save(WORK / f"{rank}.blocks", result)
                    print(rank, [(i, result[i]) for i in roots(rank)], flush=True)
                except Exception as ex:
                    raise RuntimeError(
                        f"rank {rank} pending_retry ({type(ex).__name__})"
                    ) from None


if __name__ == "__main__":
    main()
