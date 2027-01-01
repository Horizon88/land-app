"""Every old reason survives next to the decision after replay, including repeats."""

from replay105 import *
from source102 import US


def travel_for(polys):
    data = access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [
            (
                "audit",
                [[i, None, None, sh.geometry.mapping(g)] for i, g in polys.items()],
            )
        ],
    )
    return {i: travel(data, i) for i in polys}


def screening():
    geo = geos()
    table = {}
    rows = []
    footprints = {}
    for b in cards:
        c = b["county"]
        depths = read(W / (c + ".depths"))
        for i, r in b["lots"].items():
            key = "ID|" + c + "|" + i
            table[key] = dict(
                **depths[i],
                parcel=r["parcel"],
                rule10=r["rule10"],
                built=r["built"],
                value=r["value"],
                travel=r["travel"]
            )
        for s in b["sites"]:
            parts = ["ID|" + c + "|" + str(i) for i in s["parts"]]
            trims = [
                k for k in parts if any(v["trim"] for v in table[k]["sources"].values())
            ]
            if s["status"] != "boundary review" and s["rule10"] != EXCLUDED:
                continue
            assert bool(trims) == (s["status"] == "boundary review")
            rows.append(
                dict(
                    pr=[669],
                    parts=parts,
                    old=s["status"],
                    rule10=s["rule10"],
                    new=EXCLUDED if s["rule10"] == EXCLUDED else "survey only",
                    over=trims,
                    travel=s["travel"],
                    reason=(
                        "Operating downhill land matches entity and full mailing tuple"
                        if s["rule10"] == EXCLUDED
                        else "Over 5 m on at least one source"
                    ),
                )
            )
    for k, t in targets().items():
        sources = read(W / (k + ".details"))
        flags = t.get("flags", {})
        for name in ["ut85", "ut88", "ut92", "ut94"]:
            a = read(Path("data") / name / "review.json")
            flags.update(
                a.get("flags", {}).get("checks", {}).get(k, {}).get("flags", {})
            )
        table[k] = dict(
            sources=sources,
            neighbours=len(t["neighbours"]),
            rule10=t.get("land", "unresolved"),
            built=flags.get("building", flags.get("built")),
            value=flags.get(
                "high", flags.get("high_assessed", flags.get("high_assessed_value"))
            ),
        )
        footprints[k] = transform(
            project(32611 if k.startswith("NV") else 32612, 4326), geo[k]
        )
    seen = {}
    for num, s, old, t in historical():
        parts = s["parts"]
        key = "+".join(parts)
        if key in seen:
            seen[key]["pr"].append(num)
            continue
        blocked = s["land"] == EXCLUDED
        code = 32611 if parts[0].startswith("NV") else 32612
        polys = [geo[k] for k in parts]
        ok, links = joined(polys)
        p = sh.union_all(polys)
        footprints[key] = transform(project(code, 4326), p)
        over = [
            k for k in parts if any(v["trim"] for v in table[k]["sources"].values())
        ]
        a = dict(
            pr=[num],
            parts=parts,
            old=old,
            over=over,
            rule10=EXCLUDED if blocked else "unresolved",
            links=links,
            basis=s.get("basis", s.get("identity")),
        )
        if blocked:
            a.update(new=EXCLUDED, reason="Existing Utah operating-land exclusion")
        elif over:
            a.update(new="survey only", reason="Over 5 m on at least one source")
        elif not ok:
            a.update(new="contact_only", reason="No shared edge in the common export")
        else:
            records = {k: dict(cuts=table[k]["sources"]) for k in parts}
            result = evaluate(transform(project(code, 5070), p), parts, records)
            a.update(
                new=result["status"],
                terrain=result,
                reason="Full connected footprint retained",
            )
        rows.append(a)
        seen[key] = a
    distances = travel_for(footprints)
    for k in footprints:
        if k in table:
            table[k]["travel"] = distances[k]
    for a in rows:
        if "travel" not in a:
            a["travel"] = distances["+".join(a["parts"])]
        a["candidate"] = False
    rows.sort(
        key=lambda r: (
            r["rule10"] == EXCLUDED,
            r["parts"][0].startswith("ID|Clearwater|"),
            r["new"] != "review",
            "terrain" not in r,
        )
    )
    pair = ["UT|Summit|CD-728", "UT|Summit|CD-729"]
    assert joined([geo[k] for k in pair])[0] and not any(
        v["area_m2"] for k in pair for v in table[k]["sources"].values()
    )
    out = dict(
        layouts=rows,
        lots=table,
        pair=dict(parts=pair, changed=False, rule10="unresolved", incomplete=24),
        claims=[],
        controls=json.loads(Path(".west/cal105").read_text().splitlines()[-1]),
    )
    safe(out)
    write(D / "diff.json", out)
    for s in ["ID", "NV", "UT"]:
        group = [r for r in rows if r["parts"][0].startswith(s)]
        print(
            s,
            len(group),
            Counter(r["old"] for r in group),
            Counter(r["new"] for r in group),
        )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        screening()
