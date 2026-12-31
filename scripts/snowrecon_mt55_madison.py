"""Reuse the #477 polygons and the in-memory comparison method in d5f7f6aa."""

import os, sys, hashlib, re, time, datetime
from concurrent.futures import ThreadPoolExecutor
from pyproj import Transformer
from snowrecon_rank_mt55 import W, init, rb, b, e, M, read, save, sh, transform
from snowrecon_us34_follow import postal
from snowrecon_owner_blocks import normalize
import requests

PICKS = "25033610101010000 25033611101010000 25033614101010000".split()
fields = "PARCELID,OwnerName,OwnerAddress1,OwnerAddress2,OwnerAddress3,OwnerCity,OwnerState,OwnerZipCode"


def identity(a):
    name = normalize(a["OwnerName"])
    line = " ".join(a["OwnerAddress" + str(i)] or "" for i in range(1, 4))
    city, state, z = [str(a["Owner" + k] or "") for k in ("City", "State", "ZipCode")]
    addr = None
    if all(normalize(x) for x in (line, city, state)) and re.match(r"^\d{5}", z):
        addr = (postal(line.replace("#", " UNIT ")), postal(city), postal(state), z[:5])
    return name, addr


def match(pair, ref):
    for j, key in enumerate(("exact name", "mailing address")):
        if pair[j] and any(pair[j] == x[j] for x in ref):
            return "match (" + key + ")"
    return "no_match" if all(pair) else "incomplete identity"


def query(**params):
    for delay in [0, 2, 5]:
        time.sleep(delay)
        try:
            r = rb.checked(b.URL + "/query", params={"f": "json", **params}, timeout=50)
            if r.status_code in (401, 403):
                raise RuntimeError("access denied")
            data = r.json()
            if "error" not in data and not data.get("exceededTransferLimit"):
                return data
        except requests.exceptions.SSLError:
            raise
        except (ValueError, OSError):
            pass
    raise RuntimeError("DNRC query unavailable")


def envelope(p):
    return set(
        query(
            where="1=1",
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, p.bounds)),
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            returnIdsOnly="true",
        )["objectIds"]
        or []
    )


def eligible(p, areas, lot):
    return lot in PICKS or areas.intersects(p)


def polygons():
    os.environ["SG_WORK"] = str(W)
    sys.path.insert(0, str(e.D / "snowrecon_us_sweetgrass_rule10"))
    import screen

    assert (
        hashlib.sha256(screen.PBF.read_bytes()).hexdigest()
        == read(e.DOC / "sweetgrass-rule10/review.json")["osm"]["sha256"]
    )
    inv = Transformer.from_crs(32612, 4326, always_xy=True).transform
    polys = [
        transform(inv, p)
        for _, kind, p, _, _ in screen.mapped()
        if kind not in ("point_context", "piste_members") and p.area > 0
    ]
    save(W / "areas", [sh.geometry.mapping(p) for p in polys])
    print("areas", len(polys), flush=True)


def run():
    ids = M["lots"] + PICKS + list(read(W / "four.geo")) + list(read(W / "MT-O211/geo"))
    candidates = {}
    for f in query(
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        outFields=fields,
        returnGeometry="false",
    )["features"]:
        a = f["attributes"]
        candidates[a["PARCELID"]] = identity(a)
    assert set(candidates) == set(ids)
    polys = list(map(sh.geometry.shape, read(W / "areas")))
    areas = sh.union_all(polys)
    sh.prepare(areas)

    def fetch(batch):
        fs = query(
            f="geojson",
            objectIds=",".join(map(str, batch)),
            outFields=fields,
            outSR=4326,
            returnGeometry="true",
        )["features"]
        assert len(fs) == len(batch)
        return fs

    def select(fs):
        return [
            (f["properties"]["PARCELID"], identity(f["properties"]))
            for f in fs
            if eligible(
                sh.make_valid(sh.geometry.shape(f["geometry"])),
                areas,
                f["properties"]["PARCELID"],
            )
        ]

    with ThreadPoolExecutor(4) as pool:
        keys = sorted(set.union(*pool.map(envelope, polys)))
        print(len(keys), flush=True)
        members = [
            v
            for group in map(
                select,
                pool.map(fetch, [keys[i : i + 80] for i in range(0, len(keys), 80)]),
            )
            for v in group
        ]
    inside = {i for i, v in members}
    ref = {
        v for v in [v for i, v in members] + [candidates[k] for k in PICKS] if any(v)
    }
    lots = {}
    for k in ids:
        lots[k] = dict(match=match(candidates[k], ref), inside=k in inside)
    save(
        W / "match",
        dict(
            lots=lots,
            polygons=len(polys),
            candidate_count=len(keys),
            members=len(members),
            identities=len(ref),
            entities=len({v[0] for v in ref if v[0]}),
            incomplete=sum(not any(v) for k, v in members),
            source=b.URL,
            date=str(datetime.date.today()),
        ),
    )
    print(lots)


if __name__ == "__main__":
    init()
    if not (W / "areas").exists():
        polygons()
    run()
