"""Non-Sweet-Grass title and mineral supplement to the fixed #395 inventory.

The two upstream scripts and their data are read from reviewed, pinned commits.
Only the new WA and ID footprints require live queries.
"""

import sys
import subprocess
from collections import Counter
from datetime import datetime, timezone
from snowrecon_benewah_lidar import WORK, UID, OUT as MEASURE, snapshot, e

LEADS = "d475eb9c979cf1d6f9244c597c3d27ae21c8a890"
MINERALS = "d55919e40dac7125682db08fb18743298308db43"
GLO = "6e05a4120cd8718be2e61475f46c9c5184662c70"
OUT = e.ROOT / "data/snowrecon_us_benewah_title.json"
LINES = e.ROOT / "docs/snowrecon_us/lead-title-review.json"
REC = {
    "Benewah": "https://publicrecords.netronline.com/state/ID/county/benewah",
    "King": "https://recordsearch.kingcounty.gov/LandmarkWeb/",
    "Lewis": "https://lewiscountywa.gov/offices/auditor/document-recording/",
    "Pierce": "https://publicrecords.netronline.com/state/WA/county/pierce",
}
TRUST = {
    "ID": "https://www.idl.idaho.gov/",
    "WA": "https://dnr.wa.gov/land-transactions",
    "NV": "https://lands.nv.gov/",
}
API = "https://glorecords.blm.gov/Api/Patent/Search"
Q = WORK / "queries"


def inputs():
    e.guard()
    Q.mkdir(parents=True, exist_ok=True)
    for name in ["snowrecon_glo", "snowrecon_sale_title", "snowrecon_subsurface"]:
        p = WORK / (name + ".py")
        p.write_bytes(
            subprocess.check_output(["git", "show", MINERALS + ":scripts/" + p.name])
        )
    sys.path.insert(0, str(WORK))
    import snowrecon_subsurface as sub

    sub.t.ROOT = WORK
    sub.glo.SOURCE = WORK / "glo.json"
    e.save(sub.glo.SOURCE, snapshot("data/snowrecon_us_sale_title/glo.json", GLO))
    return sub


def selected():
    rows = snapshot("data/snowrecon_us_lead_verdicts.json", LEADS)["sites"]
    return sorted(
        [
            r
            for r in rows
            if "title" in r["open_items"] and r["county"] != "Sweet Grass"
        ],
        key=lambda v: (not v["lidar"].startswith("confirmed"), len(v["lots"]), v["id"]),
    )


def shape_map(t, rows):
    sites = []
    for r in rows:
        if r["county"] not in REC:
            continue
        p = next(
            k
            for k in r["sources"]
            if k.startswith("docs/snowrecon_us/")
            and k.endswith(".json")
            and "fits" not in k
        )
        deck = snapshot(p, r["sources"][p])
        a = next(v for v in deck["rows"] if v["snowrecon_id"] == r["id"])
        assert r["lots"] == [i.split(":")[-1] for i in a["lots"]]
        sites.append(dict(**r, parts=a["parcel_shapes"]))
    return t.lots(Q, sites)


def trust(t, state):
    return [
        t.cite(
            TRUST[state],
            "not_checked",
            reason={
                "WA": "DNR transaction notices do not establish parcel exchange history.",
                "ID": "State land portal timed out. No parcel exchange record verified.",
                "NV": "No parcel exchange history verified in the source review.",
            }[state],
        )
    ]


def history(sub, r, k, p):
    t = sub.t
    county = r["county"]
    lot = dict(
        lot=k,
        county=county,
        exchange_history="unknown",
        trust=trust(t, r["state"]),
        usfs_decisions=t.cite(
            "https://www.fs.usda.gov/sopa/",
            "not_checked",
            reason="Archive returned HTTP 403. Project boundary hits do not establish decisions.",
        ),
        deeds=t.cite(
            REC[county],
            "not_available_public",
            reason="Recorded instruments require a county search.",
            link_kind=(
                "office directory"
                if "netronline" in REC[county]
                else "recorder referral"
            ),
        ),
        section_searches=[],
    )
    surveyed = t.sections(Q, p)
    lot["legal"] = t.cite(
        t.PLSS,
        "checked" if surveyed else "not_checked",
        divisions=[t.legal(a) for _, a in surveyed],
    )
    if surveyed:
        footprint = t.sh.union_all([g for g, _ in surveyed])
        for url, fields, where in t.EXCHANGES:
            hits, err = t.layer(Q, url, fields, footprint, where)
            records = []
            for geom, a in hits:
                if url == t.FS:
                    records.append(dict(archive_feature=a["FID"], decision="unknown"))
                else:
                    dt = a["CSE_DISP_DT"]
                    records.append(
                        dict(
                            serial=a["CSE_NR"],
                            product=a["BLM_PROD"],
                            status=a["CSE_DISP"],
                            patent_reference=a["PAT_NR"],
                            year=(
                                datetime.fromtimestamp(dt / 1000, timezone.utc).year
                                if dt
                                else None
                            ),
                            overlaps_lot=geom.intersection(p).area > 0,
                        )
                    )
            lot["section_searches"].append(
                t.cite(
                    url,
                    "not_checked" if err else "checked",
                    scope="PLSS divisions",
                    records=records,
                    error=err,
                )
            )
    refs = sub.glo.candidates(lot)
    lot["patents"] = t.cite(
        sub.glo.PORTAL,
        "not_checked",
        reason=(
            "GLO API returned HTTP 401. Serial references require manual document review."
            if refs
            else (
                "No overlapping cash entry identified."
                if surveyed
                else "Survey divisions unavailable."
            )
        ),
        api=API,
        patent_type="unknown",
        reservations="unknown",
        accession=None,
        referrals=[
            dict(serial=s, reference=ref, url=sub.glo.link(s))
            for s, ref in sorted(refs.items())
        ],
    )
    return lot


def prior(sub):
    title, minerals, follow = {}, {}, {}
    paths = subprocess.check_output(
        [
            "git",
            "ls-tree",
            "-r",
            "--name-only",
            MINERALS,
            "data/snowrecon_us_due_diligence",
        ],
        text=True,
    ).splitlines()
    for path in paths:
        if not path.endswith(".title.json"):
            continue
        d = snapshot(path, MINERALS)
        h = d.get("title_history", {})
        follow.update(h.get("plss_followup", {}))
        for lot in h.get("lots", []):
            k = lot["lot"]
            if sub.glo.candidates(lot):
                records = lot["patents"]["records"]
                sub.glo.enrich(lot)
                assert records == lot["patents"]["records"]
            title[k] = lot
        for lot in d.get("subsurface", []):
            minerals[lot["lot"]] = lot
    matches = {
        k
        for k, v in title.items()
        if any(x["status"] == "section match" for x in v["patents"].get("records", []))
    }
    assert len(matches) == 29
    return title, minerals, follow


def lidar_line(m):
    if m["status"] == "no_lidar":
        return "Pending lidar (no 1 m coverage). "
    if m["status"] != "measured":
        return "Lidar retry pending. "
    v = m["metrics"]["return_m"]
    tier = m["proposed_tier"]
    prefix = f"Benewah 1 m lidar · {v} m return · "
    if tier == "discretion":
        miss = m["check"]["shortfall"]
        return (
            prefix
            + f"{-miss['margin']} m under {miss['threshold']} m · discretion only. "
        )
    return prefix + tier.replace("_", " ") + ". "


def main():
    sub = inputs()
    rows = selected()
    shapes = shape_map(sub.t, rows)
    title, minerals, follow = prior(sub)
    sites, lots, lines = {}, {}, {}
    for r in rows:
        uid = r["id"]
        sections = set()
        for k in r["lots"]:
            st = r["state"]
            if k not in title:
                title[k] = history(sub, r, k, shapes[st, k])
            if k not in minerals:
                minerals[k] = dict(
                    sub.screen(Q, st, k, shapes[st, k]),
                    mineral_reserved_to_US=sub.reserved(title[k], follow.get(k, {})),
                )
            h = title[k]
            h.setdefault("trust", [])
            if not h["trust"]:
                h["trust"] = trust(sub.t, st)
            h["status"] = "not_checked"
            h["reason"] = "Current title unresolved. " + h["deeds"]["reason"]
            if k in follow:
                h["plss_followup"] = follow[k]
            lots[k] = dict(
                title_history={
                    f: x
                    for f, x in h.items()
                    if f not in ("easements", "nced", "project_lead")
                },
                subsurface=minerals[k],
            )
            sections.update(
                x["accession"]
                for x in h["patents"].get("records", [])
                if x["status"] == "section match"
            )
            sections.update(
                x["accession"] for x in follow.get(k, {}).get("records", [])
            )
        sites[uid] = r["lots"]
        note = (
            f"{len(sections)} historic GLO document{'s' if len(sections)!=1 else ''} matched at section level. "
            if sections
            else "No verified cash-entry match. "
        )
        active = sum(minerals[k]["active_cases"] for k in r["lots"])
        split = any(minerals[k]["verdict"] == "split_estate" for k in r["lots"])
        if active:
            note += "Federal activity mapped nearby. "
        if split:
            note += "Possible split estate. "
        note += "Current title, recorded restrictions and mineral ownership unknown."
        if uid == UID:
            m = e.read(MEASURE)
            note = lidar_line(m) + note
        lines[uid] = note
    e.save(
        OUT,
        dict(
            date=sub.t.DAY,
            inputs=dict(leads=LEADS, glo=GLO, subsurface=MINERALS),
            sites=sites,
            lots=lots,
            queries_bytes=int((Q / "meter").read_text()),
        ),
    )
    e.save(LINES, lines)
    print(
        len(sites),
        len(lots),
        Counter(v["subsurface"]["verdict"] for v in lots.values()),
    )


if __name__ == "__main__":
    main()
