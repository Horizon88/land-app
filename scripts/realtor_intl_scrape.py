"""realtor.com/international land scrape — small-market countries.

realtor.com's international pages embed a Next.js Apollo cache
(__NEXT_DATA__ .props.apolloState) with a ListingDetail:<id> object per
listing: price (displayConsumerPrice "USD $X"), landSize (sq ft),
geoLocation (lat/lng), displayAddress, detailPageUrl, propertyTypes.

Parameterised by ISO country code so the same parser serves any small
market. Currently: Grenada (gd). Emits /tmp/realtor_intl.json for the merge.
"""
import json, re, subprocess, sys, time
from scrape_output import begin, publish, refuse

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
COUNTRIES = {"gd": "Grenada", "br": "Brazil"}          # code -> display name
OUT = "/tmp/realtor_intl.json"
MAX_PAGES = 200     # runaway guard only; the crawl ends at the first page that adds nothing

def fetch(url, timeout=30):
    try:
        p = subprocess.run(["curl", "-skf", "-m", str(timeout), "-A", UA, url],
                           capture_output=True, text=True, timeout=timeout + 5, check=True)
        return p.stdout
    except Exception:
        return ""

def apollo_of(html):
    m = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(1))["props"]["apolloState"]
    except Exception:
        return {}

def parse_country(cc, name):
    rows, seen, pages = {}, set(), set()
    total = None
    for page in range(1, MAX_PAGES + 1):
        suffix = "" if page == 1 else f"/p{page}"
        html = fetch(f"https://www.realtor.com/international/{cc}/land{suffix}")
        apollo = apollo_of(html)
        if not isinstance(apollo, dict) or not apollo:
            refuse(f"{cc} page {page} failed to load or parse")
        for key, obj in [("", apollo), *apollo.items()]:
            if key.startswith("ListingDetail:") or not isinstance(obj, dict): continue
            for field in ("totalCount", "totalResults", "totalListings"):
                if field not in obj: continue
                count = obj[field]
                if not str(count).isdigit() or (total is not None and int(count) != total):
                    refuse(f"{cc} invalid or changing result count")
                total = int(count)
        def deref(v):
            if isinstance(v, dict) and v.get("type") == "id": return apollo.get(v["id"], {})
            if isinstance(v, dict) and v.get("type") == "json": return v["json"]
            return v
        def gk(o, prefix):
            for k in o:
                if k.startswith(prefix): return deref(o[k])
            return None
        # Count listing IDs before filtering. Apollo also stores nested fields
        # under keys like ListingDetail:<id>.geoLocation.
        ids = frozenset(k for k in apollo if k.startswith("ListingDetail:") and "." not in k)
        if not ids:
            refuse(f"{cc} page {page} has no listing records")
        if ids in pages:
            if total is not None: refuse(f"{cc} stalled at {len(seen)} of {total}")
            break
        if not ids - seen: refuse(f"{cc} page {page} made no progress")
        pages.add(ids)
        seen.update(ids)
        new = 0
        for k, r in apollo.items():
            if k not in ids: continue
            if not isinstance(r, dict): refuse(f"{cc} malformed listing")
            url = gk(r, "detailPageUrl(")
            geo = deref(r.get("geoLocation"))
            price = gk(r, "price(")
            types = gk(r, "propertyTypes(")
            if not types: refuse(f"{cc} missing property type")
            if "Land" not in types: continue
            if not (url and isinstance(geo, dict) and geo.get("latitude") is not None
                    and geo.get("longitude") is not None and price):
                refuse(f"{cc} incomplete land listing")
            dcp = price.get("displayConsumerPrice", "") if isinstance(price, dict) else ""
            m = re.search(r"\$([\d,]+)", dcp or "")
            usd = int(m.group(1).replace(",", "")) if m else None
            if not usd: refuse(f"{cc} missing land price")
            land = gk(r, "landSize(")
            sqft = None
            if land:
                try: sqft = float(str(land).replace(",", ""))
                except Exception: sqft = None
            full_url = "https://www.realtor.com" + url
            if full_url in rows:
                continue
            rows[full_url] = {
                "country": name, "cc": cc, "usd": usd, "sqft": sqft,
                "lat": round(float(geo["latitude"]), 6), "lng": round(float(geo["longitude"]), 6),
                "addr": (r.get("displayAddress") or "")[:120],
                "url": full_url, "id": r.get("id"),
            }
            new += 1
        print(f"  {name} p{page}: +{new} (total {len(rows)})", file=sys.stderr)
        if total is not None:
            if len(seen) > total: refuse(f"{cc} more IDs than advertised")
            if len(seen) == total: break
        time.sleep(1.5)
    else:
        refuse(f"{cc} page limit reached")
    if not rows: refuse(f"{cc} no usable land listings")
    return list(rows.values())

def main():
    begin(OUT)
    out = []
    for cc, name in COUNTRIES.items():
        out += parse_country(cc, name)
    publish(OUT, out)
    print(f"TOTAL {len(out)} realtor-intl land rows -> {OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
