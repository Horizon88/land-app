"""Compare in memory only. Persist anonymous block numbers and flags."""

from floor64 import D, rows, read, save, BOROUGHS
from aff64 import address, match, normalize, guarded, measure, DAY
import shapely as sh
from shapely.geometry import shape
from shapely.ops import transform
from pyproj import Transformer
import re, requests
from itertools import combinations

SOURCES = read("data/snowrecon_ak_blocks/sources.json")
FIELDS = {
    "anchorage": "Parcel_ID,Owner_Name,Owner_Address,Owner_City,Owner_State,Owner_Zip,Zoning_District,Plat_Number,Appraised_Building_Value",
    "kenai": "PARCEL_ID,OWNER,OWN_TYPE_1,MAILING_ADDRESS,MAILING_CITY,MAILING_STATE,MAILING_ZIP,PLAT,SUBNAME,IMPROVEMENT_VALUE",
    "fairbanks": "PAN,Owner1,Owner2,Owner3,Mailing_Address,CityStateZip,Tax_Status,Improvements,PARCEL_SUB",
    "matsu": "P_ID,GENOWN,OWNER_1,NAME_2",
}
P = Transformer.from_crs(4326, 3338, always_xy=True).transform


def fetch(url, **kw):
    r = guarded(url + "/query", params=dict(f="json", **kw), timeout=55)
    r.raise_for_status()
    d = r.json()
    if (
        "error" in d
        or d.get("exceededTransferLimit")
        or d.get("properties", {}).get("exceededTransferLimit")
    ):
        raise ValueError("incomplete service result")
    return d


def identities(b, a):
    names = []
    addr = None
    if b == "anchorage":
        names = [a["Owner_Name"]]
        addr = address(*(a["Owner_" + k] for k in ("Address", "City", "State", "Zip")))
    if b == "kenai":
        names = [a["OWNER"]]
        addr = address(
            *(a["MAILING_" + k] for k in ("ADDRESS", "CITY", "STATE", "ZIP"))
        )
    if b == "fairbanks":
        names = [a["Owner" + str(j)] for j in (1, 2, 3)]
        m = re.fullmatch(
            r"(.+?),?\s+([A-Z]{2})\s+(\d{5}(?:-\d{4})?)",
            (a["CityStateZip"] or "").strip(),
        )
        if m:
            addr = address(a["Mailing_Address"], *m.groups())
    if b == "matsu":
        names = [a["OWNER_1"], a["NAME_2"]]
    clean = sorted(
        {
            n
            for v in names
            if (n := normalize(v))
            and n
            not in (
                "opt out",
                "not available",
                "suppressed",
                "confidential",
                "restricted",
            )
            and not re.search(r"\b(redacted|withheld|optout)\b", n)
        }
    )
    return tuple(clean), [(n, addr) for n in clean or [None]]


def connected(ids, graph):
    seen = {ids[0]}
    for _ in ids:
        seen.update(i for i in ids if graph[i] & seen)
    return len(seen) == len(ids)


def common(parts, blocks):
    return all(blocks[i] is not None and blocks[i] == blocks[parts[0]] for i in parts)


def screen(mapped, irs):
    return (
        "not a lead: resort or club land"
        if mapped["within_5m"] or mapped["inside"] or irs.startswith("match")
        else "unresolved"
    )


def ledger(b, ref, features):
    row = rows(b)[0]
    ids = row["parcel"].split(" + ")
    url = SOURCES[b]["url"]
    field = FIELDS[b].split(",")[0]
    prior = read("data/snowrecon_ak_blocks/" + b + "/report.json")
    seed = sh.union_all([shape(p) for p in row["parcels"]])
    box = dict(
        geometry=",".join(map(str, seed.buffer(0.0005).bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
    )
    keys = sorted(fetch(url, where="1=1", returnIdsOnly="true", **box)["objectIds"])
    props = {}
    geos = {}
    for j in range(0, len(keys), 100):
        batch = keys[j : j + 100]
        r = guarded(
            url + "/query",
            params=dict(
                f="geojson",
                objectIds=",".join(map(str, batch)),
                outFields=FIELDS[b],
                outSR=4326,
                returnGeometry="true",
                returnZ="false",
                returnM="false",
            ),
            timeout=80,
        )
        r.raise_for_status()
        fs = r.json()["features"]
        assert len(fs) == len(batch)
        for f in fs:
            a = f["properties"]
            k = str(a[field] or "")
            if not f["geometry"]:
                continue
            assert k, "Unkeyed geometry requires review before publication"
            p = sh.make_valid(sh.force_2d(shape(f["geometry"])))
            props[k] = a
            geos[k] = p if k not in geos else geos[k].union(p)
    assert set(ids) <= set(geos)
    proj = {i: transform(P, g) for i, g in geos.items()}
    contacts = {}
    labels = {}
    block = {}
    flags = {}
    for i in sorted(proj):
        hits = {}
        for k in ids:
            if i == k:
                continue
            p, q = proj[i], proj[k]
            dist = p.distance(q)
            if dist > 5:
                continue
            edge = p.boundary.intersection(q.boundary).length
            overlap = p.intersection(q).area
            hits[k] = dict(
                gap_m=dist,
                shared_m=edge,
                overlap_m2=overlap,
                type=(
                    "edge"
                    if edge > 0
                    else "overlap" if overlap > 0 else "corner" if dist == 0 else "gap"
                ),
            )
        if not hits and i not in ids:
            continue
        contacts[i] = hits
        a = props[i]
        token, pairs = identities(b, a)
        block[i] = labels.setdefault(token, len(labels) + 1) if token else None
        building = a.get(
            "Appraised_Building_Value",
            a.get("IMPROVEMENT_VALUE", a.get("Improvements")),
        )
        flags[i] = dict(
            block=block[i],
            land_class=prior["lots"].get(i, {}).get("status", "unverified"),
            irs_eo=match(pairs, ref) if ref else "not_checked (www.irs.gov)",
            building_positive=(
                building > 0 if isinstance(building, (float, int)) else None
            ),
            plat_present=bool(
                a.get("Plat_Number")
                or a.get("PLAT")
                or a.get("SUBNAME")
                or a.get("PARCEL_SUB")
            ),
            zoning_present=bool(a.get("Zoning_District")),
        )
    print(b, len(keys), len(contacts), [block[i] for i in ids], flush=True)
    mapped = measure({k: geos[k] for k in contacts}, features)
    for i, f in flags.items():
        f["openskimap"] = mapped[i]
        f["rule10"] = screen(mapped[i], f["irs_eo"])
    graph = {i: set() for i in contacts}
    for i, j in combinations(contacts, 2):
        if not common([i, j], block):
            continue
        p, q = proj[i], proj[j]
        if p.boundary.intersection(q.boundary).length or p.intersection(q).area:
            graph[i].add(j)
            graph[j].add(i)
    existing = {"+".join(sorted(x["parcels"])): x for x in prior["layouts"]}
    groups = {}
    for label in set(block[i] for i in ids) - {None}:
        pool = [i for i in block if block[i] == label]
        for count in range(1, min(5, len(pool)) + 1):
            for parts in combinations(pool, count):
                if not set(parts) & set(ids) or not connected(parts, graph):
                    continue
                key = "+".join(parts)
                old = existing.get(key)
                groups[key] = dict(
                    reason="no_R0_floor",
                    terrain=(
                        {
                            k: old[k]
                            for k in [
                                "return_m",
                                "dry_days",
                                "dem",
                                "cat_clear",
                                "return_clear",
                                "steep_max_run_m",
                                "pct_ge35",
                                "road_m",
                                "failed",
                            ]
                        }
                        if old
                        else None
                    ),
                )
    return dict(
        source=url,
        ids=ids,
        queried=len(keys),
        contacts=contacts,
        flags=flags,
        groups=groups,
        same_owner=common(ids, block) if b != "matsu" else None,
        status=(
            "snapshot_match_current_unverified"
            if b == "matsu"
            else (
                "same_owner"
                if common(ids, block)
                else (
                    "multi_owner_assemblage"
                    if all(block[i] for i in ids)
                    else "ownership_unverified"
                )
            )
        ),
    )


def run(ref, features):
    for b in BOROUGHS[:4]:
        try:
            save(D / (b + ".json"), ledger(b, ref, features))
        except requests.RequestException as exc:
            save(
                D / (b + ".json"),
                dict(
                    source=SOURCES[b]["url"],
                    status="pending_retry",
                    error=type(exc).__name__,
                ),
            )


if __name__ == "__main__":
    from aff64 import refresh

    run(*refresh())
