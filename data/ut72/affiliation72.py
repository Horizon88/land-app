"""Compare public assessor records in memory only. Persist anonymous findings."""

from joins72 import OUT, PAIRS, read, save, ThreadPoolExecutor
from records import web, u, dd, ut, retrieve, patch, status, re
from snowrecon_owner_blocks import normalize

TERMS = (
    *web.TERMS,
    "Vail Resorts",
    "Alterra Mountain",
    "Boyne Resorts",
    "Powdr",
    "Deer Valley",
    "Park City Mountain",
    "Snowbird",
    "Alta Ski",
    "Brighton Resort",
    "Solitude Mountain",
    "Sundance Mountain",
    "Brian Head",
    "Eagle Point",
    "Beaver Mountain",
    "Cherry Peak",
    "Woodward Park City",
    "Ski Resort",
    "Ski Club",
    "Mountain Club",
    "Ski Area",
    "Ski Holdings",
    "Mountain Development",
    "Extell",
    "Wasatch Peaks Ranch",
)


def terms(text):
    return any(
        " " + normalize(t) + " " in " " + (normalize(text) or "") + " " for t in TERMS
    )


def check():
    root = PAIRS["Cache"].split("|")[1].split("+")
    adj = read(OUT / "contacts.json")["Cache"]
    keys = sorted(
        root + [r["parcel"] for r in adj if r["private"] and r["county"] == "Cache"]
    )
    weber = [r["parcel"] for r in adj if r["private"] and r["county"] == "Weber"]
    fields = "tax_id,owner_name,owner_address1,owner_address2,owner_city_state_zip,zone_primary_description,zone_secondary_description,conservation_easement_entry,building_sqr_feet,building_market_value"
    q = retrieve(
        dd.SOURCES["Cache"],
        f="json",
        where="tax_id IN ("
        + ",".join(map(repr, keys + [s.replace("-", "") for s in keys]))
        + ")",
        returnGeometry="false",
        outFields=fields,
    ).json()
    assert not q.get("exceededTransferLimit")
    data = {
        a["tax_id"].replace("-", ""): a
        for a in (r["attributes"] for r in q["features"])
    }
    names = {}
    mail = {}
    flags = {}
    for s in keys:
        a = data.get(s.replace("-", ""), {})
        names[s] = normalize(a.get("owner_name"))
        addr = " ".join(
            a.get(f) or ""
            for f in ("owner_address1", "owner_address2", "owner_city_state_zip")
        )
        mail[s] = (
            ut.postal(addr)
            if a.get("owner_address1") and a.get("owner_city_state_zip")
            else None
        )
        zone = " ".join(
            a.get(f) or ""
            for f in ("zone_primary_description", "zone_secondary_description")
        )
        flags[s] = dict(
            zone_available=bool(zone.strip()),
            zone_trigger=terms(zone),
            easement_entry=bool(a.get("conservation_easement_entry")) if a else None,
            building_positive=(
                any(
                    (a.get(f) or 0) > 0
                    for f in ("building_sqr_feet", "building_market_value")
                )
                if a
                else None
            ),
        )

    def identity(pid):
        soup = web.page("ownership-info", id=pid)
        return (
            normalize(web.field(soup, "Owner")),
            ut.postal(web.field(soup, "Mailing") or "") or None,
        )

    with patch.object(web, "get", retrieve), patch.object(
        u, "get", retrieve
    ), ThreadPoolExecutor(5) as pool:
        ids = sorted(set.union(*pool.map(web.controls, web.TERMS)))
        refs = list(pool.map(identity, ids))
        assert len(refs) >= 77 and all(all(v) for v in refs)
        for pid in weber:
            names[pid], mail[pid] = identity(pid)
            flags[pid] = {}
        irs = [(a, " ".join(b) if b else None) for a, b in ut.entities()]
    labels = u.blocks(keys + weber, names)
    for s in keys + weber:
        pair = (names[s], mail[s])
        flags[s].update(
            labels[s],
            mail_available=bool(mail[s]),
            operator_trigger=terms(names[s]),
            reference=ut.comparison(pair, refs),
            irs=ut.comparison(pair, irs),
            shared_mail=bool(mail[s] and mail[s] == mail[root[0]]),
        )
    save(
        OUT / "affiliation.json",
        dict(
            controls=len(ids),
            exempt_records=len(irs),
            source=dd.SOURCES["Cache"],
            lots=flags,
        ),
    )
    print(
        [
            (s, a["block"], a["shared_mail"], a["mail_available"])
            for s, a in flags.items()
        ]
    )


if __name__ == "__main__":
    check()
