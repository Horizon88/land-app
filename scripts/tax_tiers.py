"""Split countries into a tax-advantaged Top List (tier 1) and a Secondary list (tier 2).

Built from docs/countries.json (the TAX / INCOME / RES tables in
scripts/country_stats.py), so a change there flows through on the next run.

Rules, per country:
  Tier 1 "Top List (tax-advantaged)" when ALL of these hold:
    - income_tax.abroad <= 20   (% tax on foreign income once you are resident)
    - tax.total10 < 14          (% of price: purchase taxes + foreign surcharge + 10 yrs holding tax)
    - tax.foreign < 8           (% foreign-buyer surcharge)
    - the country is not in OWNER_TIER2
  Otherwise Tier 2 "Secondary (higher-tax)".

Overrides (the owner's situation):
  - OWNER_TIER2 (Portugal, Canada, Switzerland: "not good tax"; Hungary: "tax
    too high"; Austria: owning a home there can make you tax-resident): always
    Tier 2.
  - OWNER_TIER1 (Japan, USA, Italy): always Tier 1. The owner plans to stay under
    ~90 days a year there and assumes that keeps them non-resident, so the
    resident income-tax rate is not applied. (Days are not the only residency
    test: Japan also looks at domicile, Italy at habitual abode and centre of
    interests. This is the owner's assumption, not a guarantee.)
  - OWNER_FEATURED_ISLANDS (Mauritius, Seychelles, Cook Islands, Vanuatu, Grenada,
    St. Lucia): always Tier 1, the owner's featured island markets. Mauritius and
    Vanuatu pass on the numbers anyway. The others don't, and their failing numbers
    stay in the reasons, marked "⚠" (Seychelles: ~17.5% to buy as a foreigner;
    Cook Islands and St. Lucia: worldwide income tax for residents; Grenada: 10%
    Alien Landholding Licence and worldwide income tax), so the tax reality is
    never hidden. A featured island missing from countries.json is rated from the
    TAX / INCOME / RES tables in country_stats.py until country_stats.py next runs.
  - Bermuda: Tier 1 by request, retaining the foreign licence and holding
    cost warnings. Barbados passes the normal thresholds on the stated
    non-domiciled assumption.
  - British Virgin Islands: Tier 1 despite the 8% non-belonger surcharge.
    Keep the cost warning without adding a featured-island chip.
  - HOME_BASE (Thailand): always Tier 1, even if its tax metadata is missing or
    partial. The owner already lives there, and Thailand only taxes foreign
    income remitted into it.
  - EU passport: in EU member states the owner buys as an EU national, so
    foreign-buyer surcharges are taken out of tax.foreign and tax.total10.
  - MANUAL: rough entries for countries with listings but no row in
    countries.json (territorial tax systems): Tier 1 with abroad = 0.
  - Any other country missing from countries.json: Tier 2, "unrated - needs review".

Listings are not changed here. rank_listings.py can call annotate_rows(rows)
to set row["tt"] = 1 | 2.

Usage: python3 scripts/tax_tiers.py   (writes docs/tax_tiers.json)
"""
import datetime, json, os, sys
from collections import Counter

try:
    from . import shards
except ImportError:
    import shards

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
COUNTRIES = os.path.join(ROOT, "docs", "countries.json")
LISTINGS = os.path.join(ROOT, "docs", "listings.json")
OUT = os.path.join(ROOT, "docs", "tax_tiers.json")

MAX_ABROAD = 20      # income_tax.abroad <= this
MAX_TOTAL10 = 14     # tax.total10 < this
MAX_FOREIGN = 8      # tax.foreign < this

LABELS = {1: "Top List (tax-advantaged)", 2: "Secondary (higher-tax)"}
OWNER_TIER2 = {
    "Portugal":    "owner: not good tax",
    "Canada":      "owner: not good tax",
    "Switzerland": "owner: not good tax",
    "Austria":     "owner: owning a home there can trigger tax residency",
    "Hungary":     "owner: tax too high",
}
NONRESIDENT_SAFE = "owner: plans <90 days/yr, assumed non-resident"
OWNER_TIER1 = {"Japan": NONRESIDENT_SAFE, "USA": NONRESIDENT_SAFE, "Italy": NONRESIDENT_SAFE}
HOME_BASE = {"Thailand"}
# The owner's featured island markets (the 🏝 Featured Islands chips in index.html).
# Tier 1 whatever the numbers say; each note states the catch.
OWNER_FEATURED_ISLANDS = {
    "Mauritius":    "owner: featured island (foreign income taxed only if remitted; foreigners buy through approved schemes)",
    "Seychelles":   "owner: featured island (territorial income tax, but ~17.5% to buy as a foreigner with Government sanction)",
    "Cook Islands": "owner: featured island (leasehold only for foreigners; residents taxed on worldwide income)",
    "Vanuatu":      "owner: featured island (no income tax; 75-yr leases only)",
    "Grenada":      "owner: featured island (10% Alien Landholding Licence unless bought through an approved CBI project; "
                    "residents taxed on worldwide income)",
    "St. Lucia":    "owner: featured island (Alien Landholding Licence + 2% stamp duty, or the CBI real-estate route; "
                    "residents taxed on worldwide income)",
}
TIER1_ISLANDS = {
    **OWNER_FEATURED_ISLANDS,
    "Bermuda": "owner: Tier 1 island (restricted inventory and non-Bermudian licence fees)",
    "British Virgin Islands": "Tier 1 island: zero personal income tax, non-belongers need a landholding licence",
}
CAVEAT = "⚠ "
# the owner holds an EU passport: no foreign-buyer surcharge or non-EU limits here
EU = {"Austria", "Belgium", "Bulgaria", "Croatia", "Cyprus", "Czechia", "Denmark", "Estonia", "Finland",
      "France", "Germany", "Greece", "Hungary", "Ireland", "Italy", "Latvia", "Lithuania", "Luxembourg",
      "Malta", "Netherlands", "Poland", "Portugal", "Romania", "Slovakia", "Slovenia", "Spain", "Sweden"}
# not in countries.json yet; rough, territorial systems (foreign income not taxed)
MANUAL = {
    "Nicaragua":   "rough/manual: territorial, foreign income not taxed",
    "Belize":      "rough/manual: territorial, foreign income not taxed",
    "El Salvador": "rough/manual: territorial, foreign income not taxed",
    "Honduras":    "rough/manual: territorial, foreign income not taxed",
}

RULES = [
    f"Tier 1 if income_tax.abroad <= {MAX_ABROAD} AND tax.total10 < {MAX_TOTAL10} AND tax.foreign < {MAX_FOREIGN} AND not owner Tier 2",
    "owner Tier 2 (always): " + "; ".join(f"{k} ({v})" for k, v in sorted(OWNER_TIER2.items())),
    "owner Tier 1 (always): " + "; ".join(f"{k} ({v})" for k, v in sorted(OWNER_TIER1.items())),
    "EU passport: foreign-buyer surcharges ignored in EU member states",
    "home base (Tier 1 always, foreign income only taxed if remitted): " + ", ".join(sorted(HOME_BASE)),
    "owner featured islands (Tier 1 always; numbers that would fail stay in the reasons with ⚠): "
    + ", ".join(OWNER_FEATURED_ISLANDS),
    "Bermuda: Tier 1 with foreign licence and holding cost warnings",
    "British Virgin Islands: Tier 1 with the foreign-buyer surcharge shown as a caveat",
    "manual Tier 1, rough (territorial, not in countries.json): " + ", ".join(sorted(MANUAL)),
    "any other country missing from countries.json: Tier 2, unrated - needs review",
]


def _num(v):
    return v if isinstance(v, (int, float)) else None


def _pct(v):
    return f"{v:g}%"


def _home_reason(name):
    return "home base: foreign income only taxed if remitted into " + name


def _stats_entry(name):
    """A countries.json-shaped entry from country_stats.py's tables, or None."""
    try:
        from . import country_stats
    except ImportError:
        import country_stats
    if name not in country_stats.TAX:
        return None
    t = country_stats.TAX[name]
    return {"tax": dict(t, total10=round(t["purchase"] + t["foreign"] + 10 * t["annual"], 1)),
            "income_tax": country_stats.INCOME.get(name) or {}, "residency": country_stats.RES.get(name) or {}}


def classify(name, c):
    """Tier entry for one country. c is its countries.json entry, or None."""
    if c is None and (name in TIER1_ISLANDS or name == "Barbados"):
        c = _stats_entry(name)
    if c is None:
        abroad = None
        if name in OWNER_TIER2:
            tier, reasons = 2, [OWNER_TIER2[name]]
        elif name in OWNER_TIER1:
            tier, reasons = 1, [OWNER_TIER1[name]]
        elif name in HOME_BASE:
            tier, reasons = 1, [_home_reason(name)]
        elif name in TIER1_ISLANDS:
            tier, reasons = 1, [TIER1_ISLANDS[name], CAVEAT + "tax metadata missing"]
        elif name in MANUAL:
            abroad = 0
            tier, reasons = 1, [MANUAL[name], "0% on foreign income if resident"]
        else:
            tier, reasons = 2, ["unrated - needs review"]
        return dict(tier=tier, label=LABELS[tier], reasons=reasons,
                    abroad=abroad, total10=None, foreign=None, residency_days=None, home_kind=None)
    tax, inc, res = c.get("tax") or {}, c.get("income_tax") or {}, c.get("residency") or {}
    abroad, total10, foreign = _num(inc.get("abroad")), _num(tax.get("total10")), _num(tax.get("foreign"))
    fails, oks = [], []
    forced1 = name in OWNER_TIER1 or name in HOME_BASE   # Tier 1 whatever the numbers say
    if name in EU:
        if foreign:
            if total10 is not None:
                total10 = round(total10 - foreign, 1)
            oks.append(f"EU passport: no {_pct(foreign)} foreign-buyer surcharge")
            foreign = 0
        elif "non-EU" in (tax.get("note") or "") or name in OWNER_TIER1:
            oks.append("EU passport: non-EU buyer limits don't apply")
    if name in OWNER_TIER1:
        oks.insert(0, OWNER_TIER1[name])
        if abroad:
            oks.append(f"({_pct(abroad)} on foreign income only if resident)")
    elif name in HOME_BASE:
        oks.append(_home_reason(name))
    elif abroad is None:
        fails.append("foreign-income tax unknown")
    elif abroad <= MAX_ABROAD:
        oks.append(f"{_pct(abroad)} on foreign income if resident")
    else:
        fails.append(f"{_pct(abroad)} on foreign income if resident")
    if total10 is None:
        fails.append("purchase/holding tax unknown")
    elif total10 < MAX_TOTAL10 or forced1:
        oks.append(f"{_pct(total10)} purchase + 10 yrs holding tax")
    else:
        fails.append(f"{_pct(total10)} purchase + 10 yrs holding tax (limit < {MAX_TOTAL10}%)")
    if foreign is None:
        fails.append("foreign-buyer surcharge unknown")
    elif foreign < MAX_FOREIGN or forced1:
        if foreign:
            oks.append(f"{_pct(foreign)} foreign-buyer surcharge")
    else:
        fails.append(f"{_pct(foreign)} foreign-buyer surcharge")
    if name in OWNER_TIER2:
        tier, reasons = 2, [OWNER_TIER2[name]] + fails
    elif forced1:
        # an unknown number never demotes an owner override or the home base
        tier, reasons = 1, oks
    elif name in TIER1_ISLANDS:
        # Tier 1 by the owner's call, with every failing number kept as a caveat
        tier, reasons = 1, [TIER1_ISLANDS[name]] + oks + [CAVEAT + f for f in fails]
    elif fails:
        tier, reasons = 2, fails
    else:
        tier, reasons = 1, oks
    if name in ("Barbados", "Dominican Republic") and inc.get("note"):
        reasons.append(inc["note"])
    return dict(tier=tier, label=LABELS[tier], reasons=reasons, abroad=abroad, total10=total10,
                foreign=foreign, residency_days=res.get("days"), home_kind=(res.get("home") or {}).get("kind"))


_cache = {}


def load_countries(path=COUNTRIES):
    if path not in _cache:
        with open(path) as f:
            _cache[path] = json.load(f)["countries"]
    return _cache[path]


def info_for(country, countries=None):
    countries = load_countries() if countries is None else countries
    return classify(country, countries.get(country))


def tier_for(country, countries=None):
    """1 = Top List (tax-advantaged), 2 = Secondary (higher-tax)."""
    return info_for(country, countries)["tier"]


def annotate_rows(rows, countries=None):
    """Set row["tt"] = 1 | 2 from the row's country ("cf"). Returns rows."""
    countries = load_countries() if countries is None else countries
    tiers = {}
    for r in rows:
        cf = r.get("cf")
        if cf not in tiers:
            tiers[cf] = tier_for(cf, countries)
        r["tt"] = tiers[cf]
    return rows


def build(countries, rows):
    n = Counter(r.get("cf") or None for r in rows)
    unnamed_rows = n.pop(None, 0)
    # every explicit override is listed, even with 0 rows: the page can add listings
    # (saved plots, local additions) for a country the generator never saw, and a
    # country missing from this file falls back to Tier 2 in tax_tiers.js
    overrides = set(OWNER_TIER1) | set(OWNER_TIER2) | HOME_BASE | set(MANUAL) | set(TIER1_ISLANDS)
    names = sorted(set(countries) | overrides | set(n))
    out = {}
    for name in names:
        e = classify(name, countries.get(name))
        e["rows"] = n.get(name, 0)
        out[name] = e
    counts = {"tier1_rows": sum(e["rows"] for e in out.values() if e["tier"] == 1),
              "tier2_rows": unnamed_rows + sum(e["rows"] for e in out.values() if e["tier"] == 2)}
    return {"schema": "tax_tiers_v1", "built": datetime.date.today().isoformat(), "rules": RULES,
            "labels": {str(k): v for k, v in LABELS.items()},
            "owner_tier2": sorted(OWNER_TIER2), "owner_tier1": sorted(OWNER_TIER1),
            "home_base": sorted(HOME_BASE), "featured_islands": list(OWNER_FEATURED_ISLANDS), "eu": sorted(EU),
            "tier1_islands": list(TIER1_ISLANDS), "countries": out, "counts": counts}


def dumps(doc):
    """JSON with one line per country, so daily diffs stay readable."""
    one = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    head = {k: v for k, v in doc.items() if k != "countries"}
    lines = [f" {one(k)}:{one(v)}" for k, v in head.items()]
    rows = ",\n".join(f"  {one(k)}:{one(v)}" for k, v in doc["countries"].items())
    lines.append(' "countries":{\n' + rows + "\n }")
    return "{\n" + ",\n".join(lines) + "\n}\n"


def _same_file(a, b):
    if os.path.exists(a) and os.path.exists(b):
        return os.path.samefile(a, b)
    return os.path.realpath(a) == os.path.realpath(b)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--countries", default=COUNTRIES)
    ap.add_argument("--listings", default=LISTINGS)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    # never write over an input (or the default listings/countries files)
    for target in (a.out, a.out + ".tmp"):
        for name, src in (("--listings", a.listings), ("--countries", a.countries),
                          ("docs/listings.json", LISTINGS), ("docs/countries.json", COUNTRIES)):
            if _same_file(target, src):
                ap.error(f"--out {a.out} would overwrite {name} ({src})")
    rows = shards.read_json(a.listings, default=[])   # the shards for docs/listings.json; missing -> []
    doc = build(load_countries(a.countries), rows)
    # write a temp file and swap it in, so a failed run never leaves a truncated file
    text = dumps(doc)
    tmp = a.out + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, a.out)
    c = doc["countries"]
    for t in (1, 2):
        names = sorted((k for k, e in c.items() if e["tier"] == t), key=lambda k: -c[k]["rows"])
        print(f"tier {t}: " + ", ".join(f"{k} {c[k]['rows']}" for k in names), file=sys.stderr)
    rel = os.path.relpath(a.out, ROOT)
    print(f"wrote {os.path.basename(a.out) if rel.startswith('..') else rel}: {doc['counts']}", file=sys.stderr)


if __name__ == "__main__":
    main()
