"""A5 Real Estate (a5realestate.com): Utah / Idaho / Nevada ranches and farms.

The home page holds every property card (available, under contract, sold). Takes
the ones still for sale (incl. under contract, flagged), reads each detail page
for more photos, pins them on the town / county named on the card (approximate)
and merges them into listings.json with rb 'src:a5'. Re-running replaces them.

A blocked or empty home page (403, bot wall, 0 cards) or a run that keeps far fewer
ranches than are already stored leaves the existing rows untouched, warns and exits 0.

Usage: python3 scripts/a5_ranches.py
"""
import html, json, os, re, subprocess, sys, time, urllib.parse
if __package__:
    from . import shards
else:
    import shards

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
BASE = "https://www.a5realestate.com"
SRC = "src:a5"
STATES = {"UT": "Utah", "ID": "Idaho", "NV": "Nevada", "WY": "Wyoming"}
# The site's SonicWall answers blocked countries with a "Web Site Blocked" page (HTTP 403).
BLOCKED_PAGE = re.compile(r"siteBlocked|Web Site Blocked|Network Security Appliance|access(?:\s|&nbsp;)+denied|request\s+blocked|"
                          r"verify (?:that )?you are human|just a moment\.\.\.|cf-chl-|captcha-delivery|you don't have permission to access", re.I)
# Keep the stored rows when a run would replace them with under this share of their count.
MIN_KEEP_SHARE = 0.5
MIN_STORED_FOR_SHARE = 4

def get(url):
    """Body of a 200 response, else '' (timeout, 403, other errors) with a note on stderr."""
    r = subprocess.run(["curl", "-sL", "--max-time", "40", "-A", "Mozilla/5.0", "-w", "\n%{http_code}", url],
                       capture_output=True, encoding="utf-8", errors="replace")   # 1252 block pages, cut-off UTF-8
    body, sep, code = r.stdout.rpartition("\n")
    if r.returncode == 0 and sep and code == "200":
        return body
    print(f"  get failed (HTTP {code if sep else 'n/a'}, curl exit {r.returncode}): {url}", file=sys.stderr)
    return ""

def blocked(s):
    return not s.strip() or bool(BLOCKED_PAGE.search(s[:20000]))

def parse_cards(s):
    return re.findall(r'<div class="gridContentItem ([^"]*)" data-url="([^"]*)".*?background-image:url\(\'([^\']+)\'\).*?'
                      r'propertyTitle">(.*?)</h3>.*?propertyLocation">(.*?)</span>.*?propertySpecs">(.*?)</div>\s*'
                      r'<div class="description">(.*?)</div>', s, re.S)

def keep_existing(why):
    print(f"WARNING a5_ranches: {why}; leaving the existing {SRC} rows untouched", file=sys.stderr)
    return 0

def text(x):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", x)).split())

def geocode(loc):
    """Town or county from the card ('Lewiston, Cache County, Utah') -> (lat, lon)."""
    parts = [p.strip() for p in re.split(r"[|,]", loc) if p.strip()]
    state = next((STATES.get(p, p) for p in reversed(parts) if STATES.get(p, p) in STATES.values()), "Utah")
    county = [f"{p}, {state}" for p in parts if "County" in p]
    town = parts[0] if parts and not re.search(r"County|Drive|Mountains?|Mtn|Various|Canyon", parts[0]) else None
    tries = ([f"{town}, {state}"] if town else []) + county
    for q in tries:
        url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({"q": q + ", USA", "format": "json", "limit": 1})
        r = subprocess.run(["curl", "-s", "--max-time", "30", "-A", "land-app/1.0", url], capture_output=True,
                           encoding="utf-8", errors="replace").stdout
        time.sleep(1.2)
        try:
            j = json.loads(r)
            if j: return round(float(j[0]["lat"]), 5), round(float(j[0]["lon"]), 5), state
        except Exception:
            pass
    return None, None, state

def main():
    s = get(BASE + "/")
    cards = parse_cards(s)
    if not cards and blocked(s):
        return keep_existing("0 cards: home page empty, unreachable or blocked (403 / GEO-IP / bot wall)")
    if not cards:
        return keep_existing(f"0 property cards on the home page ({len(s)} bytes; markup changed?)")
    rows = []
    for cls, slug, img, name, loc, spec, desc in cards:
        name, loc, spec, desc = text(name), text(loc), text(spec), text(desc)
        if "sold" in cls or "SOLD" in spec: continue
        m = re.search(r"\$([\d,]+)", spec)
        a = re.search(r"([\d,.]+)\s*K?\+?\s*(?:Total\s+)?Acres", spec, re.I)
        if not m or not a: continue
        try:
            usd = int(m.group(1).replace(",", ""))
            acres = float(a.group(1).replace(",", "")) * (1000 if re.search(r"\dK\+?\s*Acres", spec) else 1)
        except ValueError:
            continue
        m2 = int(acres * 4046.86)
        if m2 <= 0 or usd <= 0: continue   # '0 Acres' / '$0' cards: no price per m2
        url = f"{BASE}/{slug}" if slug else f"{BASE}/#{urllib.parse.quote(name)}"
        imgs = [img.replace("//File", "/File")]
        if slug:
            dp = get(url)
            imgs += [BASE + u for u in re.findall(r"/File/Image/m/898/898/[0-9a-f-]+", dp)]   # gallery, large size
            imgs = list(dict.fromkeys(i.replace("//File", "/File") for i in imgs))[:12]
        lat, lon, state = geocode(loc)
        if lat is None: print(f"  {name}: no location for '{loc}'", file=sys.stderr); continue
        warn = ["map pin is the town / county centre, not the ranch"]
        if "UNDER CONTRACT" in spec.upper(): warn.insert(0, "UNDER CONTRACT: a backup offer at most")
        if "water" in (name + spec).lower() and "Ac.Ft" in spec: warn.append("price is mostly the water rights")
        rows.append({
            "cf": "USA", "state": {v: k for k, v in STATES.items()}[state], "rg": f"{state} ranches (A5)", "a": loc[:40], "tp": "land",
            "t": "ranch / farm", "ac": acres, "m2": m2, "usd": usd, "upm": round(usd / m2, 3), "cur": "USD", "lp": str(usd),
            "lat": lat, "lon": lon, "loc_approx": True, "v": "", "imgs": imgs, "u": url, "name": f"{name}: {spec}"[:180],
            "desc": desc[:600], "perks": [f"🐎 {acres:,.0f} acres"] + (["💧 water rights"] if re.search(r"water right", desc, re.I) else [])
                    + (["🦌 hunting"] if re.search(r"hunt|elk|deer", desc, re.I) else []),
            "warn": warn, "r": 50, "rb": SRC, "source": "A5 Real Estate (a5realestate.com)",
        })
        print(f"  {name}: ${usd:,} · {acres:,.0f} ac · {loc} @ {lat},{lon} · {len(imgs)} photos", file=sys.stderr)
    d = shards.read_json(PATH)
    stored = sum(1 for r in d if r.get("rb") == SRC)
    if not rows:
        return keep_existing(f"{len(cards)} cards but 0 usable ranches for sale")
    if stored >= MIN_STORED_FOR_SHARE and len(rows) < stored * MIN_KEEP_SHARE:
        return keep_existing(f"only {len(rows)} ranches vs {stored} stored (under {MIN_KEEP_SHARE:.0%})")
    d = [r for r in d if r.get("rb") != SRC]
    shards.write_json(PATH, d + rows, separators=(",", ":"), ensure_ascii=False)
    print(f"A5: {len(rows)} ranches for sale ({stored} before)", file=sys.stderr)
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "global_distances.py"), PATH], check=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
