"""Reconcile public GLO patent metadata with mapped MLRS cases, offline.

The source extract deliberately omits names, remarks, signatures and image links.
A section intersection is evidence for a title search, never a parcel conveyance.
"""

from datetime import datetime
from functools import lru_cache
import json
from pathlib import Path
from urllib.parse import quote, urlencode

SOURCE = Path(__file__).resolve().parents[1] / "data/snowrecon_us_sale_title/glo.json"
PORTAL = "https://glorecords.blm.gov/s/advanced-search"
MERIDIANS = {
    "Montana PM": "20",
    "Boise": "08",
    "Willamette": "33",
    "Mount Diablo": "21",
    "Salt Lake": "26",
}


@lru_cache(None)
def snapshot():
    return json.loads(SOURCE.read_bytes())


def link(serial, document=None):
    if document:
        return PORTAL + "#/searchresults?documentid=" + document
    criteria = urlencode(dict(legacyserialnumber=serial, documenttype="Patent", page=1, pageSize=25))
    return PORTAL + "?searchTerm=" + quote("/search?q=*&" + criteria, safe="")


def candidates(lot):
    return {
        c["serial"]: c["patent_reference"]
        for layer in lot["section_searches"]
        for c in layer["records"]
        if c.get("product") == "CASH ENTRY" and c["overlaps_lot"]
    }


def reconcile(serial, reference, divisions, record, checked):
    evidence = dict(
        serial=serial,
        reference=reference,
        checked_on=checked,
        url=link(serial, record.get("id")),
        status=record["status"],
    )
    if record["status"] != "record":
        return evidence
    accession = record["acc"]
    numbers = {record["number"], (accession or "").removeprefix("SER-")}
    sections = {
        (MERIDIANS.get(pm), township, rng, str(int(section)))
        for pm, township, rng, section in record["sections"]
    }
    matches = sorted(
        {
            d["plssid"] + "-" + d["section"]
            for d in divisions
            if d["plssid"].startswith(serial[:2])
            and d["division_type"] == "SN"
            and d["section"].isdigit()
            and (d["meridian"], d["township"], d["range"], str(int(d["section"]))) in sections
        }
    )
    if record["cancelled"] != "No":
        verdict = "cancellation review"
    elif not reference or reference not in numbers:
        verdict = "reference mismatch"
    elif not record["total"] or len(record["sections"]) != int(record["total"]):
        verdict = "incomplete description"
    elif not matches:
        verdict = "different section"
    else:
        verdict = "section match"
    return dict(
        evidence,
        status=verdict,
        accession=accession,
        document_number=record["number"],
        signed=(
            datetime.strptime(record["date"], "%m-%d-%Y").date().isoformat() if record["date"] else None
        ),
        authority=record["authority"],
        us_reservations=record["federal"],
        mineral_reservations=record["mineral"],
        sections_in_common=matches,
    )


def enrich(lot):
    refs = candidates(lot)
    if not refs:
        return
    data = snapshot()
    rows = [
        reconcile(k, v, lot["legal"]["divisions"], data["cases"][k], data["checked_on"])
        for k, v in sorted(refs.items())
    ]
    old = lot["patents"]
    lot["patents"] = dict(
        status="checked" if all("sections_in_common" in r for r in rows) else "partial",
        checked_on=data["checked_on"],
        url=PORTAL,
        legacy=old.get("legacy", old),
        scope="Historic case and section leads only. Present parcel rights unknown.",
        reservations="unknown",
        records=rows,
    )


def summary(lots):
    records = [r for lot in lots for r in lot["patents"].get("records", [])]
    hits = {r["serial"]: r for r in records if r["status"] == "section match"}
    unresolved = len(records) - sum(r["status"] == "section match" for r in records)
    warning = f" Unresolved lot-case pairs: {unresolved}." if unresolved else ""
    if not hits:
        return (
            "No section match verified. Patent terms unknown." + warning
            if any(candidates(lot) for lot in lots)
            else "Patent and reservations unknown."
        )
    years = sorted({x["signed"][:4] for x in hits.values() if x["signed"]})
    span = "–".join(dict.fromkeys([years[0], years[-1]])) if years else "date unknown"

    def flag(field):
        return f"{sum(r[field]=='Yes' for r in hits.values())}/{len(hits)}"

    return (
        f"GLO section leads ({span}). US reservations marked on {flag('us_reservations')}, "
        f"mineral reservations on {flag('mineral_reservations')}. Current parcel rights unknown.{warning}"
    )


def column(lots):
    return summary(lots) if any(candidates(lot) for lot in lots) else "Unknown / unknown"


def refresh():
    """Replay the frozen GLO extract without re-querying other sources."""
    from snowrecon_sale_title import DD, DATA, read, save, CARDS, line

    cards = read(CARDS)
    table = DATA / "sites.md"
    lines = table.read_text().splitlines()
    columns = {}
    for key in read(DATA / "sites.json"):
        path = DD / (key + ".title.json")
        data = read(path)
        lots = data["title_history"]["lots"]
        if not any(candidates(lot) for lot in lots):
            continue
        for lot in lots:
            enrich(lot)
        save(path, data)
        cards[key] = line(data)
        columns[key] = column(lots)
    for i, row in enumerate(lines):
        if row.startswith("| ["):
            key = row.split("]")[0][3:]
            if key in columns:
                cells = row.split("|")
                cells[5] = " " + columns.pop(key) + " "
                lines[i] = "|".join(cells)
    if columns:
        raise ValueError("Missing site rows")
    table.write_text("\n".join(lines) + "\n")
    save(CARDS, cards)


if __name__ == "__main__":
    refresh()
