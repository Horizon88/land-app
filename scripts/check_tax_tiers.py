"""Checks for scripts/tax_tiers.py. Plain asserts; exits non-zero on failure.

Usage: python3 scripts/check_tax_tiers.py
"""
import json, os, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tax_tiers as tt

countries = tt.load_countries()

# owner's calls
for c in ("Portugal", "Canada", "Switzerland"):
    e = tt.info_for(c)
    assert e["tier"] == 2, (c, e)
    assert e["reasons"][0] == "owner: not good tax", (c, e)
assert tt.info_for("Austria")["tier"] == 2
assert tt.tier_for("Thailand") == 1
for c in ("Italy", "Japan", "USA"):
    e = tt.info_for(c)
    assert e["tier"] == 1, (c, e)
    assert e["reasons"][0] == tt.NONRESIDENT_SAFE, (c, e)

# a zero-foreign-income-tax, low-cost country passes on the numbers alone
fake = {"Lowtaxia": {"tax": {"purchase": 2, "foreign": 0, "annual": 0.1, "total10": 3.0},
                     "income_tax": {"top": 20, "abroad": 0}, "residency": {"days": 183, "home": {"kind": "soft"}}}}
assert tt.tier_for("Lowtaxia", fake) == 1
for k, v in (("abroad", 21), ("total10", 14), ("foreign", 8)):
    bad = json.loads(json.dumps(fake))
    (bad["Lowtaxia"]["income_tax"] if k == "abroad" else bad["Lowtaxia"]["tax"])[k] = v
    assert tt.tier_for("Lowtaxia", bad) == 2, (k, v)
# EU passport: an EU state's foreign-buyer surcharge does not count, elsewhere it does
eu = json.loads(json.dumps(fake["Lowtaxia"]))
eu["tax"].update(foreign=10, total10=13.0)
assert tt.tier_for("Poland", {"Poland": eu}) == 1
assert tt.info_for("Poland", {"Poland": eu})["total10"] == 3.0
assert tt.tier_for("Lowtaxia", {"Lowtaxia": eu}) == 2
for c in ("Costa Rica", "Georgia", "Panama", "Vanuatu", "Cyprus", "Poland", "Romania"):
    assert tt.tier_for(c) == 1, c

# missing from countries.json
for c in ("Italy", "Japan", "USA", "Thailand"):
    without_country = countries.copy()
    without_country.pop(c, None)
    e = tt.build(without_country, [{"cf": c}])["countries"][c]
    assert e["tier"] == tt.tier_for(c, without_country) == 1, (c, e)
    assert e["reasons"][0] == tt.info_for(c)["reasons"][0], (c, e)
    assert e["abroad"] is e["total10"] is e["foreign"] is None, (c, e)
for c, reason in tt.OWNER_TIER2.items():
    e = tt.info_for(c, {})
    assert e["tier"] == 2 and e["reasons"] == [reason], (c, e)
assert tt.tier_for("Atlantis") == 2
assert tt.info_for("Atlantis")["reasons"] == ["unrated - needs review"]
for c in tt.MANUAL:
    assert c not in countries, c
    assert tt.tier_for(c) == 1, c

# partial metadata never demotes an owner Tier 1 country or the home base
for c in ("Thailand", "Japan", "USA", "Italy"):
    assert c in countries, c
    variants = {"no tax": lambda e: e.pop("tax", None),
                "no tax.foreign": lambda e: (e.get("tax") or {}).pop("foreign", None),
                "no tax.total10": lambda e: (e.get("tax") or {}).pop("total10", None),
                "no income_tax.abroad": lambda e: (e.get("income_tax") or {}).pop("abroad", None)}
    for what, drop in variants.items():
        partial = json.loads(json.dumps(countries[c]))
        drop(partial)
        e = tt.info_for(c, {c: partial})
        assert e["tier"] == 1, (c, what, e)
        assert not any("unknown" in r for r in e["reasons"]), (c, what, e)
        assert tt.build({c: partial}, [{"cf": c}])["counts"] == {"tier1_rows": 1, "tier2_rows": 0}, (c, what)
# the same gap still demotes an ordinary country
partial = json.loads(json.dumps(fake["Lowtaxia"]))
partial["tax"].pop("foreign")
assert tt.info_for("Lowtaxia", {"Lowtaxia": partial})["reasons"] == ["foreign-buyer surcharge unknown"]

# the owner Tier 1 reason is worded as the owner's assumption, not a guarantee
assert "assumed" in tt.NONRESIDENT_SAFE and "safe" not in tt.NONRESIDENT_SAFE

# index.html: the Tax selector starts disabled and is bound only after `state` exists
html = open(os.path.join(tt.ROOT, "docs", "index.html"), encoding="utf-8").read()
assert '<select id="taxTier" disabled>' in html
assert html.count("TaxTiers.bind(") == 1
assert html.index("const state = {") < html.index("TaxTiers.bind("), "TaxTiers.bind before state: changing Tax at startup throws"
assert html.index("TaxTiers.ready") < html.index("const state = {")
js = open(os.path.join(tt.ROOT, "docs", "tax_tiers.js"), encoding="utf-8").read()
assert "sel.disabled = false" in js

# Listings without a country are unrated and still count toward Secondary.
unnamed = [{}, {"cf": None}, {"cf": ""}]
assert all(r["tt"] == 2 for r in tt.annotate_rows(unnamed, {}))
counts = tt.build({}, unnamed)["counts"]
assert counts == {"tier1_rows": 0, "tier2_rows": len(unnamed)}, counts
assert sum(counts.values()) == len(unnamed)

# every listing country gets a tier
path = os.path.join(tt.ROOT, "docs", "listings.json")
if os.path.exists(path):
    rows = json.load(open(path))
    sample = [dict(cf=cf) for cf in {r.get("cf") for r in rows}]
    tt.annotate_rows(sample)
    assert sample and all(r["tt"] in (1, 2) for r in sample)
    built = tt.build(countries, rows)
    assert all(r["cf"] in built["countries"] for r in rows if r.get("cf"))
    assert built["counts"]["tier1_rows"] + built["counts"]["tier2_rows"] == len(rows)
else:
    print("docs/listings.json missing: skipped the listings check", file=sys.stderr)
    rows = []

# docs/tax_tiers.json round-trips
with tempfile.TemporaryDirectory() as d:
    out = os.path.join(d, "tax_tiers.json")
    lst = os.path.join(d, "listings.json")
    json.dump([{"cf": "Thailand"}, {"cf": "Canada"}, {"cf": "Atlantis"}], open(lst, "w"))
    tt.main(["--listings", lst, "--out", out])
    doc = json.load(open(out))
    assert set(os.listdir(d)) == {"tax_tiers.json", "listings.json"}, os.listdir(d)
    assert doc == json.loads(tt.dumps(doc))
    assert doc == tt.build(countries, [{"cf": "Thailand"}, {"cf": "Canada"}, {"cf": "Atlantis"}])
    assert doc["schema"] == "tax_tiers_v1"
    assert doc["counts"] == {"tier1_rows": 1, "tier2_rows": 2}
    assert doc["owner_tier1"] == ["Italy", "Japan", "USA"]
    for name, e in doc["countries"].items():
        assert e["tier"] == tt.tier_for(name), name
        assert set(e) >= {"tier", "label", "reasons", "abroad", "total10", "foreign", "residency_days", "home_kind"}

committed = os.path.join(tt.ROOT, "docs", "tax_tiers.json")
if os.path.exists(committed):
    doc = json.load(open(committed))
    assert doc["schema"] == "tax_tiers_v1"
    for name, e in doc["countries"].items():
        assert e["tier"] == tt.tier_for(name), ("docs/tax_tiers.json is stale, rerun scripts/tax_tiers.py", name)

print("check_tax_tiers: ok")
