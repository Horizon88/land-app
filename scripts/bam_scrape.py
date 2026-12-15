"""BAM (Bangkok Commercial Asset Management) NPA list, from the public JSON API.

The website at /en/npa/property/search is a Next.js app. Its browser calls

  POST https://bam-bo-api-prd.bam.co.th/api/v3/properties/search/list
  {"page": 1, "pageSize": 50, "assetType": "land"}

which returns price, coordinates, size and province with no login and no
browser. The old HTML/relay scraper never found this route (the SPA shell
does not include the records) and the daily run left BAM off.

assetType values that actually filter (the picklist slugs do not): land
(ที่ดินเปล่า, about 3,300), commercial (อาคารพาณิชย์), condominium.
Agricultural land is a picklist value (agricultural_land) but every alias
tried against this API returned 0 rows, so it is not in this pull. Houses
and townhouses are skipped, matching scripts/bam_merge.py.

Writes /tmp/bam_full.json (the shape bam_merge.py already reads) and
/tmp/bam_health.json.
"""
import json, math, sys, time, urllib.request

API = "https://bam-bo-api-prd.bam.co.th/api/v3/properties/search/list"
OUT = "/tmp/bam_full.json"
HEALTH = "/tmp/bam_health.json"
PAGE = 50
# (api assetType, note). Confirmed Dec 2026: these change `total`; the
# picklist slugs vacant_land / commercial_building do not.
TYPES = ("land", "commercial", "condominium")
UA = "Mozilla/5.0 (compatible; land-app/bam; +https://github.com/Horizon88/land-app)"

def post(body, tries=4):
    data = json.dumps(body).encode()
    last = None
    for i in range(tries):
        req = urllib.request.Request(API, data=data, headers={
            "content-type": "application/json", "accept": "application/json",
            "user-agent": UA, "x-lang": "th", "accept-language": "th"})
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                payload = json.loads(r.read().decode())
            if "data" in payload and "properties" in (payload.get("data") or {}):
                return payload["data"]
            last = str(payload)[:180]
        except Exception as e:
            last = str(e)
        time.sleep(1.2 * (i + 1))
    raise RuntimeError(last or "BAM search failed")

def dom_src(created):
    if not created:
        return 0
    try:
        from datetime import date
        return max(0, (date.today() - date.fromisoformat(created[:10])).days)
    except ValueError:
        return 0

def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0

def ask_price(p):
    """The price on the card: the special price when BAM is showing one, else the center price."""
    prices = {x.get("type"): x for x in (p.get("prices") or []) if isinstance(x, dict)}
    center = num((prices.get("center") or {}).get("amount"))
    special = num((prices.get("special") or {}).get("amount"))
    if p.get("displaySpecialPrice") and special > 0:
        drop = round((center - special) / center * 100, 1) if center > special else 0
        return int(special), int(center) if center else None, drop
    if center > 0:
        return int(center), int(center), 0
    return 0, None, 0

def sqm_of(p, kind):
    rai, ngan, wa = num(p.get("rai")), num(p.get("ngan")), num(p.get("wa"))
    land = rai * 1600 + ngan * 400 + wa * 4
    usable = num(p.get("usabledArea")) or num(p.get("areaMeter"))
    if kind == "condominium":
        return 0.0, usable
    return land, usable

def convert(p):
    pid = p.get("id")
    if not pid:
        return None
    price, center, drop = ask_price(p)
    if price <= 0:
        return None
    try:
        lat, lng = float(p.get("latitude")), float(p.get("longitude"))
    except (TypeError, ValueError):
        lat = lng = None
    if lat is None or not (5.5 <= lat <= 20.7 and 97.2 <= lng <= 105.8) or (lat == 0 and lng == 0):
        lat = lng = None
    ptype = p.get("propertyType") or ""
    # condominium area is interior m²; land area is rai/ngan/wa
    land, usable = sqm_of(p, "condominium" if "คอนโด" in ptype or ptype.lower().startswith("condo") else "land")
    imgs = p.get("images") or []
    img = imgs[0] if imgs and isinstance(imgs[0], str) else ""
    return {
        "id": int(pid),
        "name": (p.get("projectName") or ptype or "BAM")[:140],
        "asset_type": ptype,
        "img": img,
        "price_thb": price,
        "center_thb": center,
        "drop_pct": drop if drop and drop <= 70 else 0,
        "lat": round(lat, 6) if lat is not None else None,
        "lng": round(lng, 6) if lng is not None else None,
        "province": p.get("province") or "",
        "district": p.get("city") or p.get("district") or "",
        "sqm": round(land or usable or 0, 1),
        "sqm_land": round(land, 1),
        "sqm_usable": round(usable, 1) if usable else 0,
        "state": p.get("assetState") or "",
        "grade": "",
        "bedroom": p.get("bedroom"),
        "bathroom": p.get("bathroom"),
        "created": (p.get("createDate") or "")[:10],
        "dom_src": dom_src((p.get("createDate") or "")[:10]),
        "url": f"https://www.bam.co.th/th/npa/property/{pid}",
    }

def scrape_type(asset_type):
    first = post({"page": 1, "pageSize": PAGE, "assetType": asset_type})
    total = int(first.get("total") or 0)
    pages = max(1, math.ceil(total / PAGE)) if total else 1
    raw = list(first.get("properties") or [])
    for page in range(2, pages + 1):
        block = post({"page": page, "pageSize": PAGE, "assetType": asset_type})
        batch = block.get("properties") or []
        if not batch:
            break
        raw.extend(batch)
        if page % 10 == 0:
            print(f"    {asset_type} page {page}/{pages} ({len(raw)})", file=sys.stderr)
    # the API ignores unknown sort keys and caps pageSize at 50; dedupe in case a page shifts
    uniq = {}
    for p in raw:
        if p.get("id") is not None:
            uniq[p["id"]] = p
    rows = []
    no_coord = 0
    for p in uniq.values():
        rec = convert(p)
        if not rec:
            continue
        if rec["lat"] is None:
            no_coord += 1
        rows.append(rec)
    h = {"listed": total, "pages": pages, "fetched": len(uniq), "kept": len(rows), "no_coord": no_coord,
         "type_sample": (rows[0]["asset_type"] if rows else "")}
    if total and len(uniq) < total * 0.95:
        h["error"] = f"fetched {len(uniq)} of {total} {asset_type}"
    if total == 0:
        h["error"] = f"{asset_type} returned 0 rows"
    return rows, h

def main():
    all_rows, health = {}, {}
    for asset_type in TYPES:
        try:
            rows, h = scrape_type(asset_type)
        except Exception as e:
            health[asset_type] = {"error": str(e)[:180]}
            print(f"  {asset_type}: ERROR {e}", file=sys.stderr)
            continue
        health[asset_type] = h
        for r in rows:
            all_rows[r["id"]] = r
        print(f"  {asset_type:>14}: {h}", file=sys.stderr)
    json.dump(list(all_rows.values()), open(OUT, "w"), ensure_ascii=False)
    json.dump(health, open(HEALTH, "w"), indent=1, ensure_ascii=False)
    print(f"TOTAL {len(all_rows)} BAM rows -> {OUT}", file=sys.stderr)
    from collections import Counter
    print("by province:", Counter(r["province"] for r in all_rows.values()).most_common(15), file=sys.stderr)

if __name__ == "__main__":
    main()
