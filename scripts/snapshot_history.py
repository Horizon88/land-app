"""Snapshot pipeline: track first_seen date + price history per listing URL.

Runs after all scrapers/merges finish. Reads the listings (docs/shards via
shards.read_json on docs/listings.json) + data/history.json,
updates history for every URL in current listings:
  - if URL is new -> record today as first_seen
  - if the asking price changed vs the latest history entry -> append (date, usd, lp, cur).
    Prices are compared in the listing's own currency, so exchange-rate moves on
    yen / baht / euro listings don't show up as fake price cuts.
  - if URL disappeared -> mark delisted (do NOT delete — it may be sold or withdrawn)

Then enriches listings.json with derived fields:
  - first_seen  (ISO date)
  - days_on_market: the larger of what the source reports (dom_src, e.g. Redfin's
    MLS days on market) and the days since we first saw it
  - price_drops: list of {date, from, to, pct}
  - total_drop_pct (cumulative drop from the first price we saw)
  - drop_30d_pct (net asking-price cut in the last 30 days, if positive)

Distress (forced-sale) points from time on market and price drops, replacing the
points this script added on its previous run, so re-running never double-counts:
  - on market >= 90d  -> +8,  >= 180d -> +18,  >= 365d -> +30
  - price drop >= 5%  -> +8,  >= 10%  -> +18,  >= 20%  -> +30
Capped at 100.

Usage: python3 scripts/snapshot_history.py [--date YYYY-MM-DD] [--listings FILE]
  --date / --listings replay an old copy of listings.json (from git) into the
  history only, to backfill first_seen and price changes. FILE is a plain JSON
  array (e.g. `git show REV:docs/listings.json` from an older commit), or a
  listings.json with a shards/manifest.json beside it (a newer commit's
  docs/shards checked out next to it), which is read from those shards.
"""
import json, os, sys
from datetime import date, timedelta
from urllib.parse import urlparse

if __package__:
    from . import shards
else:
    import shards

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LIST = os.path.join(ROOT, "docs", "listings.json")
HIST = os.path.join(ROOT, "data", "history.json")
OURS = ("on-market ≥", "price dropped ")       # breakdown labels this script owns

def load_json(p, default):
    if not os.path.exists(p): return default
    try: return shards.read_json(p)
    except Exception: return default

def num(x):
    try: return float(str(x).replace(",", ""))
    except Exception: return None

FAZWAZ_HOSTS = ("fazwaz.com", "fazwaz.id")   # the listing domains the FazWaz scrapers emit

def is_fazwaz(u):
    try: host = (urlparse(u or "").hostname or "").lower()
    except ValueError: return False
    return any(host == d or host.endswith("." + d) for d in FAZWAZ_HOSTS)

def same_price(a, r):
    """Is the listing's current price the same as history entry a?"""
    cur = r.get("cur") or ""
    if a.get("cur") == cur and num(a.get("lp")) and num(r.get("lp")):
        return num(a["lp"]) == num(r["lp"])
    # FazWaz rows used to store the title's dollar figure as USD. The search
    # JSON-LD price is THB, converted at 36. A gap under 15% is that old
    # exchange basis (the titles were nearer 33), not a seller cutting the price.
    fazwaz = is_fazwaz(r.get("u"))
    if fazwaz and {a.get("cur"), cur} == {"USD", "THB"} and a.get("usd") and r.get("usd"):
        gap = abs(a["usd"] - r["usd"]) / max(a["usd"], r["usd"])
        if gap < 0.15:
            return True
    return a.get("usd") == r.get("usd")

def native_drop(a, b):
    """% drop from entry a to b in the listing's currency (None if not a drop)."""
    if a.get("cur") == b.get("cur") and num(a.get("lp")) and num(b.get("lp")):
        x, y = num(a["lp"]), num(b["lp"])
    else:
        x, y = a.get("usd"), b.get("usd")
    if x and y and y < x: return round((x - y) / x * 100, 1)
    return None

def update(hist, listings, today):
    new_urls = changes = 0
    seen = set()
    for r in listings:
        u = r.get("u")
        if not u: continue
        seen.add(u)
        entry = {"date": today, "usd": r.get("usd"), "lp": r.get("lp") or str(r.get("usd") or ""), "cur": r.get("cur", "")}
        h = hist.get(u)
        if not h:
            hist[u] = {"first_seen": today, "last_seen": today, "history": [entry]}
            new_urls += 1
            continue
        if today < h["first_seen"]: continue          # replaying an older snapshot than we hold
        h["last_seen"] = max(h.get("last_seen", today), today)
        h.pop("delisted", None)
        last = h["history"][-1] if h["history"] else None
        if not last or not same_price(last, r):
            h["history"].append(entry); changes += 1
    for u, h in hist.items():
        if u not in seen and not h.get("delisted") and h.get("last_seen", "") < today:
            h["delisted"] = today
    return new_urls, changes

def recent_cut(entries, watch, row, start, today):
    """Net cut since the ask in effect 30 days ago (or first observation).
    Never annualize short histories, add individual drops or compare currencies.
    """
    cur = row.get("cur") or "USD"
    current = num(row.get("lp")) or (num(row.get("usd")) if cur == "USD" else None)
    if not current or current <= 0:
        return 0

    def native_price(event):
        if (event.get("cur") or "USD") != cur:
            return None
        return num(event.get("lp")) or (num(event.get("usd")) if cur == "USD" else None)

    def baseline(events, watched):
        base = None
        last = None
        for event in events:
            if not isinstance(event, dict):
                continue
            day = event.get("date")
            if not isinstance(day, str) or day > today:
                continue
            price = num(event.get("price")) if watched else native_price(event)
            if event.get("event") == "Off market" or not price or price <= 0:
                base = last = None
                continue
            if day <= start or base is None:
                base = price
            last = price
        return base if last == current else None

    base = baseline(entries, False)
    # A watch can predate our first snapshot. Use only a matching active
    # native ask, never splice unknown watch currencies into the snapshot.
    if (not base or len(entries) < 2) and watch.get("cur") == cur:
        base = baseline(watch.get("history") or [], True)
    if base and base > current >= base * .3:  # larger changes are likely corrections
        return round(100 * (1 - current / base), 1)
    return 0


def enrich(hist, listings, today, watches=None):
    t = date.fromisoformat(today)
    start = (t - timedelta(days=30)).isoformat()
    changed = 0
    for r in listings:
        r.pop("drop_30d_pct", None)
        h = hist.get(r.get("u"))
        if not h: continue
        r["first_seen"] = h["first_seen"]
        ours = (t - date.fromisoformat(h["first_seen"])).days
        dom = max(ours, int(r.get("dom_src") or 0))
        r["days_on_market"] = dom
        e = h["history"]
        watch = (watches or {}).get(r.get("u")) or {}
        if len(e) > 1 or watch:
            cut = recent_cut(e, watch, r, start, today)
            if cut:
                r["drop_30d_pct"] = cut
        drops = []
        for a, b in zip(e, e[1:]):
            pct = native_drop(a, b)
            if pct: drops.append({"date": b["date"], "from": a.get("usd"), "to": b.get("usd"), "pct": pct})
        r["price_drops"] = drops
        r["total_drop_pct"] = (native_drop(e[0], e[-1]) or 0) if drops else 0
        # distress: take off the points this script added last time, then add today's
        bd = list(r.get("distress_breakdown") or [])
        base = (r.get("distress") or 0) - sum(p for lbl, p in bd if str(lbl).startswith(OURS))
        bd = [x for x in bd if not str(x[0]).startswith(OURS)]
        add = []
        if dom >= 365: add.append(["on-market ≥365d", 30])
        elif dom >= 180: add.append(["on-market ≥180d", 18])
        elif dom >= 90: add.append(["on-market ≥90d", 8])
        tdp = r["total_drop_pct"]
        if tdp >= 20: add.append([f"price dropped {tdp}%", 30])
        elif tdp >= 10: add.append([f"price dropped {tdp}%", 18])
        elif tdp >= 5: add.append([f"price dropped {tdp}%", 8])
        new = min(100, max(0, base) + sum(p for _, p in add))
        if new != (r.get("distress") or 0):
            r["distress"] = new; changed += 1
        if bd or add: r["distress_breakdown"] = bd + add
        else: r.pop("distress_breakdown", None)
    return changed

def main():
    args = sys.argv[1:]
    today = args[args.index("--date") + 1] if "--date" in args else date.today().isoformat()
    path = args[args.index("--listings") + 1] if "--listings" in args else LIST
    listings = shards.read_json(path)
    hist = load_json(HIST, {})
    n, c = update(hist, listings, today)
    os.makedirs(os.path.dirname(HIST), exist_ok=True)
    json.dump(hist, open(HIST, "w"), ensure_ascii=False, separators=(",", ":"))
    print(f"history {today}: {len(hist)} URLs tracked, +{n} new, {c} price changes", file=sys.stderr)
    if path == LIST:
        watches = load_json(os.path.join(ROOT, "docs", "price_watch.json"), {}).get("watches")
        ch = enrich(hist, listings, today, watches)
        # Cuts, age and distress changed since cleanup. Refresh both feeds together.
        from rank_listings import write_ranked
        write_ranked(listings, LIST)
        print(f"enriched {len(listings)} listings; distress changed on {ch}", file=sys.stderr)

if __name__ == "__main__":
    main()
