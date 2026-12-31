"""Reconcile the pair with the ranked single without changing the scoring inputs."""
from pathlib import Path
from unittest.mock import patch
import sys

import snowrecon_top5_dd as prev
from snowrecon_top5_dd import top, h, d, t, read

OUT = prev.OUT.parent / "top5-pair"
RANK = read(OUT / "top5.json")
SHA = RANK["sha"]
SINGLE = prev.ROWS[2]["id"]
PAIR = RANK["pair"]["id"]
LOTS = PAIR.split("-")[2:]
ROW = dict(prev.ROWS[2], id=PAIR, lots=LOTS)
EXTRA = RANK["sites"][-1]
assert EXTRA["id"] == "MT-24AF4791F228FF97"
assert LOTS == ["1710000000101", "1710000000103"]


def collect(root):
    for sub in ("queries", "roads"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    with patch.object(prev, "ROWS", [dict(ROW)]):
        for step in (prev.collect, prev.chains, prev.title_maps, prev.travel):
            h.guard()
            step(root)


def reuse(lot, old, current):
    # Only carry the matching instrument search forward, never a site's geometry.
    if lot not in old or any(old[lot][k] != current[lot][k]
                             for k in old[lot] if k != "state_search"):
        raise ValueError("parcel or source mismatch")
    return old[lot]


def evidence(root):
    source = top.pinned(SHA, "data/snowrecon_us_or3_pair/results.json")
    assert source["best"].split("+") == LOTS and source["same_owner"]
    lots = {k: source["lots"][k] for k in LOTS}
    assert all(l["same_owner"] and l["block_id"] == source["block_id"] for l in lots.values())
    terrain = source["layouts"][source["best"]]["terrain"]
    old = read(prev.OUT / (SINGLE + ".json"))
    title = read(root / (PAIR + ".title"))
    facts = prev.exact(LOTS, title["lots"])
    facts[LOTS[1]] = reuse(LOTS[1], old["lots"], facts)
    facts[LOTS[0]]["state_search"] = facts[LOTS[1]]["state_search"]
    online = read(prev.OUT / "sources.json")["attempts"]
    county = "https://www.deschutes.org/road/page/snow-and-ice"
    clerk = "https://recordings.deschutes.org/"
    a = prev.approach(root, ROW)
    a["network"].append(county)
    a["county"] = online[county] + " · pending_retry (www.deschutes.org)"
    a["corridor"] = [s["line"] for s in read(root / "roads" / (PAIR + ".path"))["segments"]]
    sale_doc = read(top.DD / (PAIR + ".title.json"))
    prev.exact(LOTS, [l["lot"] for l in sale_doc["title_history"]["lots"]])
    sale = sale_doc["listing_match"]
    assert sale["radius_m"] == 250 and sale["listed_count"] == 0
    external = prev.external()[SINGLE]
    urls = [external["lots"][l]["assessor"]["url"] for l in LOTS]
    owner = dict(owner_type=source["owner_class"], owners_count=1, same_owner=True,
                 sources=urls, checked=source["checked"], revision=SHA)
    checks = d.checks(owner, title, a, sale, title["coverage"])
    checks["deed and exchange limits"]["sources"].append(clerk)
    checks["sale status"]["sources"] = ["https://github.com/Horizon88/land-app/blob/"+SHA+"/"+sale["sources"]]
    trip = read(root / "trip")[PAIR]
    assert trip["travel_km"] == top.travel(top.pinned(SHA,"docs/snowrecon_access.json"), PAIR)
    return dict(**title, **trip, access=a, sale=sale, checks=checks, owner=owner,
                terrain=terrain, contacts=lots, clerk="not_checked (disclaimer)",
                rule10=dict(status=external["land_status"], revision=prev.C,
                            source="docs/snowrecon_us/rule10-us34/cards.js", lots=LOTS))


QUESTIONS = {
    "legal access": ("Road office", "Which segments are accepted public roads? Provide the adoption map, widths, maintenance boundaries, abandonment records, permits, gates, private sections and responsible agencies."),
    "winter road": ("Road office", "Where is the last plowed point? Please mark it on the route and give the operator, priority, schedule, seasonal closures, vehicle limits and reopening criteria."),
    "deed and exchange limits": ("Recorder", "Which deeds, patents, exchanges, reservations and amendments govern these lots? Please provide recording numbers, dates, legal descriptions and restrictions on commercial recreation."),
    "conservation easements": ("Recorder", "Please provide recorded conservation and access easements, releases, exhibits, ingress rights, gate agreements and approvals required for roads, structures or ski lifts."),
    "subsurface": ("Recorder", "Which recorded mineral severances, leases, surface entry and water or ditch reservations remain effective?"),
    "owner type": ("Assessor", "Please confirm the recorded ownership category and number of distinct accounts, common control if recorded, parcel splits, improvements, use class and current assessed totals. Omit all personal details."),
    "sale status": ("Listing desk or broker", "Are these lots available together or separately? Please share public listing references, active or expired dates, asking terms, included rights and any restrictions on transfer."),
}
DETAIL = {
    "Sweet Grass": "Locate South Crazy exchange patent SER-25-2022-0004, the recreation cabin exception and the reported 1.03-acre reservation separately from the historic or cultural easement. Check route C000045A via C049011A, dispatch feature 388, maintenance class and the unresolved final 749 m into section 8.",
    "Bonner": "Please distinguish public travel rights from timber access and seasonal gates.",
    "Deschutes": "Check the acquisition and historic sale intersections and the high assessment on 1710000000101. Identify commercial recreation rights and the route authority for both the single and paired approaches.",
    "Elko": "Check the federal acquisition on 7070007, the mapped footprint and whether the two distinct assessment records cover a common block.",
    "Gallatin": "The mapped road is 294.13326781273156 m away. The shortest straight connection crosses 06025624201010000. In the access and winter responses below, include any recorded route or USFS grant across this parcel, its alignment, commercial use terms and winter limits. The two same-owner corner contacts do not establish access. [Contact audit](../gallatin-w2/audit.json)",
    "Broadwater": "Confirm grant terms and the 10991.91706887633 m approach before published winter service on MDT C000014E.",
}


def merge_requests(requests):
    merged = {}
    for item, question, source in requests:
        key = (item, " ".join(question.split()).casefold())
        merged.setdefault(key, dict(item=item, question=question, replaces=[]))
        if source not in merged[key]["replaces"]:
            merged[key]["replaces"].append(source)
    return list(merged.values())


def packet(r, pair):
    county, k = r["county"], r["id"]
    name = prev.packet(r)
    road = Path("docs/snowrecon_records_requests") / name
    extra = k == EXTRA["id"]
    prior = road.read_text() if extra else prev.draft(name)
    assert "unsent" in prior.lower() and all(l in prior for l in r["lots"])
    targets = {k:r["lots"]}
    if k == SINGLE:
        targets[PAIR] = LOTS
    lines = [f"# {county} County · draft only · unsent", "",
             "Route each row only to its listed office. Quote fees before processing. Omit personal details. No broker contact verified.", "",
             DETAIL[county], "", "## Site and parcel references", ""]
    for i, (site, lots) in enumerate(targets.items(),1):
        ref = "pair.json" if site == PAIR else "../top5-dd/"+site+".json"
        if extra:
            ref = "../../../data/snowrecon_us_due_diligence/"+site+".json"
        lines.append(f"- S{i} · [{site}]({ref}) · {' + '.join(lots)}")
        if not extra:
            a = (pair if site == PAIR else read(prev.OUT/(site+".json")))["access"]
            lines.append(f"  Road approach {a['total_m']} m, winter service unknown on {a['unknown_m']} m.")
    if road.exists():
        lines += ["", f"[Earlier route intervals and map references](../../snowrecon_records_requests/{name}) · use only the listed sites. Do not send the earlier draft."]
    # Retain the approach references in earlier county addenda without repeating the questions.
    for folder, rev in ((h.OUT, "#433"), (d.OUT, "#440")):
        for key in read(folder/"county-index.json").get(name, []):
            additional = read(folder/(key+".json"))
            ids = additional["comparison"]["lots"]
            lines.append(f"- Prior road annex {rev} · [{key}](../{folder.name}/{key}.json) · {' + '.join(ids)}. Include these intervals only in the two road questions.")
    if county=="Sweet Grass":
        lines.append("- [Prior recorder scope](../../snowrecon_records_requests/sweet_grass_recorder.md) · retain sections 5, 7, 8, 9 and 17 in the instrument search.")
    lines += ["", "## Cross-reference", "", "| Office | Site and lots above | Open item | Question | Replaces |", "|---|---|---|---|---|"]
    if county=="Bonner":
        lines.insert(lines.index("## Cross-reference"),"[Parcel review and boundary measurements](../bonner2/review.json) · [Manual checks](../bonner2/README.md)\n")
    requests = []
    for item, (office, question) in QUESTIONS.items():
        if county=="Bonner":
            question += {
                "legal access":" Distinguish timber-only rights from access for paying visitors.",
                "winter road":" Identify which county-maintained sections receive snow service and where the route leaves that network.",
                "deed and exchange limits":" Reconcile the Idaho endowment and acquisition-deed strips along the southwest edge with the survey and any state or Panhandle forest exchange.",
                "conservation easements":" Include any private land-trust filings and the recorded plat or planned-unit conditions if applicable.",
                "owner type":" Provide class only for any recorded resort, club or development affiliation and identify the office holding the current private-base and permit maps.",
            }.get(item,"")
        origins = []
        if item in ("legal access","winter road"):
            if road.exists():
                origins.append(name)
            for folder, rev in ((h.OUT, "#433"), (d.OUT, "#440")):
                if name in read(folder/"county-index.json"):
                    origins.append(rev+" road annex")
            if not extra:
                origins.append("#454 ranked clarification")
            if k == SINGLE:
                origins.append("pair clarification")
        if county=="Sweet Grass" and office=="Recorder":
            origins.append("sweet_grass_recorder.md")
        for origin in origins or ["new"]:
            requests.append((item,question,origin))
    for row in merge_requests(requests):
        item = row["item"]
        lines.append(" | ".join(["| "+QUESTIONS[item][0], "S1 and S2" if k==SINGLE else "S1",item,row["question"],", ".join(row["replaces"])+" |"]))
    return "\n".join(lines)+"\n"


def add_gallatin(cards):
    import snowrecon_gallatin_w2 as w2

    card = cards[w2.SITE]
    card["lines"].extend(w2.lines(read(w2.OUT / "audit.json")))
    card["contacts"] = "snowrecon_us/gallatin-w2/audit.json"


def bonner_card(card):
    report=read(OUT.parent/"bonner2"/"review.json")
    checks=report["rule7"]
    resort=report["rule10"]
    flags=resort["flags"]
    strip=checks["title"]["state_boundary"]
    assert resort["outcome"]=="unresolved" and flags["built_on"]=="none" and flags["high_assessed_value"] is False
    card["lines"]=[
        report["lot"]+" · 8 adjoining lots, none with the same recorded owner.",
        "Rule 10 · unresolved. Verify operator affiliation, permit limits and planned-unit status.",
        f"Nearest mapped ski area {resort['nearest_mapped']['distance_m']/1000:.3f} km away. No recorded subdivision hit.",
        f"One timber or resource company · no Microsoft footprint · ${flags['value']:,} assessed, {flags['ratio']}× class median per hectare.",
        f"Endowment edge {strip['trust']['max_depth_m']} m deep ({strip['trust']['area_m2']} m²). Acquisition deed edge {strip['deeds']['max_depth_m']} m ({strip['deeds']['area_m2']} m²). Exclude strips. Deed and exchange terms unknown.",
        "Easements · 0% on NCED and PAD-US. No verified statewide layer.",
        f"Legal access and plowing unknown on the {checks['winter']['total_m']} m approach. County maintenance does not establish winter service.",
        "Sale unknown · no listing match within 250 m in the 31 Dec 2026 screen.",
        card["lines"][-1],
    ]
    card["evidence"]="snowrecon_us/bonner2/review.json"


def publish(root):
    pair = evidence(root)
    t.save(OUT/"pair.json",pair)
    cards = read(prev.OUT/"cards.json")
    cards[SINGLE]["lines"][1] = cards[SINGLE]["lines"][1].replace("Common ownership pending separate review.","DIAL confirms a single entity for the pair. Its separate comparison ranks 23rd.")
    cards[SINGLE]["lines"][2] = "Recorded class · entity. Same recorded entity as 1710000000101. Resort affiliation unresolved."
    a = pair["access"]
    m = pair["terrain"]
    km = pair["travel_km"]
    review = prev.external()[SINGLE]["lots"][LOTS[0]]["flags"]
    assert review["assessment_review"] and review["built_on"]=="none"
    cards[PAIR] = dict(rank=None, external=cards[SINGLE]["external"],lines=[
        " + ".join(LOTS),
        "One recorded entity · DIAL. Resort screen · "+pair["rule10"]["status"]+".",
        f"Nine-lot review · {LOTS[0]} · ${review['value']:,} assessed · {review['assessment_review']}. No building mapped.",
        f"Above floor {m['vertical_m']} m · return {m['return_m']} m · {m['days']} days · road gap {m['road_m']} m.",
        f"Over 35° on {m['steep_pct']}% · longest run {m['steep_max_run_m']} m. Cat and descent avoid it. Higher steep terrain within 100 m of the return needs avalanche review.",
        "0% mapped in NCED and PAD-US. Statewide coverage unverified. Federal acquisition and sale intersections require recorder review. Deed and mineral rights unknown.",
        f"Mapped approach {a['total_m']} m · legal and winter access unknown. Sale unknown · no listing within 250 m in the {pair['sale']['checked_on']} snapshot.",
        f"Straight-line km · airstrip {km['strip']} · public {km['public']} · airline {km['airline']} · major {km['major']} · town {km['town']} · 50k+ {km['city50k']} · 100k+ {km['city100k']}."
    ])
    cards[EXTRA["id"]] = dict(rank=None,lines=[read(prev.OUT.parent/"access-rights.json")[EXTRA["id"]], "Grant terms, deed restrictions and sale status unknown."])
    for r in prev.ROWS+[dict(EXTRA,county="Broadwater")]:
        path = r["county"].lower().replace(" ","_")+".md"
        (OUT/path).write_text(packet(r,pair))
        cards[r["id"]]["packet"] = path
    cards[PAIR]["packet"] = cards[SINGLE]["packet"]
    for row in prev.ROWS+[ROW,EXTRA]:
        k=row["id"]
        card=cards[k]
        card["tab"]=row["tab"]
        card["heading"]="US #"+str(row["rank"])
        card["evidence"]="snowrecon_us/top5-dd/"+k+".json"
        if k==PAIR:
            card["heading"]=f"Pair scenario · US #{RANK['pair']['rank']} · {RANK['pair']['score']} points"
            card["evidence"]="snowrecon_us/top5-pair/pair.json"
        if k==EXTRA["id"]:
            card["heading"]="Pair scenario · US #5"
            card["evidence"]="snowrecon_us/broadwater/audit.json"
    add_gallatin(cards)
    bonner_card(cards[prev.ROWS[1]["id"]])
    t.save(OUT/"cards.json",cards)


if __name__=="__main__":
    root=Path(sys.argv[1])
    if "--cached" not in sys.argv:
        collect(root)
    publish(root)
