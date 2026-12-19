"""Offline check of the Thai daily completeness guards, on synthetic data (no network, no repo files touched).

  python3 scripts/check_th_guards.py

Accepted: the 2026-12-15 shape (PropertyHub pages that repeat cards, a few cards without coordinates;
DotProperty a few listings short of the count). Refused: a page that did not load, an empty answer,
a real gap, a detail lookup that gives no coordinates at all.
"""
import builtins, json, os, runpy, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dotproperty_scrape as dp
import propertyhub_th_scrape as ph
import th_daily
import shards

FAILS = []

def check(name, cond, detail=""):
    print(f"{'ok  ' if cond else 'FAIL'} {name}" + (f"  ({detail})" if detail else ""))
    if not cond:
        FAILS.append(name)

# ---------- PropertyHub ----------

def card(i):
    return {"id": str(100000 + i), "slug": f"land-{i}", "title": "Land", "propertyType": "LAND",
            "postType": "FOR_SALE", "address": "Mueang", "price": {"forSale": {"price": 2_000_000}},
            "landAndHouseInformation": {"squareWaInTotal": 400}, "createdAt": "2026-06-01"}

def ph_search(listed, per_page=200, repeat_on_first_sweep=0, repeat_always=0, empty_from_page=None, block=False):
    """A fake search_page. Page 2 repeats `repeat` cards from page 1 instead of the ones it should hold."""
    cards = [card(i) for i in range(listed)]
    pages = max(1, -(-listed // per_page))
    calls = {"n": 0}
    def fetch(code, page):
        if block:
            raise RuntimeError("HTTP Error 403: Forbidden")
        calls["n"] += 1
        sweep = (calls["n"] - 1) // pages
        if empty_from_page and page >= empty_from_page:
            return [], listed, pages
        batch = cards[(page - 1) * per_page: page * per_page]
        rep = repeat_always or (repeat_on_first_sweep if sweep == 0 else 0)
        if page == 2 and rep:
            batch = cards[per_page - rep: per_page] + batch[rep:]
        return batch, listed, pages
    return fetch

def ph_points(no_coord=0):
    def fp(lid):
        return None if int(lid) - 100000 < no_coord else (18.0, 99.9)
    return fp

rows, h = ph.scrape_one(57, "Chiang Rai", ph_points(), ph_search(277, repeat_on_first_sweep=23))
check("PropertyHub: page 2 repeats 23 cards once, the next sweep fills them", "error" not in h and h["seen"] == 277, h)

rows, h = ph.scrape_one(57, "Chiang Rai", ph_points(), ph_search(277, repeat_always=23))
check("PropertyHub: 23 of 277 never turn up (drift every sweep) is merged with a warning",
      "error" not in h and h.get("warn") and len(rows) == 254, h)

rows, h = ph.scrape_one(57, "Chiang Rai", ph_points(no_coord=23), ph_search(277))
nopt = [r for r in rows if r["lat"] is None]
check("PropertyHub: 23 of 277 without coordinates is merged, those rows carry no point",
      "error" not in h and len(rows) == 277 and len(nopt) == 23, h)

rows, h = ph.scrape_one(57, "Chiang Rai", ph_points(), ph_search(277, block=True))
check("PropertyHub refuses: search blocked (403)", "error" in h, h.get("error"))

rows, h = ph.scrape_one(57, "Chiang Rai", ph_points(), ph_search(277, empty_from_page=2))
check("PropertyHub refuses: page 2 of 2 came back empty (200 of 277)", "error" in h, h.get("error"))

rows, h = ph.scrape_one(57, "Chiang Rai", ph_points(), ph_search(277, empty_from_page=1))
check("PropertyHub refuses: 0 rows for a province that lists 277", "error" in h, h.get("error"))

rows, h = ph.scrape_one(57, "Chiang Rai", ph_points(no_coord=277), ph_search(277))
check("PropertyHub refuses: no coordinates at all (detail lookup down)", "error" in h, h.get("error"))

rows, h = ph.scrape_one(85, "Ranong", ph_points(), ph_search(4, empty_from_page=1))
check("PropertyHub refuses: 0 of 4 in a small province", "error" in h, h.get("error"))

# the merge keeps the held point for a no-coordinate row and drops one it has never placed
with tempfile.TemporaryDirectory() as d:
    raw = [dict(r) for r in ph.scrape_one(57, "Chiang Rai", ph_points(no_coord=3), ph_search(10))[0]]
    held_url = raw[0]["url"]
    listings = [{"u": held_url, "rb": "src:propertyhub-th+acc+16", "lat": 19.9, "lon": 99.8, "r": 1}]
    paths = {"/tmp/propertyhub_th.json": os.path.join(d, "raw.json"),
             os.path.join(os.path.dirname(HERE), "docs", "listings.json"): os.path.join(d, "listings.json")}
    json.dump(raw, open(paths["/tmp/propertyhub_th.json"], "w"))
    json.dump(listings, open(os.path.join(d, "listings.json"), "w"))
    real_open = builtins.open
    builtins.open = lambda p, *a, **k: real_open(paths.get(os.path.abspath(p) if not str(p).startswith("/tmp/") else p, p), *a, **k)
    # the repo's docs/listings.json goes to the shard store, which open() redirection can't reach:
    # aim the store at this temp folder so the merge treats the path as a plain file
    real_store, shards.STORE = shards.STORE, shards.Store(d)
    try:
        runpy.run_path(os.path.join(HERE, "propertyhub_th_merge.py"), run_name="__main__")
    finally:
        builtins.open = real_open
        shards.STORE = real_store
    out = {r["u"]: r for r in json.load(open(os.path.join(d, "listings.json")))}
    check("PropertyHub merge: a no-coordinate row keeps the held point, an unplaced one is dropped",
          len(out) == 8 and (out[held_url]["lat"], out[held_url]["lon"]) == (19.9, 99.8), f"{len(out)} rows")

# ---------- DotProperty ----------

def dp_fetch(listed, found=None, fail_page=None, fail_first=False):
    """A fake fetch_list. `found` unique urls spread over the pages; the rest are repeats (drift)."""
    found = listed if found is None else found
    urls = [f"https://www.dotproperty.co.th/en/land-{i % found}" for i in range(listed)]
    extra = [f"https://www.dotproperty.co.th/en/land-new-{i}" for i in range(found - listed)]
    def fetch(url):
        page = int(url.split("page=")[1]) if "page=" in url else 1
        if fail_first or page == fail_page:
            return None
        items = [{"item": {"url": u, "name": "Land 1 rai", "offers": {"price": "1000000"},
                           "about": {"geo": {"latitude": 8.0, "longitude": 98.9}}}}
                 for u in urls[(page - 1) * 30: page * 30] + (extra if page == 1 else [])]
        return items, listed
    return fetch

for prov, listed, found in (("Krabi", 526, 523), ("Phuket", 1524, 1522), ("Phang-Nga", 605, 599), ("Prachuap-Khiri-Khan", 1326, 1325)):
    h = dp.scrape_province(prov, {}, dp_fetch(listed, found), pause=0)
    check(f"DotProperty: {prov} {found} of {listed} (2026-12-15) is merged with a warning", "error" not in h and h.get("warn"), h)

h = dp.scrape_province("Krabi", {}, dp_fetch(526, 530), pause=0)
check("DotProperty: more than listed (added mid-scrape) is fine", "error" not in h, h)

h = dp.scrape_province("Krabi", {}, dp_fetch(526, fail_first=True), pause=0)
check("DotProperty refuses: first page did not load", "error" in h, h.get("error"))

h = dp.scrape_province("Phuket", {}, dp_fetch(1524, fail_page=30), pause=0)
check("DotProperty refuses: page 30 of 51 did not load", "error" in h, h.get("error"))

h = dp.scrape_province("Phuket", {}, dp_fetch(1524, 1400), pause=0)
check("DotProperty refuses: 1400 of 1524 (8% short)", "error" in h, h.get("error"))

h = dp.scrape_province("Satun", {}, dp_fetch(14, 12), pause=0)
check("DotProperty refuses: 12 of 14 in a small province", "error" in h, h.get("error"))

# ---------- th_daily: what the scrape health decides ----------

def daily(detail, rows, held=100):
    with tempfile.TemporaryDirectory() as d:
        th_daily.LIST = os.path.join(d, "listings.json")
        tmp, hf = os.path.join(d, "scrape.json"), os.path.join(d, "health.json")
        json.dump([{"u": f"h{i}", "rb": "src:x+acc"} for i in range(held)], open(th_daily.LIST, "w"))
        def run(script, timeout):
            if script == "scrape":
                json.dump([{"u": f"n{i}"} for i in range(rows)], open(tmp, "w"))
                json.dump(detail, open(hf, "w"))
            else:
                json.dump([{"u": f"n{i}", "rb": "src:x+acc"} for i in range(rows)], open(th_daily.LIST, "w"))
            return True, 0, "merged: done"
        th_daily.run = run
        return th_daily.scrape_and_merge("x", "scrape", "merge", tmp, "src:x", hf)

h = daily({"Krabi": {"listed": 526, "found": 523, "warn": "3 of 526 listed not found (within drift)"}}, 120)
check("th_daily merges a scrape whose only gaps are drift, and names them", h["status"] == "ok" and "drift" in h["note"], h["note"])
h = daily({"Krabi": {"error": "page 3 of 18 did not load"}}, 120)
check("th_daily refuses a province with an error", h["status"] == "incomplete", h["note"])
h = daily({"Krabi": {"listed": 0}}, 0)
check("th_daily refuses 0 rows", h["status"] == "blocked", h["note"])
h = daily({"Krabi": {"listed": 50}}, 50)
check("th_daily refuses a big drop against what it holds (50 vs 100)", h["status"] == "too few", h["note"])

print(f"\n{len(FAILS)} failed" if FAILS else "\nall checks passed")
sys.exit(1 if FAILS else 0)
