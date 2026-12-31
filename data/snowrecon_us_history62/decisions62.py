"""Rule 10 evidence only. Treat a service failure as missing history."""

from scope62 import (
    D,
    BASE,
    DAY,
    TRIO,
    RANK,
    BW,
    SWEET,
    IDS,
    SITES,
    RANKS,
    PICKS,
    Path,
    read,
    t,
)
from screen60 import match
from affiliation import match as cadastral_match
from report60 import REJECT

CARD = Path("docs/snowrecon_us/history62.json")
PAGE = "https://svc.mt.gov/msl/cadastral/?page=PropertyDetails&geocode={geocode}"


def compare_history(transfers, cadastral, clubs):
    """In-memory input includes current at index 0 and all prior interests per transfer."""
    if not transfers or not cadastral or not clubs:
        return "not_available"
    seen = set()
    incomplete = False
    for index, group in enumerate(transfers):
        if not group:
            incomplete = True
        for identity in group:
            seen.add(identity)
            for label, result in [
                ("cadastral", cadastral_match(identity, cadastral)),
                ("IRS EO", match([identity], clubs)),
            ]:
                if result.startswith("match"):
                    return f"match ({label}, {result[7:-1]}, transfer index {index})"
            incomplete |= not all(identity)
    if incomplete:
        return "not_available"
    return f"no_match ({len(seen)} owners, {len(transfers)-1} transfers compared)"


def decision(lots):
    hits = []
    for k, r in lots.items():
        if r["openskimap"]["inside"]:
            hits.append("operating footprint")
        for key in ("irs_eo", "cadastral", "ownership_history"):
            if r[key].startswith("match"):
                hits.append(key)
    distance = min(r["openskimap"]["nearest_m"] for r in lots.values())
    remaining = (
        []
        if hits
        else [
            f"boundary: no official permit polygon; nearest operating footprint {distance} m",
            "confirm recorded plats",
            "verify officers, developers and parent relationships",
        ]
    )
    if not hits and any(
        r["ownership_history"] == "not_available" for r in lots.values()
    ):
        remaining.append("review prior transfers")
    return dict(
        ids=list(lots),
        nearest_m=distance,
        outcome=REJECT if hits else "unresolved",
        hits=sorted(set(hits)),
        remaining=remaining,
    )


def build():
    prior = read(D.parent / "snowrecon_us_club60/review.json")["lots"]
    current = read(D / "ranked.json")["lots"]
    survey = read(D / "survey.json")["lots"]
    assert set(survey) == set(IDS)
    assert all(
        r["cadastral_cos_subdivision"] is None for r in survey.values()
    ), "Review shared instruments and built share before proceeding"
    lots = {
        k: dict(
            **current[k],
            cadastral=prior[k]["cadastral"],
            ownership_history="not_available",
        )
        for k in IDS + PICKS
    }
    layouts = {
        k: decision({i: lots[i] for i in group})
        for k, group in {**SITES, "control": PICKS}.items()
    }
    layouts = dict(sorted(layouts.items(), key=lambda row: row[1]["outcome"] == REJECT))
    gaps = read(D / "fields.json")
    t.save(
        D / "review.json",
        dict(
            date=DAY,
            prior=BASE,
            property_card="not_script_reachable (svc.mt.gov ERR_CONNECTION_TIMED_OUT before app load)",
            page=PAGE,
            history_endpoint=None,
            unresolved_fields=gaps,
            lots=lots,
            layouts=layouts,
        ),
    )
    cards = {}
    for k, ids in SITES.items():
        r = layouts[k]
        assert r["outcome"] == "unresolved" and all(
            lots[i]["cadastral"] == "no_match"
            and lots[i]["irs_eo"].startswith("no_match")
            for i in ids
        )
        text = "DNRC lists no survey certificate or subdivision. Confirm the recorded plat. "
        built = [i for i in ids if survey[i]["building"] == "positive"]
        text += (
            ("Built-on flag · positive building value on " + ", ".join(built) + ".")
            if built
            else "Reported building value is zero."
        )
        lines = [
            text,
            "Ownership history unavailable · Montana property card timed out. Verify prior transfers, officers and parent companies.",
        ]
        if k not in (TRIO, RANK):
            lines.insert(
                0,
                f"Rule 10 unresolved · no current match against mapped parcel records or 218 IRS organizations. Nearest OpenSkiMap operating footprint {r['nearest_m']} m away. Official permit boundary unknown.",
            )
        cards[k] = lines
    t.save(CARD, cards)
    labels = [
        "Sweet Grass benchmark",
        "Base + East (rank 1)",
        *[f"Rank {n}" for n in range(5, 10)],
        "Rank 6 chosen pair",
    ]
    distances = "\n".join(
        f"   - {label} · {layouts[k]['nearest_m']} m" for label, k in zip(labels, SITES)
    )
    (D / "edmund.md").write_text(
        f"""# One decision request · draft only · unsent

Return decisions and match classes only. Omit names, addresses, registry and transfer references.

1. May a mapped operating footprint at least 5 km away, with no current IRS or cadastral match, satisfy only the official boundary check? No waiver has been applied. Ownership history and corporate checks remain separate.

{distances}

2. May a future SEC request declare a contact in its User-Agent for parent-company checks? No request was made in this round.
3. Please check 7070007, 7080091, 7080092 and 7080117 in the [public Nevada business search](https://esos.nv.gov/EntitySearch/OnlineEntitySearch) once per distinct entity. Bulk access is paid. Confirm each interest on 7080091 separately.
4. Can you check officers and parents for the [Montana candidates](review.json) through Montana SOS? The service previously returned HTTP 403. A shared agent alone is insufficient.
5. Please review the public property cards for {', '.join(SWEET)}. Check current and prior entities against resort, club and developer references. Return only exact name match, complete mailing match, no match or unavailable for each parcel.
"""
    )


if __name__ == "__main__":
    build()
