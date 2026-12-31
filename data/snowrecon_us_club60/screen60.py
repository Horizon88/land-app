"""Keep identities in memory. Emit only anonymous screen results."""

import csv, io, re, requests, subprocess
from collections import defaultdict
from bs4 import BeautifulSoup
import hashlib, json, datetime
import shapely as sh
from collect import guarded, WORK
from affiliation import normalize
from maps import D, index, measure, BUFFER_M, fetch
from collect import read, t, TRIO
import affiliation as af
import snowrecon_rule10_us34 as b
import snowrecon_bonner2 as bon
from snowrecon_us34_follow import postal


DAY = datetime.date.today().isoformat()
IRS = "https://www.irs.gov/pub/irs-soi/eo_{}.csv"
SOURCES = {
    **{s: b.SOURCES[s] for s in b.IDS},
    "MT": t.DNRC,
    "ID": bon.w.URLS["ID-Bonner"],
}
O19 = read(D.parent / "snowrecon_us_mt_o19_alt/ring.json")
SITES = {
    **af.sites,
    **{b.SITES[s]: v for s, v in b.IDS.items()},
    bon.KEY: [bon.LOT],
    "MT-O19": list(O19["recorded_block"]["classes"]),
}
PRIOR = read(D.parent / "snowrecon_us_mt_o19_alt/rule10.json")["pin"]


def pinned(pin, path):
    return json.loads(
        subprocess.check_output(["git", "show", pin + ":data/" + path + ".json"])
    )


HIGHER = pinned(PRIOR, "snowrecon_us_rank_mt55/higher")
MT = list(
    dict.fromkeys(
        sum(af.sites.values(), [])
        + list(HIGHER["lots"])
        + [k for k, v in O19["ledger"].items() if v["block"] == "selected"]
    )
)
IDS = {"MT": MT, **b.IDS, "ID": [bon.LOT]}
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


def query(url, field, ids, fields, geo=True, extra=""):
    where = field + " IN (" + ",".join(map(repr, ids)) + ")" + extra
    r = guarded(
        url + "/query",
        params=dict(
            where=where,
            outFields=fields,
            returnGeometry=str(geo).lower(),
            outSR=4326,
            f="geojson" if geo else "json",
        ),
        timeout=60,
    )
    r.raise_for_status()
    d = r.json()
    assert not d.get("exceededTransferLimit") and not d.get("properties", {}).get(
        "exceededTransferLimit"
    )
    return d["features"]


def parcel(s, ids):
    field = {"MT": "PARCELID", "OR": "TAXLOT", "NV": "APN", "ID": "pin"}[s]
    fields = {"MT": af.fields, "ID": "pin,owner1,owner2"}.get(s, field)
    geo = {}
    owners = defaultdict(list)
    for f in query(
        SOURCES[s], field, ids, fields, extra=" AND County='Elko'" if s == "NV" else ""
    ):
        a = f["properties"]
        i = str(a[field])
        geo[i] = sh.make_valid(sh.force_2d(sh.geometry.shape(f["geometry"])))
        if s == "MT":
            owners[i].append(af.identity(a))
        if s == "ID":
            owners[i].extend(
                (normalize(a[k]), None) for k in ("owner1", "owner2") if a[k]
            )
    assert set(geo) == set(ids)
    if s == "OR":
        for f in query(
            SOURCES[s][:-1] + "4",
            "MAP_TAXLOT",
            ids,
            "MAP_TAXLOT,OWNER,M_ADDRESS,M_CITY,M_STATE,M_ZIP",
            False,
        ):
            a = f["attributes"]
            owners[a["MAP_TAXLOT"]].append(
                (
                    normalize(a["OWNER"]),
                    address(
                        *(a[k] for k in ("M_ADDRESS", "M_CITY", "M_STATE", "M_ZIP"))
                    ),
                )
            )
        assert len(owners[ids[0]]) == 2
    if s == "NV":
        for i in ids:
            try:
                r = guarded(b.ELKO + i, timeout=45)
                r.raise_for_status()
                p = BeautifulSoup(r.content, "html.parser").select_one(".ownership div")
                if not p:
                    continue
                lines = list(p.stripped_strings)
                m = re.fullmatch(r"(.+?),\s*([A-Z]{2})\s+(\d{5}(?:-\d{4})?)", lines[-1])
                addr = (
                    address(lines[-2], *m.groups()) if m and len(lines) >= 3 else None
                )
                owners[i].append((normalize(lines[0]), addr))
                if any("%" in v for v in lines[:-2]):
                    owners[i].append((None, None))
            except requests.RequestException:
                continue
    return geo, owners


def run(data):
    stats, names, features = data
    report = dict(
        date=DAY,
        county_mail={"OR": SOURCES["OR"][:-1] + "4", "NV": b.ELKO},
        selection=SELECT,
        extracts={},
        maps=stats,
        buffer_m=BUFFER_M,
        sources=SOURCES,
        layer="openskimap_operating_footprint (not a permit boundary)",
        lots={},
    )
    for s, ids in IDS.items():
        ref = eo(s, names, report["extracts"])
        print(s, report["extracts"][s], flush=True)
        for batch in [af.sites[TRIO], ids[3:]] if s == "MT" else [ids]:
            geo, owners = parcel(s, batch)
            checks = measure(geo, features)
            for i in batch:
                report["lots"][i] = dict(
                    state=s,
                    irs_eo=(
                        match(owners[i], ref) if ref else "not_checked (www.irs.gov)"
                    ),
                    openskimap=checks[i],
                )
            t.save(WORK / "results", report)
            print(s, len(batch), flush=True)
    t.save(D / "checks.json", report)


if __name__ == "__main__":
    fetch()
    run(index())
