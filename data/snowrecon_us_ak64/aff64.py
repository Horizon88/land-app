"""Exact IRS comparison from #505. Alaska state extract only."""

from foot64 import fetch, index, measure, BUFFER_M, normalize, guarded, WORK, hashlib
from floor64 import D, read, save, rows, BOROUGHS
from collections import defaultdict
from snowrecon_us34_follow import postal
import csv, io, re, requests, datetime
from shapely.geometry import shape

DAY = datetime.date.today().isoformat()
IRS = "https://www.irs.gov/pub/irs-soi/eo_{}.csv"
SELECT = "SUBSECTION 07 or NTEE N68 winter sports or normalized NAME equal to operating OpenSkiMap area or operator. ICO and agent alone never qualify."


def address(line, city, state, z):
    z = str(z or "").strip()
    if all(normalize(x) for x in (line, city, state)) and re.fullmatch(
        r"\d{5}(?:-?\d{4})?", z
    ):
        return postal(line.replace("#", " UNIT ")), postal(city), postal(state), z[:5]


def reference(rows, names):
    entities = set()
    mail = defaultdict(set)
    count = 0
    for row in rows:
        name = normalize(row["NAME"])
        if (
            row["SUBSECTION"].zfill(2) != "07"
            and not row["NTEE_CD"].startswith("N68")
            and name not in names
        ):
            continue
        count += 1
        if name:
            entities.add(name)
        addr = address(*(row[k] for k in ["STREET", "CITY", "STATE", "ZIP"]))
        if addr:
            # A care-of identity is corroborating only at the identical full mailing tuple.
            mail[addr].add(normalize(row.get("ICO")))
    return entities, mail, count


def match(owners, ref):
    entities, mail, count = ref
    if any(name and name in entities for name, _ in owners):
        return "match (exact name)"
    if any(name and addr and name in mail.get(addr, ()) for name, addr in owners):
        return "match (full mailing tuple and care-of)"
    if any(addr and addr in mail for _, addr in owners):
        return "match (full mailing tuple)"
    if not owners or not all(n and a for n, a in owners):
        return "owner_fields_missing"
    return f"no_match ({count} orgs compared)"


def eo(state, names, meta):
    url = IRS.format(state.lower())
    info = meta[state] = dict(url=url, date=DAY)
    try:
        r = guarded(url, timeout=75)
        info.update(
            http=r.status_code,
            bytes=len(r.content),
            sha256=hashlib.sha256(r.content).hexdigest(),
        )
        r.raise_for_status()
        ref = reference(csv.DictReader(io.StringIO(r.content.decode("latin1"))), names)
        assert ref[2] > 0
        info["selected"] = ref[2]
        return ref
    except requests.RequestException as exc:
        info["error"] = type(exc).__name__


def refresh():
    assert all(
        r["status"] == "no_R0_floor" for r in read(D / "floors.json")["sites"].values()
    )
    fetch()
    stats, names, features = index()
    meta = {}
    ref = eo("AK", names, meta)
    geo = {
        i: shape(p)
        for b in ["anchorage", "kenai", "fairbanks", "matsu"]
        for row in rows(b)[:1]
        for i, p in zip(row["parcel"].split(" + "), row["parcels"])
    }
    sites = measure(geo, features)
    save(
        D / "footprints.json",
        dict(
            date=DAY,
            stats=stats,
            buffer_m=BUFFER_M,
            extract=meta,
            selection=SELECT,
            sites=sites,
        ),
    )
    return ref, features
