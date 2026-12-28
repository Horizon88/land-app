"""Merge DotProperty land into listings.json.

Dedups against existing inventory by geo+price (DotProperty syndicates a lot
of FazWaz listings — same plot, different URL). Scores like the other Thai
sources; days_on_market comes free from datePosted; distress from listing
age + description keywords.
"""
import json, math, re, statistics, sys
from datetime import date, datetime
from collections import Counter
from pathlib import Path
if __package__:
    from . import shards
    from .country_stats import FX_USD
    from .th_portals_scrape import THB_PER_USD
else:
    import shards
    from country_stats import FX_USD
    from th_portals_scrape import THB_PER_USD

PATH = Path(__file__).resolve().parents[1] / "docs" / "listings.json"

SIZE_TIERS = [(0.1,-25),(0.25,-12),(0.5,0),(1,6),(2.5,14),(5,22),(10,32),(25,44),(50,56),(100,68),(500,80),(float("inf"),92)]
def sb(ac):
    for t,b in SIZE_TIERS:
        if ac < t: return b
    return 92

COAST_TH_S = [
    (10.00,98.75),(9.50,98.36),(8.20,98.30),(7.90,98.30),
    (7.63,98.60),(7.30,99.10),(7.00,99.35),(6.65,99.65),(6.55,100.10),
    (7.20,100.60),(8.43,99.96),(9.50,100.00),(9.72,100.02),(9.75,100.03),
    (10.50,99.18),(11.50,99.20),(12.50,99.90),
]
def hav(a,b,c,d):
    R=6371; dl=math.radians(c-a); dlo=math.radians(d-b)
    h=math.sin(dl/2)**2+math.cos(math.radians(a))*math.cos(math.radians(c))*math.sin(dlo/2)**2
    return 2*R*math.asin(math.sqrt(h))

DISTRESS_PATS = [
    (r'urgent|ด่วน', 'urgent', 15), (r'must sell|quick sale', 'must-sell', 18),
    (r'reduced|price drop|ลดราคา', 'price-drop', 15), (r'below market', 'below-market', 15),
    (r'motivated', 'motivated', 18), (r'leaving|relocat|ย้าย', 'leaving', 12),
    (r'divorce', 'divorce', 15), (r'negotiab|ต่อรอง', 'negotiable', 8),
]

TODAY = date.today()
def dom_from(s):
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%fZ"):
        try:
            d = datetime.strptime(s, fmt).date()
            return max(0, (TODAY - d).days)
        except Exception:
            continue
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s or "")
    if m:
        try: return max(0, (TODAY - date(int(m[1]),int(m[2]),int(m[3]))).days)
        except Exception: return None
    return None

def price_fields(r):
    """Convert once, before the USD floor, deduplication and value scoring.

    Use the Thai portals' 36 THB/USD basis (also used by clean_listings)
    and country_stats' USD per native unit for other known currencies.
    Old price_thb dumps lost the currency and cannot safely be replayed.
    """
    cur = str(r.get("priceCurrency") or "").strip().upper()
    lp = str(r.get("price")).strip()
    try:
        amount = float(lp)
    except ValueError:
        return None
    if cur == "THB":
        baht, dollars = amount, amount / THB_PER_USD
    elif cur in FX_USD:
        dollars = amount * FX_USD[cur]
        baht = dollars * THB_PER_USD
    else:
        return None
    if not math.isfinite(baht) or baht <= 0:
        return None
    if isinstance(r["price"], float) and amount.is_integer():
        lp = str(int(amount))
    return {"cur": cur, "lp": lp, "usd": round(dollars), "baht": round(baht)}


def value_bonus(upm, med_upm):
    ratio = upm / med_upm if med_upm else 1
    return 10 if ratio<0.4 else 6 if ratio<0.7 else 3 if ratio<1.0 else 0 if ratio<1.5 else -3 if ratio<2.5 else -6


def make_row(r, price, med_upm):
    sqm = int(r["sqm"])
    lat, lng = r.get("lat"), r.get("lng")
    ac = round(sqm/4046.86, 3)
    raw_upm = price["usd"]/sqm
    upm = round(raw_upm, 3 if raw_upm<1 else (2 if raw_upm<10 else 1))

    rb = ["src:dotproperty"]
    score = 16; rb.append("acc+16")
    b = sb(ac); score += b; rb.append(f"size{'+' if b>=0 else ''}{b}")
    vb = value_bonus(upm, med_upm)
    if vb: score += vb; rb.append(f"val{'+' if vb>0 else ''}{vb}")

    coast_km = None
    if lat and lng:
        coast_km = round(min(hav(lat,lng,a,b) for a,b in COAST_TH_S), 2)
        if coast_km <= 0.5: score += 18; rb.append("beachfront+18")
        elif coast_km <= 2: score += 12; rb.append("coast≤2km+12")
        elif coast_km <= 10: score += 6; rb.append("coast≤10km+6")

    text = ((r.get("name") or "") + " " + (r.get("desc") or "")).lower()
    dist = 0; dbrk = []
    for pat, tag, w in DISTRESS_PATS:
        if re.search(pat, text): dist += w; dbrk.append([tag, w])
    dom = dom_from(r.get("datePosted",""))
    if dom is not None:
        if dom >= 730: dist += 30; dbrk.append(["stale >2yr", 30])
        elif dom >= 365: dist += 18; dbrk.append(["stale >1yr", 18])
        elif dom >= 180: dist += 8; dbrk.append(["stale >6mo", 8])
    dist = min(dist, 100)
    if dist: score += min(dist, 40); rb.append(f"distress+{min(dist,40)}")

    deed = ""
    if re.search(r'chanote|โฉนด', text): deed = "Chanote"
    elif re.search(r'nor ?sor ?3|น\.?ส\.?3', text): deed = "NS3"

    score -= 25; rb.append("foreign_th_land-25")

    return {
        "tp":"land", "cf":"Thailand", "r":round(score,1),
        "rg": r.get("province","Thailand"), "a": (r.get("locality") or "")[:40],
        "ac":ac, "m2":int(sqm), **price, "upm":upm,
        "v":"sea_visible" if coast_km is not None and coast_km<=2 else "",
        "el":"", "t": deed or "verify title", "lat":lat, "lon":lng,
        "rb":"+".join(rb),
        "imgs":[r["img"]] if r.get("img") else [], "u":r["url"],
        "name": (r.get("name") or "")[:180], "ski_km":None, "ski_r":"", "coast_km":coast_km,
        "days_on_market": dom, "first_seen": ((r.get("datePosted") or "")[:10] or None),
        "distress": dist or None, "distress_breakdown": dbrk or None,
        "foreign_friction": -25,
    }


def merge(raw, existing):
    existing = [e for e in existing if "src:dotproperty" not in (e.get("rb") or "")]
    existing_urls = {e.get("u") for e in existing}
    th_exist = [(e["lat"], e["lon"], e["usd"]) for e in existing
                if e.get("cf") == "Thailand" and e.get("lat") and e.get("usd")]

    def is_dup(lat, lng, usd):
        for la, lo, u in th_exist:
            if abs(la-lat) < 0.002 and abs(lo-lng) < 0.002 and hav(la,lo,lat,lng) < 0.08:
                if abs(u-usd)/max(u,usd) < 0.1:
                    return True
        return False

    priced = [(r, price) for r in raw if (r.get("sqm") or 0) >= 100
              and (price := price_fields(r)) and price["usd"] >= 5000]
    if not priced:
        raise ValueError("No usable DotProperty offers with currency. Run the scraper again.")
    med_upm = statistics.median(price["usd"] / int(r["sqm"]) for r, price in priced)
    rows, dup = [], 0
    for r, price in priced:
        if r["url"] in existing_urls:
            continue
        if r.get("lat") and r.get("lng") and is_dup(r["lat"], r["lng"], price["usd"]):
            dup += 1
            continue
        rows.append(make_row(r, price, med_upm))

    merged = existing + rows
    merged.sort(key=lambda x: x.get("r", 0), reverse=True)
    print(f"merged: {len(rows)} new DotProperty rows ({dup} dropped as FazWaz dupes); total {len(merged)}", file=sys.stderr)
    print("by province:", Counter(r["rg"] for r in rows).most_common(), file=sys.stderr)
    return merged


if __name__ == "__main__":
    raw = json.loads(Path("/tmp/dotproperty.json").read_text())
    print(f"raw DotProperty: {len(raw)}", file=sys.stderr)
    shards.write_json(PATH, merge(raw, shards.read_json(PATH)), separators=(",", ":"))
