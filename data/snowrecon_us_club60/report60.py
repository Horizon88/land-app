from screen60 import D, TRIO, SITES, read, pinned, PRIOR, O19, bon, b, t, IDS
from pathlib import Path
from collect import RANK

BASE = "4cbfce8d85e723f299c5677a0c2815206a5ef52c"
HAND = "6a3c31ba7ea9c62fbed4d247158d8de164fddbf4"
ALT = D.parent / "snowrecon_us_mt_o19_alt"
REJECT = "not a lead: resort or club land"
CARDS = Path("docs/snowrecon_us/club60.json")
TABS = {
    TRIO: "owner-blocks",
    RANK: "owner-blocks",
    bon.KEY: "west-us",
    b.SITES["OR"]: "warners-east-cascades",
    b.SITES["NV"]: "nevada",
    "MT-O19": "us",
}


def verdict(lot, cad, plat):
    hits = []
    todo = []
    if lot["irs_eo"].startswith("match"):
        hits.append("IRS EO " + lot["irs_eo"])
    elif not lot["irs_eo"].startswith("no_match"):
        todo.append("Complete owner and full mailing comparison against IRS EO")
    if cad.startswith("match"):
        hits.append("Cadastral " + cad)
    elif cad != "no_match":
        todo.append("Check against resort and club parcel identities")
    if lot["openskimap"]["inside"]:
        hits.append("Inside mapped operating footprint")
    if plat != "verified_clear":
        todo.append("Verify plat and built-out resort subdivision status")
    todo.extend(
        [
            "Verify developer, officer and parent affiliations",
            "Obtain official operating permit or club perimeter",
        ]
    )
    return dict(
        outcome=REJECT if hits else "unresolved",
        reasons=hits,
        remaining=[] if hits else todo,
    )


def build():
    d = read(D / "checks.json")
    cad = read(D.parent / "snowrecon_us_mt_cadastral/match.json")["lots"]
    mt = read(D.parent / "snowrecon_us_mt_subdiv/montana.json")["lots"]
    prior = pinned(PRIOR, "snowrecon_us_rank_mt55/madison")["lots"]
    lots = {}
    assert set(d["lots"]) == set(sum(IDS.values(), []))
    for i, r in d["lots"].items():
        c = cad.get(i, {}).get(
            "cadastral_affiliation", prior.get(i, {}).get("match", "not_checked")
        )
        plat = mt.get(i, {}).get("subdivision", "unverified")
        if i in O19["lots"]:
            c = O19["lots"][i]["rule10"]["cadastral_affiliation"]
        lots[i] = dict(cadastral=c, plat=plat, **verdict(r, c, plat))
    layouts = {}
    for k, ids in SITES.items():
        hits = [i for i in ids if lots[i]["outcome"] == REJECT]
        layouts[k] = dict(
            ids=ids, outcome=REJECT if hits else "unresolved", excluded_by=hits
        )
    layouts = dict(sorted(layouts.items(), key=lambda kv: kv[1]["outcome"] == REJECT))
    hand = pinned(HAND, "snowrecon_us_rank_mt59/handoff")
    assert (
        hand["candidate"] is None and hand["outcome"] == "no_no_overlap_layout_clears"
    )
    evidence = read(ALT / "evidence.json")
    assert evidence["layout"] == "+".join(SITES["MT-O19"])
    carry = dict(
        pin=HAND,
        prior=BASE,
        handoff=hand,
        layout=evidence["layout"],
        status="boundary_review",
        next_round="Retain triple for survey and revisit if a whole-lot alternative clears.",
        rule10=layouts["MT-O19"]["outcome"],
        flags=read(ALT / "rule10.json")["lots"],
        unverified_winter_m=read(ALT / "approach.json")["nearest_m"],
        approach="../snowrecon_us_mt_o19_alt/approach.json",
        evidence="../snowrecon_us_mt_o19_alt/evidence.json",
        **{
            k: evidence[k]
            for k in [
                "rule7",
                "owner_count",
                "owner_type",
                "GLO",
                "deeds",
                "recorder",
                "coverage",
                "winter",
                "rights",
                "sale",
                "date",
                "travel",
            ]
        },
    )
    t.save(D / "review.json", dict(lots=lots, layouts=layouts, carry=carry))
    cards = {}
    for k in TABS:
        row = layouts[k]
        ids = row["ids"]
        assert not row[
            "excluded_by"
        ], "a new hit needs an explicit land hold and sorting review"
        nearest = min(d["lots"][i]["openskimap"]["nearest_m"] for i in ids)
        count = sum(d["lots"][i]["irs_eo"].startswith("no_match") for i in ids)
        n = d["extracts"][d["lots"][ids[0]]["state"]]["selected"]
        who = {
            "MT-O19": "Alternate triple",
            TRIO: "Benchmark trio",
            RANK: "Base + East",
        }.get(k, "County review")
        text = f"{who} · Rule 10 unresolved · {count} of {len(ids)} lots had no match among {n} IRS organizations."
        if not count:
            text = f"{who} · Rule 10 unresolved · IRS comparison incomplete ({n} organizations)."
        if count < len(ids):
            text += f" Incomplete owner or mailing fields for {len(ids)-count}."
        cards[k] = [
            text,
            f"Nearest OpenSkiMap operating footprint · {nearest} m. No overlap. Official boundaries, plats and affiliations still need verification.",
        ]
    t.save(CARDS, cards)


if __name__ == "__main__":
    build()
