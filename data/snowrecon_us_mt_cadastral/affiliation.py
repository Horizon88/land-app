"""Private DNRC attributes live only in this process."""

from collect import t, guarded, WORK, read, sh, ROWS, TRIO
from snowrecon_us34_follow import postal
from snowrecon_owner_blocks import normalize
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import re, time, datetime

D = Path(__file__).parent
PICKS = "25033610101010000 25033611101010000 25033614101010000".split()
PAIRS = read(D.parent / "snowrecon_us_rank_broadwater_park/handoff.json")
WEST = read(Path("docs/snowrecon_us/rank-w-mt-ut/handoff.json"))["MT-O79"]
sites = {
    TRIO: ROWS[TRIO]["lots"],
    **{k: v["lots"] for k, v in ROWS.items()},
    "W2-MT-06025623101010000": ["06025623101010000"],
    "MT-24AF4791F228FF97": ["43169520101010000"],
    "MT-924D30CBB728E855": ["43169532101010000"],
    "CW-MT-49025807301010000": ["49025807301010000"],
    **{r["published"]: r["layout"].split("+") for r in PAIRS},
    "MT-O79": [WEST["parent"]] + WEST["added_lots"],
    "control": PICKS,
}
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
            r = guarded(t.DNRC + "/query", params={"f": "json", **params}, timeout=50)
            if r.status_code in (401, 403):
                raise RuntimeError("access denied")
            data = r.json()
            if "error" not in data and not data.get("exceededTransferLimit"):
                return data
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


def run():
    ids = list(dict.fromkeys(i for group in sites.values() for i in group))
    candidates = {}
    for batch in [sites[TRIO], ids[3:]]:
        for f in query(
            where="PARCELID IN (" + ",".join(map(repr, batch)) + ")",
            outFields=fields,
            returnGeometry="false",
        )["features"]:
            a = f["attributes"]
            candidates[a["PARCELID"]] = identity(a)
    assert set(ids) == set(candidates)
    polys = list(map(sh.geometry.shape, read(WORK / "areas")))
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
        result = match(candidates[k], ref)
        lots[k] = dict(
            mapped_intersection=None if k in PICKS else k in inside,
            cadastral_affiliation=result,
            officer_parent="not_available (SOS 403)",
            edgar="endpoint_unavailable",
            outcome=(
                "not a lead: resort or club land"
                if k in inside or result.startswith("match")
                else "unresolved"
            ),
        )
    print(
        len(members), len(ref), [k for k in ids if lots[k]["outcome"] != "unresolved"]
    )
    t.save(
        D / "match.json",
        dict(
            date=str(datetime.date.today()),
            source=t.DNRC,
            osm=read(Path("docs/snowrecon_us/sweetgrass-rule10/review.json"))["osm"][
                "sha256"
            ],
            polygons=len(polys),
            eligible_parcels=len(members),
            reference_entities=len({a for a, b in ref if a}),
            reference_pairs=len(ref),
            empty_records=sum(not any(v) for i, v in members),
            missing_name=sum(not a for a, b in ref),
            missing_mail=sum(not b for a, b in ref),
            lots=lots,
            sites=sites,
        ),
    )


if __name__ == "__main__":
    run()
