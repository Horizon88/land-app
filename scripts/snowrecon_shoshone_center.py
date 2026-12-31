"""Publish the fixed-grid R0 evidence after the owner-block and Idaho north builders."""

import gzip
import json
from collections import Counter
import snowrecon_lidar_id_north as north
from snowrecon_owner_blocks_west import ROOT, OUT, read, save

ID = "OBW-ID-D3FC52A63B4DA93F"
KEY = "43N07E010200+44N07E250200+44N07E360200"
SOURCE = ROOT / "data/snowrecon_us_block_meagher"


def publish():
    m = read(SOURCE / (KEY + "_0.json"))
    assert m["parent"] == ID and m["assessment"] == "discretion"
    assert [k for k, g in m["gates"].items() if g["pass"] is not True] == ["intermediate"]
    assert m["cat_clear"] and m["return_clear"] and 145 <= m["return_m"] < 150
    layout = OUT / "id/layouts.json"
    deck = read(layout)
    card = next(r for r in deck["rows"] if r["snowrecon_id"] == ID)
    assert card["lots"] == m["lots"] and card["floor_m"] == m["floor_m"]
    update = {
        k: m[k]
        for k in (
            "road_m",
            "shortfall",
            "vertical_m",
            "return_m",
            "steep_max_run_m",
            "days",
            "gates",
            "cat_clear",
            "return_clear",
        )
    }
    update.update(tier="discretion", passed=False, lidar_class="weakened")
    card.update(update, cat_line=m["cat"]["polyline"], descent=m["return_line"]["polyline"])
    save(layout, deck)
    path = layout.with_name("ledger.json.gz")
    data = json.loads(gzip.decompress(path.read_bytes()))
    row = next(x for x in data["layouts"] if x.get("result", {}).get("snowrecon_id") == ID)
    row["result"].update(update)
    windows = [read(SOURCE / (k + ".json")) for k in m["windows"]]
    row["lidar_source"] = dict(
        source_m=1,
        grid_m=3,
        windows=windows,
        evidence=str((SOURCE / (KEY + "_0.json")).relative_to(ROOT)),
    )
    path.write_bytes(
        gzip.compress(json.dumps(data, sort_keys=True, separators=(",", ":")).encode(), mtime=0)
    )
    path = layout.with_name("report.json")
    report = read(path)
    results = [x["result"] for x in data["layouts"] if "result" in x]
    report.update(
        lidar_classes=Counter(x["lidar_class"] for x in results),
        final_layouts=Counter(x["tier"] for x in results),
        binding_lidar=Counter(
            k
            for x in results
            if x["lidar_class"] in ("confirmed_with_steep_review", "fails_on_lidar", "weakened")
            for k, g in x["gates"].items()
            if not g["pass"]
        ),
        new_pass_sites=sum(x["passed"] and not x["known_site_variant"] for x in deck["rows"]),
    )
    if report["new_sites"].pop("pass", 0):
        report["new_sites"]["discretion"] = report["new_sites"].get("discretion", 0) + 1
    save(path, report)
    path = OUT / "handoff_dd.json"
    handoff = read(path)
    handoff["sites"] = [x for x in handoff["sites"] if x["snowrecon_id"] != ID]
    save(path, handoff)
    path = ROOT / "data/snowrecon_us_due_diligence" / (ID + ".json")
    dd = read(path)
    dd["lidar"] = "weakened"
    save(path, dd)
    audit = read(north.OUT)
    r = audit["rows"][ID]
    r.update(
        tier="discretion",
        passed=False,
        dem=row["lidar_source"],
        lidar_pass=False,
        proposed_tier_under_standing_rules="discretion",
        commit="225f6e25c0370447c92b7e7c2af2784304c8c9aa",
        source=row["lidar_source"]["evidence"],
    )
    r["lidar_check"].update(
        {k: m[k] for k in ("vertical_m", "return_m", "days", "steep_max_run_m", "shortfall")},
        status="weakened",
    )
    site = audit["sites"][r["site"]]
    assert site["reference"] == ID
    site.update(status="weakened", published_pass_lots=[], source=r["source"], commit=r["commit"])
    for member in site["members"]:
        audit["rows"][member]["site_class"] = "weakened"
    audit["counts"].update(
        sites=Counter(x["status"] for x in audit["sites"].values()),
        layouts=Counter(x["lidar_check"]["status"] for x in audit["rows"].values()),
    )
    save(north.OUT, audit)
    cards = read(north.CARDS)
    cards["lines"][ID] = north.line(r)
    save(north.CARDS, cards)
    claims = read(north.CLAIMS)
    assert claims[KEY]["id"] == ID
    claims[KEY]["status"] = "weakened"
    north.CLAIMS.write_text(json.dumps(claims, indent=2) + "\n")


if __name__ == "__main__":
    publish()
