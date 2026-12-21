"""Supplement Cook Islands inventory from agency HTML and the CIRE sitemap.

python scripts/cook_islands_scrape.py --max-minutes 2 --dry-run --out /tmp/cook.json

Only explicit off-market evidence retires our rows. Missing links, incomplete
pages and failed crawls are not removal evidence. Never query Squarespace JSON.
"""
import argparse
from collections import Counter
from datetime import date
from itertools import chain
import json
import math
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlparse

import requests
from bs4 import Comment

if __package__:
    from . import caribbean_pacific_islands as islands, listings_update, shards
    from .scrape_budget import BudgetExpired, RunDeadline, interrupt_at, publication, run_budget
else:
    import caribbean_pacific_islands as islands
    import listings_update
    import shards
    from scrape_budget import BudgetExpired, RunDeadline, interrupt_at, publication, run_budget

CF = "Cook Islands"
BAY = "https://www.bayleys.co.nz"
SOURCES = {"jefftikitau": "JT Real Estate", "bayleys": "Bayleys", "cire": "Cook Islands Real Estate"}
TAGS = {key: "src:cookislands-" + key for key in SOURCES}
INACTIVE = "off market"
GUIDES = islands.CIRE_NOT_LISTING | {
    "roadmap", "where-to-start", "business-and-trade-investment", "how-does-leasehold-work",
    "land-rental", "immigration", "moving-to-the-cook-islands-relocation-guide", "questions-and-answers",
    "buying-leasehold-property-in-the-cook-islands", "buying-a-business-in-the-cook-islands",
    "your-sea-change-starts-here",
}


def clean(s):
    return " ".join(re.sub(r"[\u200b-\u200d\ufeff]", "", s).split())


def text(node):
    return clean(islands.text(node))


# Match the entire announcement. Words before or after it can reverse the
# meaning ("not under offer", "previously under contract, now available").
MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
         r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
DAY = r"\d{1,2}(?:st|nd|rd|th)?"
DATE = rf"(?:(?:{DAY})?{MONTH}|{MONTH}{DAY})(?:\d{{4}})?|\d{{4}}"
NUMERIC_DATE = re.compile(r"\b(?:0?[1-9]|[12]\d|3[01])[/-](?:0?[1-9]|1[0-2])[/-](\d{4})\b")
STATUS = re.compile(
    r"(?:(?:property|listing)?status|asking(?:price)?|listedprice)?"
    r"(?:(?:this)?property(?:is|has(?:now)?been)?)?"
    r"(?:(?:now|just)?sold|(?:now)?under(?:offer|contract)(?:subjecttofinance)?|"
    r"(?:offerpresented)?offer(?:now|has(?:now)?been)?accepted|"
    r"(?:withdrawn|removed)(?:from(?:the)?(?:sale|market))?|"
    r"(?:sale|now)?onhold|salepending|deposittaken)+"
    r"(?:(?:until|till)furthernotice)?"
    rf"(?:(?:on)?(?:{DATE}))?"
)
RELISTED = re.compile(
    r"(?:(?:property|listing)?status|(?:this|the)?propertyis)?(?:now)?"
    r"(?:availableagain|backon(?:the)?market)|(?:property|listing)?statusforsale"
)
HIDDEN_STYLE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden|"
    r"text-decoration(?:-line)?\s*:\s*line-through)\s*(?:!\s*important\s*)?(?:;|$)", re.I
)

BLOCKS = frozenset("article aside blockquote br div footer h1 h2 h3 h4 h5 h6 header hr li main p section tr".split())


def status_fragments(node):
    """Keep inline context together, separating adjacent blocks and explicit line breaks."""
    # Discard obsolete or hidden subtrees before splitting visible lines.
    if (node.name in ("script", "style", "template", "noscript", "head", "s", "del", "strike")
            or node.has_attr("hidden") or node.get("aria-hidden", "").strip().lower() == "true"
            or HIDDEN_STYLE.search(node.get("style", ""))):
        return
    if node.name in BLOCKS:
        yield None
    for child in node.children:
        if isinstance(child, str):
            if not isinstance(child, Comment):
                yield child
        else:
            yield from status_fragments(child)
    if node.name in BLOCKS:
        yield None


def inactive(node):
    # A bold label between paragraphs stands alone. Inside a sentence it
    # belongs to that sentence, even if the label itself just says SOLD.
    off_market = False
    line = []
    for fragment in chain(status_fragments(node), (None,)):
        if fragment is not None:
            line.append(fragment)
        elif line:
            # Keep the year of a numeric date before compacting split words.
            label = NUMERIC_DATE.sub(r"\1", "".join(line).lower())
            banner = re.sub("[^a-z0-9]", "", label)
            # A visible relisting can supersede a stale banner anywhere on the page.
            if RELISTED.fullmatch(banner):
                return False
            if STATUS.fullmatch(banner):
                off_market = True
            line.clear()
    return off_market


def row(key, url, name, location, tp, desc, images, price, *, beds=None, plot=None, floor=None):
    hit = islands.locate(CF, location, name)
    if not hit or hit[1] not in ("Rarotonga", "Aitutaki"):
        return "unknown location"
    town, region, lat, lon = hit
    usd = islands.to_usd(price) if price else None
    if price and (price[1] != "NZD" or not islands.MIN_USD <= usd <= islands.MAX_USD):
        return "unexpected price"
    today = date.today().isoformat()
    result = dict(cf=CF, rg=region, a=town.title(), tp=tp, t=tp, beds=beds, usd=usd,
                  cur="NZD", lp=str(round(price[0])) if price else None, poa=not price,
                  lat=lat, lon=lon, loc_approx=True, loc_src=islands.TOWN_PIN, u=url,
                  name=name[:140], desc=islands.blurb(desc), imgs=islands._imgs(images, url),
                  perks=[], r=50, rb=TAGS[key], source=SOURCES[key], foreign_note=islands.FOREIGN[CF],
                  foreign_friction=islands.FRICTION[CF], first_seen=today, last_seen=today)
    if plot:
        result.update(plot_m2=plot, ac=round(plot / 4046.86, 3))
    if floor:
        result["living_m2"] = floor
    # Cleanup derives commercial acreage from m2. Never substitute floor area.
    area = plot if tp == "commercial" else floor or plot
    if area:
        result["m2"] = area
    return result


def cire_urls(data):
    for url, _ in islands.sitemap(data):
        url = url.rstrip("/")
        slug = url.split("/")[-1]
        if (re.fullmatch(re.escape(islands.CIRE) + r"/[\w-]+", url)
                and slug not in GUIDES and not slug.endswith("-deleted")):
            yield url


def bedrooms(body):
    # Only total units where the copy spells out both quantities. A resort's
    # individual cottage size isn't the bedroom count of the whole property.
    group = re.search(r"two (?:\w+ )?([0-9]+)-bedroom cottages and one (?:\w+ )?([0-9]+)-bedroom", body, re.I)
    if group:
        return 2 * int(group[1]) + int(group[2])
    pair = re.search(r"(\d+)[ -]bedroom home,? plus a (\d+)[ -]bedroom cottage", body, re.I)
    if pair:
        return int(pair[1]) + int(pair[2])
    if re.search(r"\d+\s*[×x]\s*(?:one|\d+)[ -]bed", body, re.I):
        return None
    match = re.search(r"\b(\d{1,2})[ -]bed(?:room)?s?\b", body, re.I)
    return int(match[1]) if match else None


def cire_page(soup, url):
    main = soup.main or soup
    if url.rstrip("/").endswith("-deleted") or inactive(main):
        return INACTIVE
    fields = islands._cire_labels(main)
    kind = fields.get("Business Type") or fields.get("Property Type", "")
    if re.search("vacant building|warehouse", kind, re.I):
        tp = "commercial"
    elif re.search("accommodation|resort|rental cottages", kind, re.I):
        tp = "resort" if re.search("tourism|resort", kind, re.I) else "house"
    elif re.search("residential home|residential house", kind, re.I):
        tp = "house"
    elif re.search("vacant land|vacant section", kind, re.I):
        tp = "land"
    else:
        return "no property evidence"
    body = text(main)
    ask = re.search(r"\basking(?: price)?\s*:?\s*((?:NZD|NZ\$|\$)\s*\$?\s*\d[\d,.]*(?:\s*million)?)", body, re.I)
    price = islands.parse_price(ask[1], dollar="NZD") if ask else None
    if not price and not re.search(r"(?:asking|price)\s*(?:price)?\s*:?\s*(?:NZD\s*\$?)?\s*"
                                   r"(?:expressions? of interest|seeking (?:genuine )?offers|negotiable|POA)\b", body, re.I):
        return "no confirmed ask"
    name = fields.get("Property ID") if tp == "house" else None
    if not name or "sect" in name.lower():
        name = re.split(r" [–—|] | is a ", text(soup.title))[0] or url.split("/")[-1].replace("-", " ").title()
    location = fields.get("Village") or fields.get("Location") or fields.get("Island")
    size = fields.get("Land Size") or fields.get("Land Area") or fields.get("Size", "")
    plot = islands.area_m2(size.replace("+", ""))
    warehouse = re.search(r"(\d+\s*m[²2]) of warehouse", body, re.I)
    beds = bedrooms(body) if tp in ("house", "resort") else None
    images = [img.get("data-src") or img.get("src", "") for img in main.select("img")]
    photos = [src for src in images if src.startswith("https://") and not re.search("icon|map|plan|flights", src, re.I)]
    return row("cire", url, clean(name), location, tp, body, photos, price, beds=beds,
               plot=plot, floor=islands.area_m2(warehouse[1]) if warehouse else None)


def jt_cards(soup):
    if soup is None:
        return
    for a in soup.select('a[href^="/listings/"]'):
        path = a["href"].split("?")[0].rstrip("/")
        if not re.fullmatch(r"/listings/jt\d+-[\w-]+", path):
            continue
        badge = next(iter(a.stripped_strings), "").lower()
        if badge == "for sale" and re.search("commercial|hospitality|warehouse|restaurant", text(a), re.I):
            yield islands.JT + path, True
        elif badge in ("under contract", "under offer", "sold", "rental", "holiday rental"):
            yield islands.JT + path, False


def jt_page(soup, url):
    ld = islands.jsonld(soup, "RealEstateListing") or {}
    offer = ld.get("offers") or {}
    if not soup.h1 or not isinstance(offer, dict) or not (offer.get("availability") or "").endswith("/InStock"):
        return "unconfirmed sale"
    name = text(soup.h1)
    head = text(soup.h1.find_parent(class_=re.compile("col-span")) or soup.main or soup)
    if not re.search(r"\b(?:site|complex|warehouse|building|premises)\b|Land:", name + " " + head, re.I):
        return "no property evidence"
    if re.search(r"per (night|week|month)|/(night|week|month)|book your stay", head, re.I):
        return "rental"
    price = islands.parse_price(f"{offer.get('priceCurrency')} {offer.get('price')}")
    if not price:
        return "no price"

    def area(label):
        match = re.search(label + r":\s*([\d,.]+\s*m²)", head)
        return islands.area_m2(match[1]) if match else None

    location = (ld.get("address") or {}).get("addressLocality")
    images = ld.get("image") or []
    return row("jefftikitau", url, name, location, "commercial", ld.get("description"),
               [images] if isinstance(images, str) else images, price, plot=area("Land"), floor=area("Floor"))


def bayleys_urls(soup):
    if soup is None:
        return
    for a in soup.select('a[href^="/listings/business/south-pacific-islands/rarotonga/"]'):
        path = a["href"].split("?")[0]
        if re.fullmatch(r"/[\w/-]+-\d+", path):
            yield BAY + path


def bayleys_page(soup, url):
    if inactive(soup):
        return INACTIVE
    if not soup.h1 or not re.search(r"Business For Sale", text(soup.title), re.I):
        return "unconfirmed sale"
    heading = soup.h1.find_next("h2")
    if not heading or not any(text(h).lower() == "price by negotiation" for h in soup.select("h2")):
        return "no negotiated price"
    desc = text(heading.parent)
    if not re.search(r"\bresort\b", desc, re.I):
        return "not a resort"
    name = text(soup.h1).split(",")[0]
    brand = re.search(r"\bthe ([A-Z][\w'-]+(?: [A-Z][\w'-]+){1,4}) resort\b", desc)
    if brand:
        name = brand[1]
    images = [img["src"] for img in soup.select('img[src*="/listing-images/"]')]
    plot = re.search(r"(\d+(?:\.\d+)? hectares?)\b", desc)
    return row("bayleys", url, name, desc[:500], "resort", desc, images, None,
               plot=islands.area_m2(plot[1]) if plot else None)


def canonical(url):
    parsed = urlparse(url)
    return (parsed.hostname or "").removeprefix("www."), parsed.path.rstrip("/").lower()


def duplicate(a, b):
    if canonical(a["u"]) == canonical(b.get("u", "")):
        return True

    def identity(r):
        name = re.split(r" [–—|] |, ", r.get("name") or "")[0]
        return re.sub(r" (?:cook islands|resort)$", "", islands.norm(name))

    x, y = identity(a), identity(b)
    return len(x) >= 8 and x == y


def inventory(path):
    store = shards.store_for(path)
    return store.load([CF]) if store else shards.read_json(path, default=[])


def merge(rows, fresh, gone):
    # Preserve every other source verbatim, even if it acquired the URL mid-crawl.
    def key(r):
        return islands.rb0(r), canonical(r.get("u", ""))

    old = {key(r): r for r in rows if r.get("cf") == CF and islands.rb0(r) in TAGS.values()}
    keep = [r for r in rows if key(r) not in old or r.get("cf") != CF or key(r) not in gone]
    accepted = []
    for new in fresh:
        previous = old.get(key(new))
        if any(r is not previous and r.get("cf") == CF and duplicate(new, r) for r in keep):
            continue
        if previous:
            new = dict(new, first_seen=previous.get("first_seen", new["first_seen"]))
            moved = (new["lat"], new["lon"]) != (previous.get("lat"), previous.get("lon"))
            for field in ("rb", "r", "code", "price_drops", "total_drop_pct") + (() if moved else islands.CARRY):
                if field in previous and (field not in new or field in ("rb", "r")):
                    new[field] = previous[field]
            keep[keep.index(previous)] = new
        else:
            keep.append(new)
        accepted.append(new)
    return keep, accepted


def crawl(f, known, limit):
    fresh, gone, report = [], set(), {}
    for key, parse in (("jefftikitau", jt_page), ("bayleys", bayleys_page), ("cire", cire_page)):
        counts = Counter()
        report[key] = counts
        try:
            if key == "jefftikitau":
                cards = dict(jt_cards(f.get(islands.JT + "/listings?category=commercial")))
                urls = [u for u, live in cards.items() if live]
                gone.update((TAGS[key], canonical(u)) for u, live in cards.items() if not live)
            elif key == "bayleys":
                urls = bayleys_urls(f.get(BAY + "/search?keywords=cook+islands"))
            else:
                urls = cire_urls(f.get_bytes(islands.CIRE + "/sitemap.xml"))
            urls = list(dict.fromkeys(urls))
            counts["discovered"] = len(urls)
            for u in urls:
                if canonical(u) in known:
                    counts["existing"] += 1
                    continue
                if limit and counts["fetched"] >= limit:
                    break
                soup = f.get(u)
                counts["fetched"] += 1
                result = parse(soup, u) if soup is not None else INACTIVE
                if isinstance(result, dict):
                    fresh.append(result)
                else:
                    counts[result] += 1
                    if result == INACTIVE:
                        gone.add((TAGS[key], canonical(u)))
        except (islands.Blocked, requests.RequestException, ValueError) as e:
            counts["incomplete"] += 1
            islands.log(key, e)
    if limit or any(c["incomplete"] or not c["discovered"] for c in report.values()):
        gone.clear()
    return fresh, gone, report


def publish(path, fresh, gone):
    # Enrich only our incoming rows. edit_listings would recalculate distances
    # for the unrelated agency rows too, including in a plain test inventory.
    store = shards.store_for(path)
    with tempfile.TemporaryDirectory() as scratch:
        if fresh:
            fresh = shards.read_json(listings_update.enrich(fresh, scratch))
        with listings_update.locked_listings(path) as check:
            before = inventory(path)
            after, accepted = merge(before, fresh, gone)
            if after != before:
                check()
                with publication(store):
                    if store:
                        store.save(after, [CF])
                    else:
                        with tempfile.TemporaryDirectory(dir=Path(path).parent) as tmp:
                            staged = Path(tmp) / "rows.json"
                            shards.write_json(staged, after)
                            staged.replace(path)
    return accepted


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--max-minutes", type=float)
    ap.add_argument("--limit", type=int, default=0, help="detail pages per portal, no pruning")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", help="write report and accepted rows as JSON")
    ap.add_argument("--listings", default=islands.PATH)
    args = ap.parse_args(argv)
    if args.limit < 0 or args.max_minutes is not None and not 0 < args.max_minutes * 60 < math.inf:
        ap.error("invalid limit or budget")
    try:
        with run_budget(args.max_minutes, reserve=2 if args.dry_run else 20) as (_, deadline):
            with interrupt_at(deadline):
                rows = inventory(args.listings)
                known = {canonical(r["u"]) for r in rows if r.get("cf") == CF and r.get("u")
                         and islands.rb0(r) not in TAGS.values()}
                f = islands.Fetcher()
                fresh, gone, report = crawl(f, known, args.limit)
                _, accepted = merge(rows, fresh, gone)
            if not args.dry_run:
                accepted = publish(args.listings, accepted, gone)
            for key, counts in report.items():
                counts["accepted"] = sum(islands.rb0(r) == TAGS[key] for r in accepted)
            print(json.dumps(report))
            if args.out:
                islands.write_json(args.out, dict(report=report, rows=accepted), indent=2)
    except (BudgetExpired, RunDeadline, KeyboardInterrupt):
        islands.log("Cook Islands run interrupted or budget exhausted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
