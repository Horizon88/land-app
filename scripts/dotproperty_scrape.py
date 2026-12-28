"""DotProperty (English, farang-facing Thai portal) — land scrape.

Every search page embeds an `ItemList` JSON-LD with the full record per
listing inline: name, url, description, datePosted, image, address, geo
coords, and offers.price + priceCurrency. We scrape LIST pages only. Join
the land area on each search card by URL, falling back to free text.

NOTE: DotProperty syndicates a lot of FazWaz inventory (images come from
cdn.fazwaz.com), so the merge dedups against existing rows by coords+price.

Emits /tmp/dotproperty.json for dotproperty_merge.py, and /tmp/dotproperty_health.json
({province: {listed, found, pages, kept, error?, warn?}}). A province with an error is not merged by
th_daily: a page that did not load, or fewer unique listings than th_guard.shortfall allows (a few
rows of pagination drift are fine; on 2026-12-15 an exact-count rule refused 523 of 526).
"""
import json, os, re, subprocess, sys, time, urllib.parse

from bs4 import BeautifulSoup, SoupStrainer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from th_guard import gap_note, shortfall
from th_portals_scrape import parse_area

RELAY = "https://landrelay.flag-theory.workers.dev"

# South-Thailand hunt provinces (DotProperty province slugs)
PROVINCES = ["Krabi", "Phuket", "Phang-Nga", "Surat-Thani", "Trang",
             "Nakhon-Si-Thammarat", "Chumphon", "Ranong", "Satun",
             "Prachuap-Khiri-Khan"]
MAX_PAGES = 80   # 30/page → up to 2,400/province (Prachuap had 1,321 in Dec 2026; 25 pages cut it at 750)
HEALTH = "/tmp/dotproperty_health.json"

def via_relay(url, timeout=40):
    api = f"{RELAY}/?url={urllib.parse.quote(url, safe='')}"
    try:
        p = subprocess.run(["curl","-sk","--compressed","-m",str(timeout),api],
                          capture_output=True, timeout=timeout+5)
        return p.stdout.decode("utf-8", errors="replace")
    except Exception:
        return ""

def card_areas(h):
    """Use the area field before the bullet, never the adjacent price per SqM."""
    areas = {}
    soup = BeautifulSoup(h, "html.parser", parse_only=SoupStrainer("article"))
    for card in soup.find_all("article"):
        link = card.find(attrs={"data-testid": "unit-url-metadata"}, href=True)
        details = card.find(attrs={"data-testid": "unit-search-result-item-details"})
        if link and details:
            sqm = parse_area(details.get_text(" ", strip=True).split("•", 1)[0])
            if sqm:
                areas[link["href"]] = sqm
    return areas

def item_list(h):
    for m in re.findall(r'application/ld\+json">(.*?)</script>', h, re.S):
        try:
            d = json.loads(m)
        except Exception:
            continue
        if isinstance(d, dict) and d.get("@type") == "ItemList":
            items = d.get("itemListElement", [])
            if isinstance(items, list):
                areas = card_areas(h)
                for el in items:
                    el["card_sqm"] = areas.get((el.get("item") or {}).get("url"))
            return items, d.get("numberOfItems")
    return None

def fetch_list(url, tries=3):
    """(items, total) for a list page, or None if the page never loaded properly (blocked, cut off).
    An answered page with no ItemList at all is a failure too: a real last page still carries one."""
    for i in range(tries):
        result = item_list(via_relay(url))
        if result is not None:
            items, total = result
            if isinstance(items, list) and str(total).isdigit():
                total = int(total)
                if items or total == 0:
                    return items, total
        time.sleep(3 * (i + 1))
    return None

def parse_size_sqm(text):
    """Pull a land size in m² from free text (rai + ngan + wah, or sqm)."""
    if not text:
        return None
    t = text.lower().replace(",", "")
    # Strip dates before either parser can mistake the date or its day for rai.
    t = re.sub(r'\b(?:19|20)\d{2}-(?:0?[1-9]|1[0-2])-(?:0?[1-9]|[12]\d|3[01])\b(?!\.\d)', ' ', t)
    # A full rai-ngan-wah measurement outranks a rounded title such as "5 rai".
    match = re.search(r'\b\d+\s*-\s*[0-3]\s*-\s*\d{1,2}(?:\.\d+)?\s*(?:rai\b|ไร่)', t)
    if match:
        return parse_area(match[0])
    def num(pat):
        m = re.search(r'(\d+(?:\.\d+)?)\s*' + pat, t)
        try: return float(m.group(1)) if m else 0.0
        except (ValueError, AttributeError): return 0.0
    rai  = num(r'rai')
    ngan = num(r'ngan')
    wah  = num(r'(?:sq\.?\s*wah|wah|talang wah)')
    sqm  = num(r'(?:sqm|sq\.?\s*m|square met|m2|ตร\.?ม)')
    total = rai*1600 + ngan*400 + wah*4
    if total >= 40: return round(total, 1)
    if sqm >= 40: return round(sqm, 1)
    return None

def scrape_province(prov, out, fetch=fetch_list, pause=0.3):
    """Read every list page of one province into `out` (keyed by url). Returns its health record."""
    got_prov, pages, error = 0, 0, None
    first = fetch(f"https://www.dotproperty.co.th/en/land-for-sale/{prov}")
    if first is None:
        return {"error": "list page did not load (blocked or relay down)"}
    items, total = first
    need = max(1, -(-total // 30))
    if need > MAX_PAGES:
        error = f"{total} listings need more than {MAX_PAGES} pages"
    seen = set()
    for page in range(1, min(need, MAX_PAGES) + 1):
        if page > 1:
            res = fetch(f"https://www.dotproperty.co.th/en/land-for-sale/{prov}?page={page}")
            if res is None:
                error = f"page {page} of {need} did not load"; break
            items, _ = res
        pages += 1
        for el in items:
            it = el.get("item") or {}
            url = it.get("url")
            if not url:
                continue
            seen.add(url)
            if url in out:
                continue
            geo = (it.get("about") or {}).get("geo") or {}
            addr = (it.get("about") or {}).get("address") or {}
            off = it.get("offers") if isinstance(it.get("offers"), dict) else {}
            desc = it.get("description") or ""
            out[url] = {
                "url": url, "name": it.get("name", "")[:180],
                "desc": desc[:600], "datePosted": it.get("datePosted", ""),
                "img": it.get("image", ""),
                "province": addr.get("addressRegion") or prov.replace("-", " "),
                "locality": addr.get("addressLocality", ""),
                "street": addr.get("streetAddress", ""),
                "lat": geo.get("latitude"), "lng": geo.get("longitude"),
                "price": off.get("price"), "priceCurrency": off.get("priceCurrency"),
                "sqm": el.get("card_sqm") or parse_size_sqm(it.get("name", "") + " " + desc),
            }
            got_prov += 1
        if pause: time.sleep(pause)
    if not error:
        error = shortfall(total, len(seen))
    h = {"listed": total, "found": len(seen), "pages": pages, "kept": got_prov}
    if error:
        h["error"] = error
    elif gap_note(total, len(seen)):
        h["warn"] = gap_note(total, len(seen))
    return h

if __name__ == "__main__":
    # every run starts fresh (no resume from yesterday's file), so known listings get today's price too
    out, health = {}, {}
    for prov in PROVINCES:
        h = health[prov] = scrape_province(prov, out)
        print(f"{prov}: {h}", file=sys.stderr)
    json.dump(list(out.values()), open("/tmp/dotproperty.json", "w"))
    json.dump(health, open(HEALTH, "w"), indent=1)
    sized = sum(1 for r in out.values() if r.get("sqm"))
    coord = sum(1 for r in out.values() if r.get("lat"))
    print(f"TOTAL {len(out)} ({sized} with size, {coord} with coords) -> /tmp/dotproperty.json", file=sys.stderr)
