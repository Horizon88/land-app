"""Thai distress score: how much a Thai listing looks like a forced sale, 0-100.

Writes on every cf == "Thailand" row:
  th_distress_score    0-100
  th_distress_reasons  [[reason, points], ...]
  th_distress_tags     short filterable slugs for the signals that fired ("npa", "price-cut", "stale-365d",
                       "company-seller", ...); absent when none fired

Signals
  origin      bank NPA / AMC / court auction (npa, distress_type, or a src:*-npa / src:bam row)  +40,
              and +10 / +15 when the published discount vs appraisal is >= 20% / >= 35%
  price cuts  total_drop_pct >= 5 / 10 / 20  +8 / +15 / +25;  2 or 3+ separate cuts  +5 / +8
              (a bank's own published cut vs its previous yearly price, published_cut_pct, counts the same
              while its latest priced year in price_history_thb is the current year)
  stale       days on market >= 180 / 365 / 730  +5 / +10 / +15: the longer of days_on_market (since we first
              saw it) and the days since the portal's public listing date (nominee.listed, "Dec 23, 2025")
  seller      public listing data from the nominee scan (nominee.hits): a company-held seller offering a
              company / share transfer  +5; a stale listing the seller keeps bumping  +5
  keywords    Thai + English urgent-sale words in t / name / desc / distress_keywords / nominee.excerpt
              (first +15, each further distinct one +5, at most +25). English words match on word
              boundaries; "NPA" only as its own upper-case token. On NPA rows the words that only
              restate the origin (NPA, ทรัพย์ธนาคาร, หลุดจำนอง, foreclosure) are not counted again.
  discount    THB/rai (land) or THB/m² (condo / house) vs the median of the same province, type and land class,
              with >= 8 comparables: <= 40% / 60% / 75% of the median  +20 / +12 / +6.
              Skipped for rental-priced rows (condo < 300,000 THB, land < 20,000 THB/rai unless NPA),
              rows with no or estimated area, and ratios < 5% of the median (data errors).

The existing 🔥 column reads `distress`. This script only ever raises it:
  distress = max(distress without our part, th_distress_score)
and keeps its part in th_distress_lift plus a "th-signals" distress_breakdown entry, so a re-run takes
its own previous lift off first (idempotent) and snapshot_history.py, which rewrites only its own
breakdown labels, keeps it. `distressed` (cheap-for-area) is never read or written.

Also writes docs/th_distress.json: the top 200 Thai distressed deals and counts by province, source,
reason and distress_type (runtime output, not committed).

Only public listing fields are read; nothing here looks at owners, companies' registry data or deeds.

Usage: python3 scripts/th_distress_signals.py [--listings FILE] [--out FILE] [--dry-run]
"""
import argparse, json, os, re, statistics, sys, tempfile
from collections import Counter, defaultdict
from datetime import date, datetime

if __package__:
    from . import shards
    from .land_classes import listing_pool
else:
    import shards
    from land_classes import listing_pool

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LISTINGS = os.path.join(ROOT, "docs", "listings.json")
OUT = os.path.join(ROOT, "docs", "th_distress.json")
TAG = "th-signals"
TOP_N = 200
MIN_COMPS = 8

NPA_SOURCES = ("src:ghb-npa", "src:sam-npa", "src:bam", "src:ktb-npa", "src:krungsri-npa", "src:led")
# nominee.hits that say the seller is offering its land through a company / share transfer. A bare
# "company-held" (who holds it) is not an offer and scores nothing.
COMPANY_HITS = {"company-only-transfer", "company-or-lease-transfer", "offers-company-transfer", "share-transfer"}
NPA_TYPES = {"bank_npa": "bank NPA", "amc_npa": "AMC NPA", "court_auction": "court auction"}

# (label, regex). Thai has no spaces between words, so Thai phrases match as substrings; they are
# specific enough not to occur inside other words. English uses word boundaries.
KEYWORDS = [
    ("ขายด่วน", re.compile(r"ขายด่วน")),
    ("ร้อนเงิน", re.compile(r"ร้อนเงิน")),
    ("ลดราคา", re.compile(r"ลดราคา")),
    ("ต่ำกว่าประเมิน", re.compile(r"ต่ำกว่า(?:ราคา)?ประเมิน")),
    ("หลุดจำนอง", re.compile(r"หลุดจำนอง")),
    ("ขายขาดทุน", re.compile(r"ขายขาดทุน")),
    ("ขายถูก", re.compile(r"ขายถูก")),
    ("ทรัพย์ธนาคาร", re.compile(r"ทรัพย์(?:สิน)?ธนาคาร|ทรัพย์รอการขาย")),
    ("NPA", re.compile(r"(?<![A-Za-z0-9])NPA(?![A-Za-z0-9])")),
    ("urgent", re.compile(r"\burgent(?:ly)?\b", re.I)),
    ("motivated", re.compile(r"\bmotivated\s+(?:seller|owner|sale)\b", re.I)),
    ("below market", re.compile(r"\bbelow\s+(?:the\s+)?market(?:\s+(?:price|value))?\b", re.I)),
    ("below appraisal", re.compile(r"\bbelow\s+(?:the\s+)?(?:appraisal|appraised|valuation)\b", re.I)),
    ("fire sale", re.compile(r"\bfire[\s-]sale\b", re.I)),
    ("sacrifice", re.compile(r"\bsacrific(?:e|ed|ing)\b", re.I)),
    ("foreclosure", re.compile(r"\bforeclos(?:ure|ed)\b", re.I)),
    ("must sell", re.compile(r"\bmust\s+(?:be\s+)?sell|\bmust\s+go\b", re.I)),
    ("price reduced", re.compile(r"\bprice\s+(?:reduced|reduction|drop(?:ped)?|cut)\b|\breduced\s+price\b", re.I)),
]


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None

def baht_of(r):
    """Asking price in THB: the native list price, else usd x 36 (the rate the Thai merges use)."""
    if str(r.get("cur") or "").upper() == "THB":
        v = num(r.get("lp"))
        if v:
            return v
    if r.get("baht"):
        return float(r["baht"])
    return float(r["usd"]) * 36 if r.get("usd") else None

def prov_key(rg):
    """'Prachuap-khiri-khan' / 'Prachuap Khiri Khan' / 'Phangnga' / 'Phang Nga' -> one key."""
    rg = re.sub(r"\(.*?\)", "", rg or "")
    return re.sub(r"[^a-z]", "", rg.lower())

def is_npa(r, *, include_auctions=True):
    """Court auction markers count for distress scoring, but not for the bank price exemption."""
    source = str(r.get("rb") or "").partition("+")[0]
    kind = str(r.get("distress_type") or "")
    return (bool(r.get("npa"))
            or (kind in NPA_TYPES and (include_auctions or kind != "court_auction"))
            or (source in NPA_SOURCES and (include_auctions or source != "src:led")))

def unit_value(r):
    """(metric, value) used for the discount signal, or None when the row must not get it."""
    m2 = r.get("m2") or 0
    if not m2 or m2 <= 0 or r.get("area_est"):
        return None
    baht = baht_of(r)
    if not baht or baht <= 0:
        return None
    if r.get("tp") == "land":
        per_rai = baht / (m2 / 1600.0)
        if per_rai < 20_000 and not is_npa(r):        # rental / per-month / junk price
            return None
        return ("THB/rai", per_rai)
    if r.get("tp") == "apartment" and baht < 300_000:  # a monthly rent, not a sale price
        return None
    return ("THB/m2", baht / m2)

def comp_key(r):
    return prov_key(r.get("rg")), r.get("tp"), listing_pool(r)


def comparables(rows):
    groups = defaultdict(list)
    for r in rows:
        uv = unit_value(r)
        if uv:
            groups[comp_key(r)].append(uv[1])
    return {k: (statistics.median(v), len(v)) for k, v in groups.items() if len(v) >= MIN_COMPS}

# words that only restate a bank / AMC origin: an NPA row already has the origin points
ORIGIN_WORDS = {"NPA", "ทรัพย์ธนาคาร", "หลุดจำนอง", "foreclosure"}

def nominee(r):
    n = r.get("nominee")
    return n if isinstance(n, dict) else {}

def listed_date(r):
    """The portal's public listing date ("Dec 23, 2025"), or None."""
    try:
        return datetime.strptime(str(nominee(r).get("listed") or "").strip(), "%b %d, %Y").date()
    except ValueError:
        return None

def market_days(r, today=None):
    """(days on market, listing date or None): the longer of our own count and the portal's listing date."""
    dom = int(r.get("days_on_market") or 0)
    listed = listed_date(r)
    since = ((today or date.today()) - listed).days if listed else 0
    return (since, listed) if since > dom else (dom, None)

def keyword_hits(r):
    parts = [r.get("t"), r.get("name"), r.get("desc"), nominee(r).get("excerpt")]
    kw = r.get("distress_keywords")
    if isinstance(kw, list):
        parts += [str(x) for x in kw]
    elif kw:
        parts.append(str(kw))
    text = " \n ".join(str(p) for p in parts if p)
    skip = ORIGIN_WORDS if is_npa(r) else ()
    return [label for label, rx in KEYWORDS if label not in skip and rx.search(text)]

def published_cut_current(r, today=None):
    """A bank's yearly cut counts only while its latest priced year (price_history_thb) is this year and
    that year and the one before it each list a single price (a row stored before the conflict guard may
    carry a cut taken from one of two prices)."""
    try:
        history = r.get("price_history_thb") or []
        last = int(history[-1][0])
        if last != (today or date.today()).year:
            return False
        by = {}
        for y, v in history:
            by.setdefault(int(y), set()).add(v)
        return len(by.get(last, ())) == 1 and len(by.get(last - 1, ())) == 1
    except (TypeError, ValueError, IndexError):
        return False

def score_row(r, comps, today=None):
    reasons = []
    if is_npa(r):
        kind = NPA_TYPES.get(r.get("distress_type"), "bank NPA")
        bank = r.get("npa_bank")
        reasons.append([f"{kind} ({bank})" if bank else kind, 40])
        d = r.get("discount_pct") or 0
        if d >= 35:
            reasons.append([f"{d:g}% below appraisal", 15])
        elif d >= 20:
            reasons.append([f"{d:g}% below appraisal", 10])
    n = len(r.get("price_drops") or [])
    # bam_merge also uses total_drop_pct for the current special vs centre
    # price. Only observed price history establishes a separate cut.
    bam = r.get("npa_bank") == "BAM" or source(r) == "src:bam"
    tdp = (r.get("total_drop_pct") or 0) if n or not bam else 0
    if published_cut_current(r, today):
        tdp = max(tdp, r.get("published_cut_pct") or 0)
    if tdp >= 20:
        reasons.append([f"price cut {tdp:g}%", 25])
    elif tdp >= 10:
        reasons.append([f"price cut {tdp:g}%", 15])
    elif tdp >= 5:
        reasons.append([f"price cut {tdp:g}%", 8])
    if n >= 3:
        reasons.append([f"{n} separate price cuts", 8])
    elif n == 2:
        reasons.append(["2 separate price cuts", 5])
    dom, listed = market_days(r, today)
    on = f"{dom} days on market" + (f" (listed {listed:%b} {listed.day}, {listed.year})" if listed else "")
    if dom >= 730:
        reasons.append([on, 15])
    elif dom >= 365:
        reasons.append([on, 10])
    elif dom >= 180:
        reasons.append([on, 5])
    hits = set(nominee(r).get("hits") or ())
    if hits & COMPANY_HITS:
        reasons.append(["company-held seller (company / share transfer offered)", 5])
    if "stale-but-bumping" in hits:
        reasons.append(["stale listing the seller keeps bumping", 5])
    hits = keyword_hits(r)
    if hits:
        reasons.append([f"keywords: {', '.join(hits)}", min(25, 15 + 5 * (len(hits) - 1))])
    uv = unit_value(r)
    c = comps.get(comp_key(r)) if uv else None
    if c:
        ratio = uv[1] / c[0]
        if ratio >= 0.05:                     # below that it is a data error, not a deal
            pct = round(ratio * 100)
            where = r.get("rg") or "province"
            if ratio <= 0.40:
                reasons.append([f"{pct}% of {where} median {uv[0]} ({c[1]} comps)", 20])
            elif ratio <= 0.60:
                reasons.append([f"{pct}% of {where} median {uv[0]} ({c[1]} comps)", 12])
            elif ratio <= 0.75:
                reasons.append([f"{pct}% of {where} median {uv[0]} ({c[1]} comps)", 6])
    return min(100, sum(p for _, p in reasons)), reasons

def apply_lift(r, score, reasons):
    """distress = max(distress without our previous part, score); only ever raises the rest."""
    prev = r.get("th_distress_lift") or 0
    had = r.get("distress")
    base = max(0, (had or 0) - prev)
    new = max(base, score)
    lift = new - base
    bd = [x for x in (r.get("distress_breakdown") or []) if not str(x[0]).startswith(TAG)]
    if lift > 0:
        top = max(reasons, key=lambda x: x[1])[0] if reasons else ""
        bd.append([f"{TAG}: {top}"[:120], lift])
        r["th_distress_lift"] = lift
    else:
        r.pop("th_distress_lift", None)
    if had is not None or new > 0:
        r["distress"] = new
    if bd:
        r["distress_breakdown"] = bd
    elif "distress_breakdown" in r:
        r.pop("distress_breakdown")

def apply(listings, today=None):
    thai = [r for r in listings if r.get("cf") == "Thailand"]
    comps = comparables(thai)
    for r in thai:
        if "published_cut_pct" in r and not published_cut_current(r, today):
            r.pop("published_cut_pct")    # last year's cut has expired; price_history_thb keeps the record
        s, why = score_row(r, comps, today)
        r["th_distress_score"] = s
        r["th_distress_reasons"] = why
        tags = tags_of(why)
        if tags:
            r["th_distress_tags"] = tags
        else:
            r.pop("th_distress_tags", None)
        apply_lift(r, s, why)
    return thai

def source(r):
    rb = r.get("rb") or ""
    return rb.split("+")[0] if rb.startswith("src:") else (r.get("source_platform") or "other")

# keywords first: "keywords: NPA, below appraisal" is wording, not the origin or a published discount
REASON_KINDS = (("keywords", "urgent-sale keywords"), ("NPA", "NPA / AMC origin"), ("court auction", "NPA / AMC origin"),
                ("below appraisal", "below appraisal"), ("separate price cuts", "repeated price cuts"),
                ("price cut", "price cut"), ("days on market", "stale on market"),
                ("company-held seller", "company-held seller"), ("keeps bumping", "bumped while stale"),
                ("median", "below province median"))
KIND_TAG = {"NPA / AMC origin": "npa", "below appraisal": "below-appraisal", "repeated price cuts": "repeated-cuts",
            "price cut": "price-cut", "company-held seller": "company-seller", "bumped while stale": "bumped",
            "urgent-sale keywords": "urgent-wording", "below province median": "below-median"}

def reason_kind(why):
    for key, kind in REASON_KINDS:
        if key in why:
            return kind
    return why

def tags_of(reasons):
    """[[reason, points], ...] -> sorted slugs; time on market becomes stale-180d / stale-365d / stale-730d."""
    tags = set()
    for why, pts in reasons:
        kind = reason_kind(why)
        if kind == "stale on market":
            tags.add({5: "stale-180d", 10: "stale-365d"}.get(pts, "stale-730d"))
        elif kind in KIND_TAG:
            tags.add(KIND_TAG[kind])
    return sorted(tags)

def report(thai):
    hot = [r for r in thai if r.get("th_distress_score", 0) >= 30]
    top = sorted(hot, key=lambda r: (r["th_distress_score"], -(r.get("usd") or 0)), reverse=True)[:TOP_N]
    keys = ("u", "name", "rg", "a", "tp", "usd", "lp", "cur", "m2", "rai", "baht_rai", "lat", "lon", "code",
            "npa", "npa_bank", "distress_type", "appraised_thb", "discount_pct", "total_drop_pct",
            "days_on_market", "distress", "th_distress_score", "th_distress_reasons", "th_distress_tags")
    rc = Counter()
    for r in hot:
        for why, _ in r["th_distress_reasons"]:
            rc[reason_kind(why)] += 1
    return {
        "generated": date.today().isoformat(),
        "counts": {
            "thai_rows": len(thai),
            "npa_rows": sum(1 for r in thai if is_npa(r)),
            "score_ge_30": len(hot),
            "score_ge_50": sum(1 for r in thai if r["th_distress_score"] >= 50),
            "score_ge_70": sum(1 for r in thai if r["th_distress_score"] >= 70),
            "by_province": dict(Counter(r.get("rg") or "" for r in hot).most_common()),
            "by_source": dict(Counter(source(r) for r in hot).most_common()),
            "by_reason": dict(rc.most_common()),
            "by_distress_type": dict(Counter(r.get("distress_type") or "listing" for r in hot).most_common()),
        },
        "top": [{k: r.get(k) for k in keys if r.get(k) is not None} for r in top],
    }

def write_atomic(path, data, compact=True):
    if shards.store_for(path) is not None:   # docs/listings.json: the shard store writes atomically itself
        shards.write_json(path, data)
        return
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".th_distress_", suffix=".json", dir=d)
    try:
        with os.fdopen(fd, "w") as f:
            if compact:
                json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
            else:
                json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise

def main(argv=None):
    ap = argparse.ArgumentParser(description="Thai distress score")
    ap.add_argument("--listings", default=LISTINGS)
    ap.add_argument("--out", default=None, help="report path (default docs/th_distress.json next to listings)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.listings)), "th_distress.json")
    listings = shards.read_json(a.listings)
    before = Counter()
    for r in listings:
        if r.get("cf") == "Thailand":
            before["distress>=30"] += (r.get("distress") or 0) >= 30
    thai = apply(listings)
    rep = report(thai)
    c = rep["counts"]
    after = sum(1 for r in thai if (r.get("distress") or 0) >= 30)
    print(f"Thai rows {c['thai_rows']}  npa {c['npa_rows']}  score>=30 {c['score_ge_30']}  >=50 {c['score_ge_50']}  "
          f">=70 {c['score_ge_70']}  distress>=30 {before['distress>=30']} -> {after}", file=sys.stderr)
    for r in rep["top"][:10]:
        print(f"  {r['th_distress_score']:>3}  {r.get('tp', ''):<9} {r.get('rg', ''):<20} THB {r.get('lp', '')!s:>12}  "
              f"{'; '.join(w for w, _ in r['th_distress_reasons'])[:110]}", file=sys.stderr)
    if a.dry_run:
        return 0
    write_atomic(a.listings, listings)
    write_atomic(out, rep, compact=False)
    print(f"wrote {a.listings} and {out}", file=sys.stderr)
    return 0

if __name__ == "__main__":
    sys.exit(main())
