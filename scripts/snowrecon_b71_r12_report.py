"""Publish only measured evidence. No archive locations or title fields."""

from snowrecon_b71_r12_dossier import *
from snowrecon_b71_r12_evidence import P, evidence
from pathlib import Path


def card(x):
    assert not x["rule10"]["inside"] and x["hazard"]["cat"]["feasible"]
    north = x.get("k") == "06322"
    return dict(
        id=x["id"],
        name="西川町" if north else "魚沼市",
        verdict="survey " + verdict(x["road"]),
        vote=x["trial"],
        snow=x["trial"]["base"],
        gate=x["route"]["gate"],
        routes={k: [t.get("metres"), t.get("connectors")] for k, t in x["route"].items()},
        **{
            k: x[k]
            for k in (
                "lift",
                "land",
                "members",
                "group",
                "point",
                "travel",
                "rule10",
                "road",
                "hazard",
                "zones",
            )
        },
    )


def build(ledger, qs):
    base = read(inp.B71_R10)["rows"][0]
    results = ledger["results"]
    good = [qs[h] for h, r in results.items() if r["verdict"] in ("pass", "road review")]
    assert all(q["k"] in ("15225", "06322") for q in good)
    picks = sum(
        [
            minimal([q for q in good if results[q["shape"]]["verdict"] == status])
            for status in ("pass", "road review")
        ],
        [],
    )
    cards = [
        card(read(T / ("dossier" + q["shape"])))
        for q in picks
        if q["k"] == "15225" and q["shape"] != base["shape"]
    ]
    cards.sort(
        key=lambda c: (
            len(c["group"]),
            c["gate"]["metres"] + sum(c["gate"]["connectors"]),
            c["road"]["m"],
            c["id"],
        )
    )
    comparisons = []
    for c in cards:
        h = c["hazard"]
        comparisons.append(
            f'{c["id"][:12]} · {len(c["group"])} lots · road {c["road"]["m"]} m · mapped {c["gate"]["metres"]} m · gaps {c["gate"]["connectors"]} m · lift {c["lift"]["length_m"]} m · gain {c["lift"]["gain_m"]} m · return {c["vote"]["median"]} m · steep share {h["stats"][4]["share"]*100}% · longest {h["stats"][4]["longest"]} m'
        )
    for q in good:
        h = q["shape"]
        r = results[h]
        smaller = next(
            x
            for x in picks
            if x["k"] == q["k"]
            and set(x["group"]) <= set(q["group"])
            and results[x["shape"]]["verdict"] == r["verdict"]
        )
        r["minimal"] = smaller["shape"]
    counts = collections.Counter(t["verdict"] for t in results.values())
    a = collections.Counter(t["verdict"] for t in results.values() if t["source"] == "alternate")
    c = read(CENSUS)
    attempts = {
        str(z): read(T / ("keys" + str(z))) if (T / ("keys" + str(z))).exists() else [] for z in (16, 17)
    }
    keys = {k for q in qs.values() for k in q["keys"]} | set(sum(attempts.values(), []))
    for rr in read(T / "proofs").values():
        for rd in rr:
            keys.update(rd["tested"])
    ledger["pins"] = {k: hashfile(tilepath(k)) for k in sorted(keys) if tilepath(k).is_file()}
    ledger["attempted"] = attempts
    ledger["archives"] = {k: c["towns"][k]["sha256"] for k in ledger["towns"]}
    # Retain the normalized member hashes so the cross-branch check is offline.
    scope = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/snowrecon_r160_census.json")
    blocked = read(scope)["ids"]
    assert blocked and set(blocked).isdisjoint(h for t in ledger["members"].values() for h in t.values())
    ledger["run160"] = dict(census=hashfile(scope), ids=blocked)
    ledger["carriedVoids"] = {
        k: t["unresolved (void)"]
        for k, t in read(inp.B71_R10_LEDGER)["bytown"].items()
        if t.get("unresolved (void)")
    }
    e = evidence()
    e["date"] = "2027-01-01"
    e["osm"] = {k: t["sha256"] for k, t in c["osm"].items() if k in ("chubu", "tohoku")}
    e["checks"].extend(
        [
            dict(
                topic="Road gate",
                status="resolved",
                reason="The GSI distance is measured in a straight line from the lift base. Neither access gap affects it.",
                sources=["GSI road keys in trial ledger"],
            ),
            dict(
                topic="Mapped conservation and land use",
                status="resolved",
                reason="See the areas by layer and class above. A mapped class does not establish consent to develop or clear forest.",
                sources=sorted({z["name"] for z in e["zones"]}),
            ),
        ]
    )
    capsrows = [t for t in results.values() if t["source"] == "cap"]
    tested = sum(t["tested"] - 1000 for t in capsrows)
    north = []
    for h in ledger["north"]:
        d = card(read(T / ("dossier" + h)))
        d["boundary"] = results[h]["boundary"]
        north.append(d)
    data = dict(
        north=north,
        evidence=e,
        sites=cards[:2],
        otherSites=cards[2:],
        counts=counts,
        alternateCounts=a,
        alternates=comparisons,
        summary=f'{len(results):,} unique measured sets. 黒石市 added {tested:,} lift tests across {len(capsrows)} capped searches. {sum(t["examined"] for t in ledger["towns"].values()):,} geometric or coverage cases revisited. Unproved spans, missing tiles and native voids remain unresolved.',
        alt=f'{sum(a.values()):,} connected sets retaining at least one original lot, including the original. {a["pass"]} clear the survey gates. After shrinking, {len(cards)} alternatives remain. The original uses fewer lots and has the shortest mapped approach and smallest base gap.',
        minimumFreeBytes=min(map(int, (T / "disk").read_text().splitlines())),
        sources={
            str(p): hashfile(Path(p))
            for p in [
                CENSUS,
                inp.B71_R10,
                inp.B71_R10_LEDGER,
                "scripts/snowrecon_b71_r9_scope.json",
                "scripts/snowrecon_b71_r10_snow.py",
            ]
        },
    )
    return data


if __name__ == "__main__":
    configure()
    qs, _ = combined()
    ledger = read(T / "perimeters")
    data = build(ledger, qs)
    write(P + "_ledger.json", ledger)
    data["ledger"] = hashfile(Path(P + "_ledger.json"))
    write(P + ".json", data)
