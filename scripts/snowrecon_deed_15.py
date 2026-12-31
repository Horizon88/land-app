"""Offline v20.37 supplement. Run with the two pinned #411 modules on PYTHONPATH."""

from copy import deepcopy
from pathlib import Path
import json, subprocess

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/snowrecon_us_deed_15.json"
TABLE = ROOT / "docs/snowrecon_us/deed-15.md"
CARDS = TABLE.with_suffix(".json")
COMPARE = ROOT / "data/snowrecon_us_deed_comparison.json"
PARK = "ASM-MT-BC680900DA48F490"
SWEET = "MT-4794AFC2C63919B1"
SHOSHONE = "OBW-ID-D3FC52A63B4DA93F"
DD = "data/snowrecon_us_due_diligence/"
ENABLED = False


def pinned(ref, path):
    return subprocess.check_output(["git", "show", ref + ":" + path], cwd=ROOT)


def source(ref, path):
    return json.loads(pinned(ref, path))


def sale(lots):
    return (
        "listed"
        if any(l["listing_match"]["status"] == "listed" for l in lots)
        else "not_listed_in_checked_sources"
    )


def line(keys, packet):
    lots = [packet["lots"][k] for k in keys]
    notes = []
    for k, l in zip(keys, lots):
        m = l["subsurface"]
        area = m["federal_m2"]
        if area:
            notes.append(f"{k} · {area} m² ({m['percent']}%)")
    if any(l["subsurface"]["federal_m2"] is None for l in lots):
        notes.append("area unknown")
    if not notes:
        notes = ["0 m² mapped"]
    active = {l["subsurface"]["active_overlap"] for l in lots}
    status = (
        "active overlap"
        if True in active
        else "activity unknown" if None in active else "no active lease or claim overlap found"
    )
    count = sum(bool(l["patents"]) for l in lots)
    return (
        f"Deeds and exchange limits unknown · {count}/{len(keys)} lots with section-level patent leads · "
        f"Federal minerals {', '.join(notes)} · {status} · {packet['checked_on']} · "
        f"{sale(lots).replace('_',' ')}. Availability unknown."
    )


def additions(data):
    for row in source(data["broadwater"], "docs/snowrecon_us/broadwater/audit.json")["layouts"]:
        if row["best"]:
            d = source(data["broadwater"], DD + row["id"] + ".json")
            yield row["site"], d, row["measurement"], d["easements"]["easement_pct"], data[
                "broadwater"
            ]
    for key in (
        "BLOCK-47169617101010000+47169618101010000",
        "BLOCK-43N07E010200+44N07E250200+44N07E360200",
    ):
        d = source(data["meagher"], DD + key + ".json")
        m = source(data["meagher"], d["source"])
        yield d["parent"], d, dict(m, lidar_class=d["lidar_class"]), d["easement_pct"], data[
            "meagher"
        ]


def build(data):
    import snowrecon_rule6 as rule

    for mod in (rule, rule.base):
        assert Path(mod.__file__).read_bytes() == pinned(
            data["rule6"], "scripts/" + mod.__name__ + ".py"
        )
    original = source(data["rule6"], rule.PACKET)["sites"]
    base = {r["id"]: r for r in original}
    assert len(base) == len(original)
    current = deepcopy(base)
    selected = {i for i, x in base.items() if x["aligned"] == rule.ALIGNED and i != SWEET}
    assert len(selected) == 14
    affected = selected | {SHOSHONE}
    parents = {}
    for parent, d, m, pct, ref in additions(data):
        assert parent in affected
        uid = parent if parent == SHOSHONE else d["id"]
        link = rule.cite("main", DD + uid + ".json").replace(rule.PINS["main"], ref)
        if parent == SHOSHONE:
            assert set(base[parent]["lots"]) == set(d["parcels"])
            assert m["return_m"] == base[parent]["shortfall"]["value"]
            continue
        parents[uid] = parent
        r = deepcopy(base[parent])
        r.update(
            id=uid,
            lots=d["parcels"],
            lidar=m["lidar_class"],
            both_clear=m["cat_clear"] and m["return_clear"],
            return_m=m["return_m"],
            travel_km=d["getting_there_km"],
            easement_pct=pct,
            shortfall=m["shortfall"],
            resort=d["resort_or_club"],
            legal="unknown",
            winter="unknown",
            comparison_return_m=None,
            evidence=[link],
        )
        r["checks"] = {k: rule.item(None, link) for k in rule.FIELDS}
        r["checks"]["owner type"] = rule.item(d["owner_type"]["result"], link)
        if pct == 0:
            r["checks"]["conservation easements"] = rule.item("zero mapped overlap", link)
        current[uid] = r
    cards = {}
    report = []
    for uid, r in current.items():
        if uid not in affected and uid not in parents:
            continue
        assert uid != SWEET
        lots = [data["lots"][k] for k in r["lots"]]
        for field in ["sale status", "deed and exchange limits"]:
            r["checks"][field]["evidence_file"] = "data/" + DATA.name
            r["checks"][field]["checked"] = True
        r["checks"]["sale status"]["search_result"] = sale(lots)
        if uid == PARK:
            r["checks"]["conservation easements"].update(
                flag="easement_review", terms="terms_not_public"
            )
        if uid in base:
            assert {k: v for k, v in r.items() if k != "checks"} == {
                k: v for k, v in base[uid].items() if k != "checks"
            }
            assert all(
                r["checks"][k] == base[uid]["checks"][k]
                for k in ["owner type", "legal access", "winter road"]
            )
        before = base[uid]["aligned"] if uid in base else None
        now = rule.verdict(r, False)
        aligned = rule.verdict(r, True)
        assert not ENABLED and (uid not in base or now == base[uid]["current"])
        why = (
            "New overlapping alternative, separate lidar and due diligence"
            if before is None
            else "Searches leave current deed rights and sale availability unresolved"
        )
        if uid == PARK:
            why = "Easement review required. Recorded terms unavailable"
        if uid == SHOSHONE:
            why = (
                "Discretion only. Return "
                + str(r["shortfall"]["value"])
                + " m, "
                + str(-r["shortfall"]["margin"])
                + " m under 150 m"
            )
        report.append(
            dict(
                id=uid,
                parent=parents.get(uid),
                previous=before,
                current=now,
                aligned=aligned,
                reason=why,
                lots=r["lots"],
                travel_km=r["travel_km"],
                lidar=r["lidar"],
                both_clear=r["both_clear"],
                shortfall=r["shortfall"],
                evidence=r["evidence"],
                resort=r["resort"],
                return_m=r["return_m"],
                checks=r["checks"],
            )
        )
        label = line(r["lots"], data)
        if any(l["exchange_checks"][0]["intersections"] for l in lots):
            label = (
                "Forest Service acquisition case intersects this layout. Verify recorded boundaries. "
                + label
            )
        if uid == PARK:
            label = (
                f"Easement review · {r['easement_pct']}% mapped. Permanent NGO easements, public access and development terms unknown. "
                + label
            )
        if uid == SHOSHONE:
            label = why + ". " + label
        if uid in parents:
            label = "Alternative " + " + ".join(r["lots"]) + " · " + label
        cards.setdefault(parents.get(uid, uid), []).append(label)
    assert current[SWEET] == base[SWEET]
    assert all(r["previous"] in (None, r["aligned"]) for r in report)
    return (
        dict(enabled=ENABLED, unchanged_outside_scope=len(original) - len(affected), rows=report),
        cards,
    )


def table(d):
    text = [
        "# Deed and sale checks · Rule 6 comparison off",
        "",
        "No published tier changes. The 14 original sites and the Shoshone sensitivity check retain their verdicts. The five additional layouts overlap existing sites. Sweet Grass is excluded. A search without a match leaves sale availability unknown.",
        "",
        "[Methods and sources](deed-15-method.md) · [Lot evidence](../../data/snowrecon_us_deed_15.json) · [Comparison and travel distances](../../data/snowrecon_us_deed_comparison.json)",
        "",
        "| Layout | Current | Inactive comparison | Reason |",
        "|---|---|---|---|",
    ]
    for r in d["rows"]:
        text.append(f"| {r['id']} | {r['current']} | {r['aligned']} | {r['reason']} |")
    return "\n".join(text) + "\n"


if __name__ == "__main__":
    report, cards = build(json.loads(DATA.read_text()))
    for p, d in [(COMPARE, report), (CARDS, cards)]:
        p.write_text(json.dumps(d, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    TABLE.write_text(table(report))
