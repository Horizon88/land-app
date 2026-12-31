"""Generate only supplemental evidence and consolidated, unsent requests."""

from affiliation import D, PAIRS, read, Path, t, sites
import re

docs = Path("docs/snowrecon_us")
m = read(D / "match.json")
checks = read(D / "checks.json")
access = read(D / "access.json")
recorders = read(D.parent / "snowrecon_us_sale_title/recorders.json")
counties = {"04": "Missoula", "06": "Gallatin", "43": "Broadwater", "49": "Park"}


def county(i):
    return counties[i[:2]]


for i, r in checks.items():
    r["rule10"] = m["lots"][i]["outcome"]
    r["recorder"] = recorders[county(i)]
t.save(D / "checks.json", checks)
cards = {}


def line(ids):
    results = [m["lots"][i] for i in ids]
    if any(r["outcome"].startswith("not a lead") for r in results):
        return "Not a lead: resort or club land · cadastral or boundary match."
    assert all(r["cadastral_affiliation"] == "no_match" for r in results)
    return f"Rule 10 unresolved · Montana cadastral {m['date']} · no name or full mailing match for {len(ids)} of {len(ids)} lots against {m['reference_entities']:,} reference entities. Officer, parent, subdivision and official boundary review still required."


for site, ids in sites.items():
    if site != "control":
        cards[site] = [line(ids)]
for r in PAIRS:
    k = r["layout"]
    item = access[k]
    cov = item["coverage"]
    flags = [i for i in k.split("+") if checks[i]["built_on"] == "present"]
    text = f"{k} · {item['owners']} recorded block · {', '.join(item['classes'])} · {cov['percentage']}% mapped easement ({cov['source']}, {cov['label']}). Deed limits, road rights, winter service and sale unknown."
    if flags:
        text += " Improvement indicated on " + ", ".join(flags) + "."
    for site in sorted({r["site"], r["published"]}):
        cards.setdefault(site, []).append(text)
        if site != r["published"]:
            cards[site].append("Pair · " + line(k.split("+")))
cards["MT-O79"].append(
    "Three handoff lots in one recorded block · class unknown. Deed limits, road rights, winter service and sale unknown."
)
t.save(docs / "mt-cadastral.json", cards)
for name in counties.values():
    slug = name.lower()
    old = (
        docs / "top5-pair" / f"{slug}.md"
        if name in ("Gallatin", "Broadwater")
        else D.parent / "snowrecon_us_rank21_30" / f"packet-{slug}.md"
    )
    lots = set(re.findall(r"\b\d{17}\b", old.read_text())) | {
        i for i in checks if county(i) == name
    }
    (D / f"packet-{slug}.md").write_text(
        f"""# {name} County · draft only · unsent

Use this list once per office in place of [{old.name}]({Path('../../')/old.resolve().relative_to(Path.cwd())}). Retain its site-specific questions and route exhibits. Request a fee estimate before processing and omit personal details.

Parcel references — {", ".join(sorted(lots))}.

Recorder and planning office — identify deeds, patent reservations, exchanges, plat and resort restrictions, conservation instruments, commercial recreation permissions and recorded access or gate agreements. Supply maps and instrument references only.

Road office — mark public dedication, private crossings, seasonal limits and last maintained winter segment with authority and schedule. A mapped road does not establish a right.
"""
    )
(D / "edmund.md").write_text(
    (D.parent / "snowrecon_us_rank21_30/edmund.md").read_text()
    + """
3. For all non-control rows in [the Montana comparison](match.json), check each entity once for common officers, controlling parents and development affiliates against ski areas and private clubs. Include entities without local land and public parent subsidiary lists. The state registry and SEC submissions returned HTTP 403. A shared agent alone is insufficient. Return match class and evidence type only. Confirm subdivision status and current permit boundaries separately.

This single unsent draft supersedes the #475 request.
"""
)

# Each layout points to its exact parcels for the dated lot checks and sales.
for k, item in access.items():
    if "travel" not in item:
        continue
    ids = k.split("+")
    item["checked_on"] = m["date"]
    item["rule7"] = "checked"
    item["title"] = {
        "GLO": "unknown (HTTP 401, PLSS sections only)",
        "state_exchange": "unknown (DNRC notices, no parcel determination)",
        "MLRS_USFS": "see checks.json by lot",
        "deeds": "not_available_public",
    }
    item["winter"] = "unknown"
    item["rights"] = "unknown"
    item["sale"] = "unknown (see sale.json by lot)"
    item["rule10"] = (
        "not a lead: resort or club land"
        if any(m["lots"][i]["outcome"].startswith("not a lead") for i in ids)
        else "unresolved"
    )
t.save(D / "access.json", access)
