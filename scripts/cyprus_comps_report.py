"""Read-only per-m² comp report for Cyprus rows: the numbers an hourly note should quote.

Applies the detail-page area cache (data/apits_cy_detail.json) in memory, ranks the Cyprus rows with
scripts/rank_listings.py and prints, per row, the local comp (same type, size band and locality, per
built m² for homes, per plot m² for land) and the wider benchmark. A row with no floor area is only
comparable per bedroom, which carries no discount: it is reported as "beds only", never as a
percentage. Nothing is written.

Usage: python3 scripts/cyprus_comps_report.py [--refs AP4121660,AP2983268] [--min-disc 25] [--min-view-deg 90]
                                              [--json] [--listings PATH] [--cache PATH]
"""
import argparse, copy, json, sys

if __package__:
    from . import cyprus_apits as cy, rank_listings as rank
else:
    import cyprus_apits as cy
    import rank_listings as rank


def per_m2(r):
    """(discount %, source, n) from the local comp, else an unflagged benchmark; None without one."""
    comp, bench = r.get("comp") or {}, r.get("bench") or {}
    if "discount_pct" in comp:
        return comp["discount_pct"], f"comp:{comp.get('scope')}", comp.get("n")
    if bench and not bench.get("flag") and "disc" in bench:
        return bench["disc"], f"bench:{bench.get('lvl')}/{bench.get('conf')}", bench.get("n")
    return None


def summary(r):
    found = per_m2(r)
    area = r.get("living_m2") if (r.get("tp") or "land") != "land" else r.get("m2")
    return {"ref": cy.ref_of(r.get("u")), "code": r.get("code"), "name": r.get("name"), "tp": r.get("tp"),
            "eur": int(r["lp"]) if str(r.get("lp") or "").isdigit() else None, "usd": r.get("usd"),
            "area_m2": area, "plot_m2": r.get("plot_m2"), "area_src": r.get("area_src"),
            "usd_m2": round(r["usd"] / area) if area else None,
            "disc_pct": found[0] if found else None, "basis": found[1] if found else "beds only" if r.get("comp_basis") == "beds" else "no area" if not area else "none",
            "n": found[2] if found else None,
            "fair_usd_m2": (r.get("comp") or {}).get("usd_m2") or (r.get("bench") or {}).get("usd_m2"),
            "view_deg": r.get("view_deg"), "view_score": r.get("view_score"), "coast_km": r.get("coast_km"),
            "rank_score": r.get("rank_score"), "rank_tier": r.get("rank_tier"), "u": r.get("u")}


def report(rows, details, refs=(), min_disc=25, min_view=90):
    rows = copy.deepcopy([r for r in rows if r.get("cf") == "Cyprus"])
    for r in rows:
        if cy.owner(r) is not None:
            cy.apply_detail(r, details)
    rank.rank_listings(rows)
    by_ref = {cy.ref_of(r.get("u")): r for r in rows}
    asked = [summary(by_ref[x]) if x in by_ref else {"ref": x, "missing": True} for x in refs]
    deep = sorted((summary(r) for r in rows if (r.get("view_deg") or 0) >= min_view
                   and (f := per_m2(r)) and f[0] >= min_disc),
                  key=lambda s: -s["disc_pct"])
    homes = [r for r in rows if r.get("tp") in ("villa", "house") and cy.owner(r) is not None]
    stats = {"rows": len(rows), "homes": len(homes),
             "homes_with_built_m2": sum(bool(r.get("living_m2")) for r in homes),
             "homes_beds_only": sum(r.get("comp_basis") == "beds" for r in homes),
             "with_per_m2_disc": sum(per_m2(r) is not None for r in rows)}
    return asked, deep, stats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refs", default="", help="comma-separated references, e.g. AP4121660")
    ap.add_argument("--min-disc", type=float, default=25)
    ap.add_argument("--min-view-deg", type=float, default=90)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--listings", default=cy.PATH)
    ap.add_argument("--cache", default=cy.DETAILS)
    a = ap.parse_args(argv)
    refs = [x.strip().upper() for x in a.refs.split(",") if x.strip()]
    asked, deep, stats = report(cy.load(a.listings), cy.load_details(a.cache), refs, a.min_disc, a.min_view_deg)
    if a.json:
        json.dump({"stats": stats, "refs": asked, "deep": deep}, sys.stdout, ensure_ascii=False, indent=1)
        print()
        return
    print(json.dumps(stats))
    line = lambda s: (f"{s['ref']} {s.get('code')} {s.get('name')} €{s.get('eur')} area {s.get('area_m2')} "
                      f"({s.get('area_src')}) plot {s.get('plot_m2')} ${s.get('usd_m2')}/m² vs ${s.get('fair_usd_m2')}/m² "
                      f"disc {s.get('disc_pct')}% [{s.get('basis')} n={s.get('n')}] view {s.get('view_deg')}° "
                      f"score {s.get('view_score')} {s.get('rank_tier')}")
    for s in asked:
        print("ref:", "missing " + s["ref"] if s.get("missing") else line(s))
    print(f"{len(deep)} rows >= {a.min_disc:g}% below per-m² comps with >= {a.min_view_deg:g}° view:")
    for s in deep:
        print("  " + line(s))


if __name__ == "__main__":
    main()
