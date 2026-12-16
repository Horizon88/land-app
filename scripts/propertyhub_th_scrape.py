"""PropertyHub.in.th — Thai land for sale in the hunt provinces.

The province HTML pages are behind Bunny Shield (a JS challenge). Direct fetches
and the Cloudflare relay, including ?render=1, only get the challenge page, so
the old __NEXT_DATA__ scrape died on 2026-12-08. The public GraphQL API is not
behind that wall:

  POST https://api.propertyhub.in.th/graphql
  listings(ListingSearchForConsumerAttributes: { propertyType: LAND, postType: FOR_SALE, provinceCode })

Search hits do not include coordinates (and listing() allows one id per request),
so each kept card gets one detail call for location { lat lng }. A card whose detail call gives no
usable point is still written (lat/lng None); the merge reuses the coordinates it already holds for
that URL, or drops that one row.

The search order is not stable between pages, so a page can repeat cards from the one before and
skip others (Chiang Rai on 2026-12-15: 277 cards, 23 of them repeats). Cards are kept once per id and
the pages are read again, up to SWEEPS times, until every listed id has turned up.

Writes /tmp/propertyhub_th.json (rows for scripts/propertyhub_th_merge.py) and
/tmp/propertyhub_th_health.json ({province: {pages, listings, kept, error}}) so
the daily run can tell a broken scrape from a quiet day.
"""
import json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from th_guard import gap_note, shortfall

API = "https://api.propertyhub.in.th/graphql"
OUT = "/tmp/propertyhub_th.json"
HEALTH = "/tmp/propertyhub_th_health.json"
UA = "Mozilla/5.0 (compatible; land-app/propertyhub; +https://github.com/Horizon88/land-app)"
S_LAT = (5.5, 20.6)
S_LNG = (97.3, 105.7)
PER_PAGE = 200
SWEEPS = 3          # passes over a province's pages to fill what drift between pages skipped
# a province is refused only if the search finds less than this share of what it lists (unique ids)...
SEARCH_FLOOR = 0.9
# ...or if more than this share of its cards get no coordinates (the detail lookup itself is failing)
NO_COORD_MAX = 0.2
# Official Thai province codes. Checked Dec 2026 against the API (83 = Phuket,
# 77 = Hua Hin / Prachuap). Samui / Phangan / Tao are in Surat Thani, Hua Hin in
# Prachuap, Khao Yai in Nakhon Ratchasima, Ko Chang in Trat.
PROVINCES = {
    84: "Surat Thani", 83: "Phuket", 81: "Krabi", 82: "Phang Nga",
    23: "Trat", 77: "Prachuap Khiri Khan", 50: "Chiang Mai", 57: "Chiang Rai",
    30: "Nakhon Ratchasima", 92: "Trang", 86: "Chumphon", 85: "Ranong", 91: "Satun",
}
URGENT_RE = re.compile(
    r"urgent|must sell|price (?:reduced|drop|cut)|reduced price|below market|fire sale|quick sale|"
    r"ขายด่วน|ด่วน|ลดราคา|ขายถูก|ขาดทุน", re.I)

def gql(query, timeout=40, tries=4):
    data = json.dumps({"query": query}).encode()
    last = None
    for i in range(tries):
        req = urllib.request.Request(API, data=data, headers={
            "content-type": "application/json", "accept": "application/json", "user-agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = json.loads(r.read().decode())
            # a partial answer (data plus errors) can carry listings: null, which would read as an empty province
            if body.get("errors"):
                err = body["errors"][0]
                last = (err.get("message") if isinstance(err, dict) else None) or "graphql error"
            else:
                return body
        except Exception as e:
            last = str(e)
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(last or "graphql failed")

def area_sqm(lh):
    if not isinstance(lh, dict):
        return None
    # squareWaInTotal is the whole plot; squareWa alone is only the remainder after rai and ngan
    tw = lh.get("squareWaInTotal")
    try:
        if tw not in (None, ""):
            return round(float(tw) * 4, 1)          # 1 talang wah = 4 m²
    except (TypeError, ValueError):
        pass
    try:
        rai = float(lh.get("rai") or 0)
        ngan = float(lh.get("ngan") or 0)
        wa = float(lh.get("squareWa") or 0)
    except (TypeError, ValueError):
        rai = ngan = wa = 0
    total = rai * 1600 + ngan * 400 + wa * 4
    if total >= 40:
        return round(total, 1)
    try:
        if lh.get("landSize"):
            return round(float(lh["landSize"]), 1)
        if lh.get("width") and lh.get("depth"):
            return round(float(lh["width"]) * float(lh["depth"]), 1)
    except (TypeError, ValueError):
        return None
    return None

def cover(p):
    if not p:
        return ""
    p = re.sub(r"^(/pictures/\d+/\d+/[A-Za-z0-9]+)/.*$", r"\1.jpg", p)
    return "https://bcdn.propertyhub.in.th" + p if p.startswith("/") else p

def dom_src(created):
    if not created:
        return None
    try:
        return max(0, (date.today() - date.fromisoformat(created[:10])).days)
    except ValueError:
        return None

def search_page(code, page):
    """One search page: (cards, totalCount, totalPages)."""
    q = """{ listings(page: %d, perPage: %d, ListingSearchForConsumerAttributes: {
          propertyType: LAND, postType: FOR_SALE, provinceCode: %d
        }) { status pagination { page perPage totalCount totalPages }
          result { id title slug propertyType postType address coverPicture createdAt updatedAt
            price { forSale { price } }
            landAndHouseInformation { rai ngan squareWa squareWaInTotal landSize width depth } } } }""" % (page, PER_PAGE, code)
    data = gql(q)
    block = (data.get("data") or {}).get("listings")
    if not isinstance(block, dict):
        raise RuntimeError("no listings in the answer")
    if block.get("status") not in (None, "SUCCESS"):
        raise RuntimeError(f"status {block.get('status')}")
    pag = block.get("pagination") or {}
    return block.get("result") or [], pag.get("totalCount"), pag.get("totalPages") or 1

def search_province(code, fetch=search_page):
    """Every LAND for-sale card in one province, once per id. Returns (cards, total, pages)."""
    cards, pages, total = {}, 1, None
    for _ in range(SWEEPS):
        page = 1
        while page <= pages and page <= 30:
            batch, t, pages = fetch(code, page)
            total = t if total is None else total
            if not batch:
                break
            for c in batch:
                cards.setdefault(str(c.get("id") or c.get("slug")), c)
            page += 1
        if not total or len(cards) >= total:
            break
    return list(cards.values()), total, pages

def fetch_point(lid):
    if not str(lid).isdigit():
        return None
    q = '{ listing(id: "%s") { result { location { lat lng } } } }' % lid
    try:
        data = gql(q, timeout=25, tries=3)
    except Exception:
        return None
    loc = (((data.get("data") or {}).get("listing") or {}).get("result") or {}).get("location") or {}
    try:
        lat, lng = float(loc["lat"]), float(loc["lng"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (S_LAT[0] <= lat <= S_LAT[1] and S_LNG[0] <= lng <= S_LNG[1]):
        return None
    return lat, lng

def to_row(card, province, point):
    if card.get("propertyType") != "LAND" or card.get("postType") not in ("FOR_SALE", "FOR_SALE_TRIAL"):
        return None
    sale = ((card.get("price") or {}).get("forSale") or {})
    thb = sale.get("price")
    if not thb:
        return None
    sqm = area_sqm(card.get("landAndHouseInformation"))
    if not sqm or sqm < 40:
        return None
    slug, lid = card.get("slug"), card.get("id")
    if not slug or not lid:
        return None
    lat, lng = point or (None, None)
    title = card.get("title") or ""
    hits = [f"{w.lower()}+12" for w in dict.fromkeys(URGENT_RE.findall(title))][:2]
    return {
        "id": str(lid),
        "url": f"https://www.propertyhub.in.th/en/listings/{slug}---{lid}",
        "title": title[:200],
        "province": province,
        "locality": card.get("address") or "",
        "sqm": sqm,
        "price_thb": int(thb),
        "price_usd": round(int(thb) / 36),
        "lat": round(lat, 6) if lat is not None else None,
        "lng": round(lng, 6) if lng is not None else None,
        "img": cover(card.get("coverPicture")),
        "first_seen": (card.get("createdAt") or "")[:10] or None,
        "dom_src": dom_src(card.get("createdAt")),
        "rai_display": round(sqm / 1600, 2),
        "updated": (card.get("updatedAt") or "")[:10] or None,
        "distress_hits": hits,
        "distress_bonus": 12 if hits else 0,
    }

def province_health(total, pages, cards, wanted, points, rows):
    """Health for one province; an "error" keeps th_daily from merging the source today."""
    missed = len(wanted) - len(points)
    h = {"listed": total, "pages": pages, "seen": len(cards), "kept": len(rows), "no_coord": missed}
    # a few cards without coordinates are dropped one by one (or keep the held point); a lot of them
    # means the detail lookup is failing, and merging that would read as the plots leaving the market
    if wanted and missed > max(8, int(len(wanted) * NO_COORD_MAX)):
        h["error"] = f"{missed} of {len(wanted)} listings had no coordinates"
    short = shortfall(total, len(cards), "listed", pct=1 - SEARCH_FLOOR) if total else None
    if short:
        h["error"] = f"search: {short}"
    elif total:
        gap = gap_note(total, len(cards))
        if gap: h["warn"] = gap
    return h

def scrape_one(code, label, fetch_point=fetch_point, fetch=search_page):
    try:
        cards, total, pages = search_province(code, fetch)
    except Exception as e:
        return [], {"error": f"search failed: {e}"[:160]}
    # size/price filter before spending a detail call
    wanted = []
    for c in cards:
        if c.get("propertyType") != "LAND" or c.get("postType") not in ("FOR_SALE", "FOR_SALE_TRIAL"):
            continue
        if not ((c.get("price") or {}).get("forSale") or {}).get("price"):
            continue
        if not area_sqm(c.get("landAndHouseInformation")):
            continue
        if str(c.get("id") or "").isdigit():
            wanted.append(c)
    points = {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        for card, pt in zip(wanted, ex.map(lambda c: fetch_point(c["id"]), wanted)):
            if pt:
                points[str(card["id"])] = pt
    rows = []
    for c in wanted:
        rec = to_row(c, label, points.get(str(c["id"])))
        if rec:
            rows.append(rec)
    return rows, province_health(total, pages, cards, wanted, points, rows)

def main():
    out, health = {}, {}
    # one province at a time; detail calls inside a province are parallel
    for code, label in PROVINCES.items():
        rows, h = scrape_one(code, label)
        health[label] = h
        for r in rows:
            out[r["id"]] = r
        print(f"  {label:>22}: {h}", file=sys.stderr)
    json.dump(list(out.values()), open(OUT, "w"))
    json.dump(health, open(HEALTH, "w"), indent=1)
    print(f"TOTAL {len(out)} Thai land rows -> {OUT}", file=sys.stderr)

if __name__ == "__main__":
    main()
