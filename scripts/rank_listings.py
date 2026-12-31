"""Market-relative scores for cleaned listings. Run with --report for a read-only audit."""
import argparse
import json
import logging
import math
import re
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import shards, th_local_comps
    from .th_distress_signals import is_npa
else:
    import shards
    import th_local_comps
    from th_distress_signals import is_npa

# Positive budgets sum to 100. Setting takes the best signal, so a beachfront
# description, short coast distance and view score cannot earn three votes.
WEIGHTS = {
    "percentile": 32,   # share of cohort peers that cost more per m² (or per bed; capped in BED_CAPPED markets)
    "discount": 8,      # how far below the cohort median; full marks at 50% off
    "scale": 15,        # land area vs 5 ac, living area vs 90 m² (flats) / 200 m²
    "setting": 25,      # best of sea / lift / lake distance, view score, view words, station walk
    "motivation": 15,   # strongest of price cut (15%), days listed (1 yr), distress
    "quality": 5,       # baseline for a usable row; the penalties below take it away
    # Penalties, subtracted from the total.
    "no_price": 35, "no_pin": 20, "no_photo": 5, "approx": 5,
    "no_area": 8, "estimated": 12, "restricted": 12, "warning": 4,
    "outlier": 30,      # suspiciously cheap vs cohort, or a probable area error
    "deal": 35,         # deal-killer found on the listing page
    "bench": 10,        # bonus: high view and a deep, supported discount (bench_deal)
}
MIN_COMPS = 8
# Bedroom counts say nothing about floor area, so in these markets a per-bed cohort never earns
# discount points, a strong signal or a "cheaper than" reason: its percentile counts at most this much
# (neutral). Other markets keep their per-bed scoring unchanged.
BED_PERCENTILE = .5
BED_CAPPED = {"Cyprus"}
BED_NOTE = "⚖ bedroom comps only"   # kept in the published feed (prepare_feeds), where other reasons are trimmed
MIN_LOCAL_PEERS = th_local_comps.MIN_PEERS
MIN_THAI_LAND_RATIO = .05
MIN_DEEP_DISCOUNT_PEERS = 10
MIN_UNKNOWN_TENURE_PEERS = 10
MAX_LOCAL_RATIO = 6  # Withhold estimates above a 500% premium.
MIN_AREA_M2 = {"land": 50, "villa": 15, "house": 15, "apartment": 15}
MIN_CANDIDATE, MIN_STRONG = 40, 60
# Aim to fit the current markets in the 600-row table while retaining small markets.
TOP_SHARE, COUNTRY_FLOOR, REGION_CAP = 0.005, 10, 25
# docs/top_picks.json is the app's first paint, so it stays a few MB however big
# the catalogue gets: every top row, then strong rows taken a country at a time.
PREVIEW_MAX = 5000
LISTINGS = Path(__file__).resolve().parents[1] / "docs" / "listings.json"
SLIM_FIELDS = """
    u code cf rg a tp lat lon usd upm ac m2 living_m2 beds v coast_km ski_km
    view_score walk_min loc_approx days_on_market total_drop_pct first_seen
    rank_score rank_tier rank_reasons tenure_class comp drop_30d_pct living_unknown bench pin_flag comp_thin_n
    comp_basis
""".split()


def number(x, default=0):
    return x if type(x) in (int, float) and math.isfinite(x) else default


def plot_only_home(r):
    """A home whose source says its living area is unknown (living_unknown: set only by the Thai bank-NPA
    scraper th_auction_scrape.py when a house's usable area is not published; m2 is then its plot): its
    plot is never scored as living space. Every other row is scored exactly as before."""
    return bool(r.get("living_unknown")) and not number(r.get("living_m2"))


def area(r):
    if (r.get("tp") or "land") == "land":
        return number(r.get("m2")) or number(r.get("plot_m2")) or number(r.get("ac")) * 4046.86
    return number(r.get("living_m2")) or number(r.get("m2"))


WATER = {"waterfront", "beachfront", "sea_view", "sea_visible", "ocean", "ocean_view", "water_view"}


def standout_view(r):
    # A short distance to shore alone does not establish a view.
    if r.get("pin_flag") or r.get("v") in ("no_view", "none") or r.get("view_verified") is False:
        return False
    # Headlands may have measured open water but no listing view tag.
    score = number(r.get("view_score"))
    outlook = (score >= 40 and number(r.get("view_deg")) >= 90 and number(r.get("elev_m")) >= 20
               and 0 <= number(r.get("coast_km"), -1) <= 2 and not r.get("loc_approx"))
    return r.get("v") in WATER or score >= 60 or outlook


THAI_PROVINCES = {
    "phangnga": "Phang Nga", "พังงา": "Phang Nga",
    "krabi/andaman": "Krabi", "กระบี่": "Krabi",
    "suratthani": "Surat Thani", "สุราษฎร์ธานี": "Surat Thani", "ตราด": "Trat",
    "buriram": "Buri Ram", "sisaket": "Si Sa Ket", "prachinburi": "Prachin Buri",
}


def thai_island(label):
    # Portals append a province either in parentheses or directly after the island.
    compact = re.sub(r"\s*\(.*\)$", "", label).replace(" ", "")
    for name, pattern in (
        ("Koh Samui", r"(?:(?:koh?)?samui|เกาะสมุย)(?:suratthani|สุราษฎร์ธานี)?"),
        ("Koh Phangan", r"(?:(?:koh?)?phangan|เกาะพะงัน)(?:suratthani|สุราษฎร์ธานี)?"),
        ("Koh Chang", r"(?:koh?chang|เกาะช้าง)(?:trat|ตราด)?"),
    ):
        if re.fullmatch(pattern, compact):
            return name


def market_area(r):
    def clean(text):
        return re.sub(r"[-_\s]+", " ", str(text or "").casefold()).strip()
    region, district = clean(r.get("rg")), clean(r.get("a"))
    if r.get("cf") == "Thailand":
        # Some portals put the island in the province field, others in the district.
        island = thai_island(district)
        if island:
            return island, ""
        region = thai_island(region) or THAI_PROVINCES.get(region.replace(" ", ""), region.title())
        if THAI_PROVINCES.get(district.replace(" ", ""), district.title()) == region:
            district = ""
        return region, district
    return region.title(), district if district != region else ""


THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")


def thai_tenure(r):
    """Classify the interest offered, not just the underlying deed. Preserve raw tenure."""
    fields = ("tenure", "ownership", "land_ownership", "ownership_type", "title_deed", "deed_type",
              "title", "name", "desc", "description", "perks", "title_note")
    text = " ".join(str(r.get(k) or "") for k in fields).casefold()
    # Several Thai merges stamp a default deed on every row, including BAM's
    # apartment "Freehold". DotProperty's bare Chanote is extracted from the ad.
    deed = str(r.get("t") or "").strip().casefold()
    if not re.match(r"chanote\s*\((?:thai|verify)\)", deed) and deed != "freehold":
        text += " " + deed
    text = re.sub(r"[-_‐‑–—]+", " ", text)
    # Verified Santikhiri Estate plots convey a lease plus a company share.
    # Portal rows can give only the underlying Chanote and the project slug.
    project = " ".join(str(r.get(k) or "") for k in ("project", "a", "u"))
    if ((r.get("tp") or "land") == "land"
            and (re.search(r"\bsantikhiri[\s-]+estate\b", project, re.I)
                 or re.search(r"\b(?:at|in) santikhiri estate\b|^santikhiri estate\b",
                              str(r.get("name") or r.get("title") or ""), re.I))):
        return "company_share"
    if (r.get("company_owned") is True or r.get("share_transfer") is True
            or any(str(r.get(k)).casefold() in ("company", "share", "shares", "thai company", "บริษัท", "บริษัทไทย")
                   for k in ("tenure", "ownership", "land_ownership", "ownership_type"))
            or str(r.get("name") or "").strip() in ("บริษัท", "บริษัทไทย")
            or re.search(r"พร้อม\s*บริษัท|ในนาม\s*บริษัท|ถือหุ้น|โอนหุ้น|ขายหุ้น", text)
            or re.search(r"\b(?:bvi|sharehold(?:ing|er)?|(?:estate|company|equity|ownership) shares?"
                         r"|shares? (?:sale|transfer|structure|in (?:a |the )?company)|company (?:owned|ownership|sale|transfer)"
                         r"|(?:sold |sale )?with (?:a |the )?(?:thai )?company|thai company freehold)\b", text)):
        return "company_share"
    title_quality = r["nominee"].get("title_q") if isinstance(r.get("nominee"), dict) else None
    # Thai numerals read like ASCII ones ("สัญญาเช่า ๑ ปี").
    text = text.translate(THAI_DIGITS)
    # A negated label ("ขายขาด ไม่ใช่ลีซโฮลด์", "not leasehold") is no lease evidence.
    text = re.sub(r"(?:ไม่\s*ใช่|ไม่\s*ได้|มิ\s*ใช่)\s*(?:เป็น\s*)?(?:ลี[สซ]\s*โฮลด์?|สิทธิ์?\s*(?:การ\s*)?เช่า|สัญญา\s*เช่า|การ\s*เช่า)"
                  r"|\b(?:not|non|no)\s*(?:a\s*)?lease(?:\s*hold)?\b", " ", text)
    # A short contract attached to a sitting tenant is the tenant's, not the
    # interest sold: "sold with tenant on a 10-year lease", "tenanted, 6 month
    # lease agreement", "พร้อมผู้เช่า สัญญาเช่าระยะสั้น 1 ปี". Under 15 years
    # or two years of months; anything longer is a lease being sold.
    short = r"(?:(?<!\d)(?:[1-9]|1[0-4])\s*(?:ปี|years?\b|yrs?\b|y\b)|(?<!\d)(?:[1-9]|1\d|2[0-4])\s*(?:เดือน|months?\b))"
    # Keep the term attached to the tenant. In "tenanted land for sale on
    # a 10-year lease", the intervening words attach it to the land instead.
    contract = r"(?:contract|agreement|term)s?"
    text = re.sub(r"\b(tenant(?:ed|s)?)\b\s*(?:,\s*)?(?:(?:is\s+)?(?:on|under|with|for)\s+|\(\s*)?"
                  rf"(?:an?\s+)?{short}\s*(?:(?:lease\s+)?{contract}|leases?)\b"
                  rf"(?!\s+(?:hold|rights?|transfer|for sale|only|{contract})\b)", r"\1 ", text)
    # An explicit sale of lease or tenancy rights or of a lease contract wins
    # over everything else, before any tenant or option wording is removed:
    # สิทธิ(์)การเช่า lease rights, สิทธิการเป็นผู้เช่า the right to be the
    # tenant (never the end of กรรมสิทธิ์ ownership), เซ้ง lease transfer,
    # ลีส/ลีซโฮลด์ leasehold, ขายสัญญาเช่า / สัญญาเช่าระยะยาว a lease contract
    # for sale. In English any remaining "N-year lease" or "on (a) lease"
    # describes the asset offered ("sea view land on a 10-year lease").
    if (title_quality == "lease" or r.get("leasehold") is True or number(r.get("lease_years")) > 0
            or re.search(r"(?<!กรรม)สิทธิ์?\s*(?:(?:ใน\s*)?การ\s*(?:เป็น\s*ผู้\s*)?)?เช่า|เซ้ง|ลี[สซ]\s*โฮลด์?"
                         # ขาย/โอนสิทธิ์ผู้เช่า: selling or transferring the tenant's rights.
                         r"|(?:ขาย|โอน)\s*สิทธิ์?\s*(?:การ\s*)?(?:เป็น\s*)?ผู้\s*เช่า|(?<!กรรม)สิทธิ์?ผู้\s*เช่า"
                         r"|ขาย\s*สัญญา\s*เช่า|สัญญา\s*เช่า\s*ระยะ\s*ยาว"
                         r"|\b(?:lease\s*(?:hold\s*)?rights?|rights?\s*of\s*(?:the\s*)?lease|lease\s*transfer"
                         r"|leasing\s*rights?|assignment\s*of\s*(?:the\s*)?lease"
                         r"|\d+\s*(?:years?|yrs?|y)\s*(?:long\s*(?:term\s*)?)?lease(?:\s*hold)?"
                         r"|(?<!or )(?<!and )on\s*(?:a\s*|an\s*)?(?:long\s*(?:term\s*)?)?lease(?:\s*hold)?)\b",
                         text)):
        return "leasehold"
    # Tenant and management marketing (rental income, a sitting tenant, a
    # rental pool) describes how a home earns, not the interest being sold.
    # Drop it first so it neither reads as a lease nor overrides a deed.
    # Where it is present, an explicitly short contract (under 15 years or
    # two years of months: สัญญาเช่า 1 ปี, "(10-year contract)") is the
    # tenant's, so it goes too. Longer or open terms are a lease being sold.
    tenanted = re.search(r"ผู้\s*เช่า|ค่า\s*เช่า|\b(?:rental|rent|leasing|letting)\s*(?:income|yields?|returns?|pool"
                         r"|programs?|programmes?|management|services?|guarantee[ds]?)\b|\btenant(?:ed|s)?\b", text)
    text = re.sub(r"\b(?:rental|rent|leasing|letting)\s*(?:income|yields?|returns?|pool|programs?|programmes?"
                  r"|management|services?|guarantee[ds]?|history|potential|business)\b"
                  r"|\bready\s*to\s*(?:rent|lease|let)\b|\b(?:sold\s*)?with\s*(?:a\s*|an\s*|the\s*)?(?:sitting\s*|existing\s*)?tenants?\b"
                  r"|\btenant(?:ed|s)?\b", " ", text)
    # A bare สัญญาเช่า is the tenant's only right after the tenant phrase.
    text = re.sub(rf"(?:รายได้\s*)?ค่า\s*เช่า|(?:พร้อม|มี)?\s*ผู้\s*เช่า(?:\s*(?:แล้ว|อยู่|เดิม))?(?:\s*{short})?"
                  rf"(?:[\s,(]*(?:มี\s*)?สัญญา\s*เช่า(?:\s*ระยะ\s*สั้น(?:\s*{short})?|(?!\s*(?:\d|ระยะ))))?"
                  r"|(?:การันตี|รับประกัน)\s*(?:รายได้|ผลตอบแทน)", " ", text)
    if tenanted:
        # Rental income alone can explain a short contract, never an English
        # lease elsewhere in the ad. Tenant-specific leases were removed above.
        text = re.sub(rf"สัญญา\s*เช่า\s*(?:ระยะ(?:\s*(?:เวลา|สั้น))?\s*)?{short}|สัญญา\s*เช่า\s*ระยะ\s*สั้น"
                      rf"|(?:\b(?:on|under|with|for)\s*|\(\s*)(?:an?\s+)?{short}\s*{contract}\b", " ", text)
    # Lease contracts and terms also win before sale-or-rent options are
    # removed: สัญญาเช่า lease contract, เช่า 30 ปี / ระยะเวลาเช่า a lease term.
    if re.search(r"สัญญา\s*เช่า|เช่า\s*(?:ระยะ\s*เวลา|\d{2}\s*ปี|สามสิบ|ยี่สิบ)|ระยะ\s*เวลา\s*เช่า"
                 r"|\blease\s*(?:hold\s*)?(?:contract|agreement|term)\b", text):
        return "leasehold"
    # A lease option does not make the sale price a lease premium. Remove
    # only the option wording so separate evidence of a lease still wins.
    # Freehold is read from the same text: a dual offer alone stays unknown,
    # but a deed or a standalone freehold claim elsewhere still counts.
    sale = r"(?:sale|free\s*hold)"
    lease = r"(?:long\s*(?:term\s*)?)?lease(?:\s*hold)?"
    either = r"\s*(?:or|and|&|/)\s*"
    offer = re.sub(rf"\b(?:{sale}{either}{lease}|{lease}{either}{sale}|lease\s+to\s+own)\b", "", text)
    # Thai sale-or-rent offers ("ขาย/ให้เช่า", "ขาย หรือเช่า ระยะยาว",
    # "ให้เช่า ขาย"). Either a connector or the rent verb ให้/ปล่อย must join
    # them: a bare "เช่าระยะยาว ขาย…" across fields is a lease sale.
    th_or = r"\s*(?:หรือ|และ|/|&)\s*"
    rent = r"(?:ให้|ปล่อย)\s*เช่า(?:\s*ระยะ\s*ยาว)?"
    offer = re.sub(rf"ขาย(?:{th_or}(?:ให้|ปล่อย)?\s*เช่า(?:\s*ระยะ\s*ยาว)?|\s*{rent})"
                   rf"|(?:{rent}|เช่า(?:\s*ระยะ\s*ยาว)?(?={th_or}))(?:{th_or}|\s*)ขาย", "", offer)
    if (re.search(r"\bleas(?:e|ed|es|ing|e\s*hold)\b|\bless(?:ee|or)s?\b"
                  r"|\b\d{2}\s*(?:years?|yrs?|y)\s*(?:term|contract|tenure)\b|\b\d{2}\s*\+\s*\d{2}(?:\s*\+\s*\d{2})?\s*(?:years?\b|yrs?\b|y\b|ปี)"
                  r"|เช่า\s*(?:ระยะ\s*ยาว|\d+\s*ปี)", offer)):
        return "leasehold"
    # Any other rent or lease wording (for rent) leaves the offered
    # interest unclear. It never counts as freehold.
    if (title_quality in ("ns3", "ns3g", "other") or "เช่า" in offer
            or re.search(r"\b(?:no|not) (?:chanote|freehold)\b|ไม่มีโฉนด", text)):
        return "unknown"
    if (title_quality == "chanote" or r.get("freehold") is True or re.search(r"\b(?:free\s*hold|chanote?)\b|โฉนด", offer)):
        return "freehold"
    return "unknown"


def tenure_pool(r):
    """Unlabelled Thai sales can support ordinary sales, never leases or shares."""
    tenure = r.get("tenure_class")
    return tenure if tenure in ("leasehold", "company_share") else None


def indicative_only(r, n, local):
    """Use low confidence instead of a fixed haircut: lease terms and share rights vary.
    Unknown subjects still require ten local peers from the ordinary sale pool.
    """
    return r.get("cf") == "Thailand" and (
        not local or r["tenure_class"] in ("leasehold", "company_share")
        or (r["tenure_class"] == "unknown" and n < MIN_UNKNOWN_TENURE_PEERS))


def market_ask(r):
    """Share the ranker's eligibility blocks with the peer pool."""
    return (r.get("cf") and r.get("u") and not th_local_comps.invalid_pin(r) and 1000 <= number(r.get("usd")) <= 500_000_000
            and r.get("tp") != "abandoned_ski" and not str(r.get("rb") or "").startswith("src:snowrecon")
            and not (r.get("area_est") or r.get("price_is_official") or r.get("poa") or r.get("price_suspect")
                     or r.get("deal") or r.get("restricted_foreign")))


def suspect_area(tp, size, usd):
    # A missing area (zero) can still use the bedroom fallback.
    return (size < 0 or 0 < size < MIN_AREA_M2.get(tp, 0) or
            (tp == "land" and size > 100_000 and 1000 <= usd <= 500_000_000
             and usd * 4046.86 / size < 400))


def comparison(r):
    """Ordered cohorts. Only local keys with a size band can yield a fair value."""
    cf, tp = r.get("cf"), r.get("tp") or "land"
    usd, size = number(r.get("usd")), area(r)
    if not market_ask(r) or suspect_area(tp, size, usd):
        return 0, []
    rg, district = market_area(r)
    if cf == "Thailand" and rg in THAI_ISLANDS:
        # The whole island is the local market, whatever locality a portal adds.
        district = ""
    if size <= 0:
        beds = number(r.get("beds"))
        if tp not in ("villa", "house", "apartment") or beds <= 0:
            return 0, []
        return usd, [(cf, tp, region, "beds", beds) for region in ((rg, None) if rg else (None,))]
    unit = usd / size
    if not math.isfinite(unit) or unit <= 0:
        return 0, []
    # Villa listings sometimes give only lot area. Never pool those with floor areas.
    if (tp in ("villa", "house") and not r.get("living_m2")
            and ((th_local_comps.applies(r) and plot_only_home(r))
                 or (number(r.get("plot_m2")) > 0 and abs(size - r["plot_m2"]) <= 1))):
        tp += "_plot"
    if tp == "land":
        limits = (250, 1012, 4047, 20234, 101172, 400000)
    elif tp.endswith("_plot"):
        limits = (400, 1600, 6400)
    elif tp == "apartment":
        limits = (40, 70, 120, 300)
    else:
        limits = (80, 150, 300, 900)
    band = bisect_right(limits, size)
    keys = []
    if rg:
        local = (cf, tp, rg, band)
        if standout_view(r):
            if district:
                keys.append((*local, district, "view"))
            keys.append((*local, None, "view"))
        if district:
            keys.append((*local, district))
        keys += [local, (cf, tp, rg, None)]
    keys += [(cf, tp, None, band), (cf, tp, None, None)]
    return unit, keys


VERIFY_REGIONAL = "⚠ verify price: far below regional asks"


def local_key(key):
    return bool(key[2]) and isinstance(key[3], int)


# market_area() puts these island amphoe in the region slot, so the
# island-wide size band is their local market.
THAI_ISLANDS = ("Koh Samui", "Koh Phangan", "Koh Chang")


def district_key(key):
    return local_key(key) and (len(key) > 4 and bool(key[4])
                               or key[0] == "Thailand" and key[2] in THAI_ISLANDS)


def peer_stats(values, unit):
    """Median and fraction strictly above the subject, skipping one sorted occurrence."""
    end = bisect_right(values, unit)
    n = len(values) - 1
    def peer(i):
        return values[i + (i >= end - 1)]
    return (peer((n - 1) // 2) + peer(n // 2)) / 2, (len(values) - end) / n


def flag_thai_price_outliers(rows, urls):
    """Check all land sizes and views together before building narrower comp pools."""
    districts = defaultdict(list)
    for r in rows:
        r.pop("price_suspect", None)
        if (r.get("cf") != "Thailand" or (r.get("tp") or "land") != "land"
                or urls[r.get("u")] != 1 or not market_ask(r)):
            continue
        size = area(r)
        if not size or suspect_area("land", size, r["usd"]):
            continue
        region, district = market_area(r)
        # The island amphoe are normalized into the region slot. Never
        # substitute a province-wide median for a missing district.
        if region in THAI_ISLANDS:
            district = ""
        elif not region or not district:
            continue
        # The 5% unit-error screen needs the whole district even for rare
        # interests. This median never supplies a valuation or rank points.
        districts[region, district].append((r, r["usd"] * 1600 / size))

    for plots in districts.values():
        values = sorted(unit for r, unit in plots if r.get("pin_flag") != "at sea")
        for r, unit in plots:
            # Bank and AMC lots can be much larger than the district's town
            # plots. Keep their asks as peers and let size-band comps judge them.
            if r.get("npa_code") or is_npa(r, include_auctions=False):
                continue
            # Five other land asks. An at-sea subject is judged but never a peer.
            sea = r.get("pin_flag") == "at sea"
            if len(values) - (not sea) < MIN_LOCAL_PEERS:
                continue
            pool = sorted(values + [unit]) if sea else values
            median, _ = peer_stats(pool, unit)
            if unit < MIN_THAI_LAND_RATIO * median:
                r["price_suspect"] = True
                r.pop("distressed", None)  # cleaner's cheap-for-area badge


def needs_discount_verification(ratio, n):
    return ratio < .5 and n < MIN_DEEP_DISCOUNT_PEERS


def has_photo(r):
    images = r.get("imgs")
    return isinstance(images, list) and any(isinstance(src, str) and src.strip() for src in images)


def local_comp(r, key, n, mid, ratio, cohort=None):
    discount = round(100 * (1 - ratio), 1)
    # At parity the price component is 30/60. Full credit at 30% below.
    # Count only the strongest motivation signal, even if it also feeds distress.
    price = min(60, max(0, 30 + discount))
    comp = dict(scope="area" if district_key(key) else "region", n=n,
                usd_m2=round(mid, 5), fair_usd=round(mid * area(r)), discount_pct=discount,
                value=round(price + 40 * motivation(r)[0]))
    if key[1] == "land" or key[1].endswith("_plot"):
        comp["usd_rai"] = round(mid * 1600, 2)
    low = indicative_only(r, n, cohort.radius_km if cohort else comp["scope"] == "area")
    if r.get("cf") == "Thailand" and needs_discount_verification(ratio, n):
        low = True
    if cohort:
        low = low or bool(r.get("pin_flag"))
        comp.update(scope="radius" if cohort.radius_km else "region", radius_km=cohort.radius_km,
                    view_matched=cohort.view_matched, confidence="low" if low else "local")
    elif len(key) == 6:
        comp["view"] = True
    if low:
        comp["confidence"] = "low"
        comp.pop("discount_pct")
        comp.pop("value")
        return comp
    if (.2 <= ratio <= 1 and not needs_discount_verification(ratio, n)
            and not r.get("loc_approx") and (standout_view(r) or confirmed_open_view(r)) and has_photo(r)
            # The app reads the published bit directly: veto it at the source.
            and not bench_flag(r) and not not_buildable(r)):
        comp["priority"] = True
    return comp


def acquisition(r):
    """Require a photo even when reading a previously annotated listing. A
    verification flag or known farm / unbuildable land vetoes the promotion."""
    comp = r.get("comp") or {}
    if r.get("tenure_class") and indicative_only(
            r, number(comp.get("n")), comp.get("scope") in ("area", "radius")):
        return False
    if th_local_comps.applies(r) and (
            r.get("pin_flag") or r.get("loc_approx") or "comp_thin_n" in r
            or comp.get("radius_km") not in th_local_comps.RADII
            or number(comp.get("n")) < MIN_LOCAL_PEERS or comp.get("confidence") != "local"):
        return False
    return bool(comp.get("priority") and has_photo(r) and not bench_flag(r)
                and not not_buildable(r))


# Benchmark: every market, one asking-price yardstick per row
#
# `comp` above is tuned for Top Picks (size bands, view cohorts, Thai price
# guards) and covers every eligible Thai plot and home. `bench`
# is a simpler, all-country companion: the trimmed median USD/m² of the finest
# locality (district, then region, then country) holding BENCH_MIN peers of
# the same basis and size band, after log-space IQR outlier removal.
# Feeds convert asks to `usd`, so cohorts mix source currencies safely.
#
#   bench = {lvl, n, usd_m2, [rai], disc, conf, score, [flag]}
#
# `disc` is % below the benchmark (negative means above it). `score` (0-100)
# weighs discount, view or shore, seller leverage and confidence. A flagged
# row ("verify area" / "verify price") keeps its numbers but has no score.
BENCH_MIN = {"district": 8, "region": 8, "country": 12}
BENCH_BANDS = {"land": (1000, 5000, 20000, 100000)}  # m²; built homes are unbanded
BENCH_IQR_K = 1.5  # fences, spread and medians use peers only, never the subject
# Land far larger than the local norm at a fraction of the local unit ask is
# usually a misparsed area (or a whole-zone listing), not a bargain.
BENCH_AREA_SCALE, BENCH_AREA_RATIO = 20, .3
BENCH_PRICE_RATIO = .2  # 80% below any benchmark: verify the ask before trusting it
DEAL_VIEW, DEAL_DISCOUNT = 60, 30
BENCH_PUBLISH_DISC = 10  # the full feed keeps other rows' benchmarks out (preview keeps all)
BENCH_COMP_AGREE = 10  # a local comp under 10% off vetoes the benchmark promotion


# Known land use. An explicit source field wins; listing text is a fallback.
# Agricultural and unbuildable land is priced in its own pool and never
# promoted automatically. A plot described as both is "mixed": it stays in the
# building-land pool but is never promoted either. Negations ("negrađevinsko",
# "not buildable") are read first, and words that name the place (Šumber,
# Kneževi Vinogradi) or a nearby feature ("overlooking a vineyard", "uz
# maslinik") say nothing about the parcel's own use.
UNBUILDABLE = re.compile(
    r"\b(?:unbuildable|non[- ]?buildable|not buildable|no building permits?|forest ?land|"
    # "ne građevinsko", "NE-građevinsko", "negradjevinsko": any spacing or punctuation.
    r"ne[\s\-–.,/]*gra(?:đ|dj)evinsk\w*|(?:nije|izvan|van)[\s\-–.,/]+gra(?:đ|dj)evinsk\w*|"
    r"non edificabile|no edificable|(?:no|non) urbanizable|inconstructible|"
    r"šum[aeiu]|šumom|šumama|pošumljen\w*|šumsk\w* (?:zemlji\w*|parcel\w*|čestic\w*|površin\w*|teren\w*|posjed\w*)|"
    r"freiland|grünland)\b|市街化調整区域|山林|保安林", re.I)
AGRICULTURAL = re.compile(
    r"\b(?:(?<!non-)(?<!non )agricultur\w*|farm ?land|arable|pastures?|orchards?|vineyards?|olive groves?|"
    r"plantation|poljo?p\w*|oranic\w*|livad(?:a|e|u|om|ama)|pašnja\w*|maslinik\w*|"
    r"vinograd(?:a|e|i|u|om|ima)?|voćnja\w*|agricol\w*|r[uú]stic[oa]|landwirtschaft\w*|"
    r"ackerland|weideland|sor ?por ?kor|s\.?p\.?k\.?)\b|農地|田畑|ส\.ป\.ก", re.I)
BUILDING = re.compile(
    r"\b(?:građevinsk\w*|gradjevinsk\w*|građ\.|building (?:plot|land|permit)|buildable|residential|"
    r"bauland|bauplatz|wohngebiet|edificabile|edificable|urbani[sz]able|terreno urbano|"
    r"construction land|zoned for)|住居|商業", re.I)
# A use word right after one of these, in the same phrase (no comma or dash
# between), describes the surroundings.
NEARBY = re.compile(
    r"((?:overlooking|near|nearby|next to|close to|beside|adjacent to|surrounded by|bordering|borders?|"
    r"views? (?:of|over|to|across)|facing|opposite|uz|pored|pokraj|kraj|blizu|u blizini|"
    r"pogled(?:om)? na|graniči\w*|okružen\w*|iznad|ispod))\s+(?:\w+\s+){0,2}$", re.I)
NOT_BUILDABLE = ("agricultural", "unbuildable", "mixed")


def mentions(pattern, text, places):
    """Spans of `pattern` that describe the parcel itself."""
    found = []
    for m in pattern.finditer(text):
        if m.group(0).casefold() in places:
            continue
        near = NEARBY.search(text[max(0, m.start() - 40):m.start()])
        # A cue that is the locality itself ("Donji Kraj", "Uz") is no preposition.
        if near and not set(re.findall(r"\w+", near.group(1).casefold())) <= places:
            continue
        found.append(m.span())
    return found


def land_use(r):
    """'agricultural', 'unbuildable', 'mixed', 'building' or None (unknown)."""
    if r.get("ag_land") is True:
        return "agricultural"
    places = {w.casefold() for k in ("a", "city", "rg") for w in re.findall(r"\w+", str(r.get(k) or ""))}
    zoning = str(r.get("zoning") or r.get("land_status") or "")
    for text in (zoning, " ".join(str(r.get(k) or "") for k in ("name", "desc"))):
        if not text.strip():
            continue
        unbuildable = mentions(UNBUILDABLE, text, places)
        # Read negations first so "not buildable" never counts as buildable.
        rest = text
        for start, end in unbuildable:
            rest = rest[:start] + " " * (end - start) + rest[end:]
        farm = mentions(AGRICULTURAL, rest, places)
        building = mentions(BUILDING, rest, places)
        if (farm or unbuildable) and building:
            return "mixed"
        if unbuildable:
            return "unbuildable"
        if farm:
            return "agricultural"
        if building:
            return "building"
    return None


def not_buildable(r):
    """Known farm / unbuildable land, or a home on a registered agricultural parcel."""
    return r.get("ag_land") is True or ((r.get("tp") or "land") == "land" and land_use(r) in NOT_BUILDABLE)


def bench_basis(r):
    tp = r.get("tp") or "land"
    if tp == "land":
        return "land_rural" if land_use(r) in ("agricultural", "unbuildable") else "land"
    if tp not in ("villa", "house", "apartment") or plot_only_home(r):
        return None
    # A home whose only area is its lot is priced per lot m², never per floor m².
    if not r.get("living_m2") and number(r.get("plot_m2")) > 0 and abs(area(r) - r["plot_m2"]) <= 1:
        return None
    return "apartment" if tp == "apartment" else "house"


def bench_keys(r, basis, size):
    """Finest first. Each level is (level, banded key, all-size key)."""
    cf = r.get("cf")
    region, district = market_area(r)
    if cf == "Thailand" and region in THAI_ISLANDS:
        # As in comparison(): the island is one market, whatever the locality.
        district = ""
    limits = BENCH_BANDS.get(basis[:4])
    band = bisect_right(limits, size) if limits else None
    basis = (basis, tenure_pool(r))
    places = [("district", (region, district)) if region and district else None,
              ("region", (region, None)) if region else None, ("country", (None, None))]
    return [(level, (basis, cf, *place, band), (basis, cf, *place, None))
            for level, place in filter(None, places)]


def pick(values, start, skip, j):
    """values[start:] without the element at absolute index `skip`, item j."""
    k = start + j
    return values[k + 1] if skip is not None and start <= skip <= k else values[k]


def peer_quantile(values, skip, q):
    n = len(values) - (skip is not None)
    i = (n - 1) * q
    lo = math.floor(i)
    a, b = pick(values, 0, skip, lo), pick(values, 0, skip, min(lo + 1, n - 1))
    return a + (b - a) * (i - lo)


def peer_cohort(values, skip):
    """Peer-only statistics of sorted log units without values[skip]: (median of
    the IQR inliers, inlier count, log IQR, lower fence). The subject never
    widens its own fences or spread. O(log n)."""
    q1, q3 = peer_quantile(values, skip, .25), peer_quantile(values, skip, .75)
    lo, hi = q1 - BENCH_IQR_K * (q3 - q1), q3 + BENCH_IQR_K * (q3 - q1)
    a, b = bisect_left(values, lo), bisect_right(values, hi)
    inside = skip if a <= skip < b else None
    n = b - a - (inside is not None)
    if n <= 0:
        return None
    mid = (pick(values, a, inside, (n - 1) // 2) + pick(values, a, inside, n // 2)) / 2
    return mid, n, q3 - q1, lo


def confidence(level, n, spread):
    # A national yardstick says little about one plot's value.
    if level == "country":
        return "low"
    points = {"district": 2, "region": 1}[level]
    points += 2 if n >= 25 else 1 if n >= 12 else 0
    # A log IQR of .7 means the middle half spans about 2x.
    points += 1 if spread <= .7 else -1 if spread > 1.2 else 0
    # Medium needs a district, or a region with a large, not-wide sample.
    return "high" if points >= 4 else "medium" if points >= 3 else "low"


def outlook(r):
    """0-1 view or shore strength. Shore distance alone stays below a view."""
    if r.get("pin_flag"):
        return 0
    if r.get("v") in ("no_view", "none") or r.get("view_verified") is False:
        return min(1, number(r.get("view_score")) / 100) * .5
    tag = {"beachfront": 1, "waterfront": 1, "ocean": .9, "ocean_view": .9,
           "sea_view": .8, "water_view": .7, "sea_visible": .6}.get(r.get("v"), 0)
    km = number(r.get("coast_km"), -1)
    shore = 0 if r.get("loc_approx") or km < 0 else (
        .7 if km <= .2 else .6 if km <= .5 else .45 if km <= 1 else .3 if km <= 2 else .1 if km <= 5 else 0)
    return max(min(1, number(r.get("view_score")) / 100), tag, shore)


def deal_score(r, disc, conf):
    leverage = motivation(r)[0]
    return round(40 * min(1, max(0, disc / 50)) + 30 * outlook(r) + 20 * leverage
                 + {"high": 10, "medium": 6, "low": 2}[conf])


class Pool:
    """One cohort. Each signature (a plot listed by several agencies shares its
    rounded price and size) contributes one value: the mean of its sorted log
    units, so the result never depends on input order."""

    def __init__(self, groups):
        self.rep = {sig: math.fsum(sorted(units)) / len(units) for sig, units in groups.items()}
        self.values = sorted(self.rep.values())

    def without(self, sig):
        """Peer statistics excluding the subject's whole signature."""
        return peer_cohort(self.values, bisect_left(self.values, self.rep[sig]))


def benchmark(rows, urls):
    """Annotate `bench` in place. A row never benchmarks against itself or its duplicates."""
    samples = defaultdict(lambda: defaultdict(list))   # key -> signature -> log units
    sizes = defaultdict(dict)                          # all-size key -> signature -> log area
    subjects = []
    for r in rows:
        if r.get("cf") == "Thailand":
            r["tenure_class"] = thai_tenure(r)
        r.pop("bench", None)
        basis = bench_basis(r)
        if not basis or urls[r.get("u")] != 1:
            continue
        if r.get("price_suspect"):
            r["bench"] = {"flag": "verify price"}
            continue
        if not market_ask(r):
            continue
        size, usd = area(r), number(r.get("usd"))
        if size <= 0:
            continue
        if suspect_area(r.get("tp") or "land", size, usd):
            r["bench"] = {"flag": "verify area"}
            continue
        unit = math.log(usd / size)
        sig = (round(usd, -2), round(size))
        keys = bench_keys(r, basis, size)
        # An at-sea pin (often a placeholder) is judged but never a peer.
        sea = r.get("pin_flag") == "at sea"
        for _, banded, whole in keys if not sea else ():
            samples[banded][sig].append(unit)
            samples[whole][sig].append(unit)
            sizes[whole][sig] = math.log(sig[1] or 1)
        subjects.append((r, basis, size, unit, sig, keys, sea))

    pools, areas = {}, {}
    def pool(key, extra=None):
        # More than the minimum, so a subject's peers can still reach it.
        if extra:
            groups = dict(samples[key])
            groups[extra[0]] = groups.get(extra[0], []) + [extra[1]]
            return Pool(groups) if len(groups) > BENCH_MIN["district"] else None
        if key not in pools:
            pools[key] = Pool(samples[key]) if len(samples[key]) > BENCH_MIN["district"] else None
        return pools[key]
    def area_values(key, extra=None):
        if key not in areas:
            areas[key] = sorted(sizes[key].values())
        if extra is not None and extra not in sizes[key]:
            return sorted(areas[key] + [math.log(extra[1] or 1)])
        return areas[key]

    for r, basis, size, unit, sig, keys, sea in subjects:
        flag = None
        extra = (sig, unit) if sea else None
        # Size check against the finest all-size locality with enough peers,
        # before (and without needing) a same-band benchmark.
        for level, _, whole in keys:
            p = pool(whole, extra)
            stats = p and p.without(sig)
            if level == "country" or not stats or stats[1] < BENCH_MIN[level]:
                continue
            values = area_values(whole, sig if sea else None)
            own = bisect_left(values, math.log(sig[1] or 1))
            typical = peer_quantile(values, own, .5)
            if (basis.startswith("land") and math.log(size) - typical >= math.log(BENCH_AREA_SCALE)
                    and unit - stats[0] < math.log(BENCH_AREA_RATIO)):
                flag = "verify area"
            break
        found = None
        for level, banded, _ in keys:
            p = pool(banded, extra)
            stats = p and p.without(sig)
            if stats and stats[1] >= BENCH_MIN[level]:
                found = level, *stats
                break
        if not found:
            if flag:
                r["bench"] = {"flag": flag}
            continue
        level, mid, n, spread, fence = found
        ratio = math.exp(unit - mid)
        disc = round(100 * (1 - ratio), 1)
        indicative = indicative_only(r, n, level == "district")
        conf = "low" if indicative else confidence(level, n, spread)
        fair = math.exp(mid)
        bench = dict(lvl=level, n=n, usd_m2=round(fair, 2) if fair < 100 else round(fair), disc=disc, conf=conf)
        if basis.startswith("land") and r.get("cf") == "Thailand":
            bench["rai"] = round(fair * 1600)
        # Below the peers' outlier fence and at least half off: check the ask first.
        if not flag and (ratio < BENCH_PRICE_RATIO or (unit < fence and ratio < .5)):
            flag = "verify price"
        if flag:
            bench["flag"] = flag
        elif not indicative and not r.get("pin_flag"):
            bench["score"] = deal_score(r, disc, conf)
        r["bench"] = bench


def bench_flag(r):
    return (r.get("bench") or {}).get("flag")


def personal(r):
    return bool(r.get("owner_pick") or r.get("user_added"))


def comp_disagrees(r):
    """A supported local comp (the valuation the app displays) that does not
    see the row as meaningfully below market."""
    comp = r.get("comp") or {}
    return "discount_pct" in comp and number(comp["discount_pct"]) < BENCH_COMP_AGREE


def bench_deal(r):
    """High view, deep supported discount, nothing to verify, buildable land,
    a photo and an exact pin, and no contradicting local comp."""
    # Thai land and homes have one price signal. The broader benchmark
    # still checks suspect areas/prices, but never awards another deal bonus.
    if th_local_comps.applies(r):
        return False
    # Nor may it promote a Thai condo without a supported local comp: a
    # regional, indicative or thin comp already declined the price signal,
    # and a missing one means no local pool was deep enough to judge it.
    comp = r.get("comp") or {}
    if r.get("cf") == "Thailand" and (comp.get("scope") not in ("area", "radius") or comp.get("confidence") == "low"
                                      or number(comp.get("n")) < MIN_LOCAL_PEERS):
        return False
    b = r.get("bench") or {}
    disc = number(b.get("disc"))
    return bool(not b.get("flag") and disc >= DEAL_DISCOUNT
                and b.get("conf") in ("high", "medium") and has_photo(r) and not r.get("loc_approx")
                # Deep discounts need as many peers as the comp engine asks for.
                and (disc < 50 or number(b.get("n")) >= MIN_DEEP_DISCOUNT_PEERS)
                and not not_buildable(r) and not comp_disagrees(r)
                and r.get("v") not in ("no_view", "none") and r.get("view_verified") is not False
                and (number(r.get("view_score")) >= DEAL_VIEW or confirmed_open_view(r)))


def setting(r):
    if r.get("pin_flag"):
        return 0, ""
    signals = [(0, "")]
    if not r.get("loc_approx"):
        for field, label, icon in (("coast_km", "sea", "🌊"), ("ski_km", "lift", "⛷"),
                                   ("lake_km", "lake", "🏞")):
            km = number(r.get(field), -1)
            if 0 <= km <= 5:
                strength = 1 if km <= .3 else .9 if km <= .5 else .8 if km <= 1 else .5 if km <= 2 else .2
                dist = f"{km * 1000:.0f} m" if km < 1 and label != "lift" else f"{km:g} km"
                signals.append((strength, f"{icon} {dist} to {label}"))
    view = number(r.get("view_score"))
    if view > 0:
        signals.append((min(1, view / 80), f"🌅 view {view:g}/100"))
    v = r.get("v")
    if v in ("beachfront", "waterfront", "sea_view", "sea_visible", "ocean", "ocean_view", "coastal", "mountain"):
        strength = {"coastal": .4, "mountain": .4, "sea_view": .8, "sea_visible": .75}.get(v, 1)
        signals.append((strength, "🌅 " + v.replace("_", " ")))
    walk = number(r.get("walk_min"), -1)
    if r.get("tp") == "apartment" and 0 <= walk <= 8:
        signals.append((1 if walk <= 3 else .8 if walk <= 5 else .4, f"🚉 {walk:g} min to station"))
    return max(signals)


def motivation(r):
    drops = r.get("price_drops")
    latest = drops[-1] if isinstance(drops, list) and drops else None
    cut = number(r.get("total_drop_pct"), number(latest.get("pct")) if isinstance(latest, dict) else 0)
    recent = number(r.get("drop_30d_pct"))
    days = max(number(r.get("days_on_market")), number(r.get("dom_src")))
    pressure = max(number(r.get("distress")), number(r.get("leverage")), number(r.get("pressure")))
    # History enrichment also incorporates cuts and age into distress. Use
    # the strongest signal to avoid counting that evidence twice.
    return max((0, ""), (min(1, recent / 10), f"📉 {recent:g}% cut in 30 days"),
               (min(1, cut / 15), f"📉 price cut {cut:g}%"),
               (min(1, days / 365), f"⏳ {days:g} days listed"),
               (min(1, pressure / 60), "🎯 seller pressure"))


# A verified open outlook is a selection criterion independent of terrain
# and bargain scores. "sea_visible" alone can be a partial glimpse.
def confirmed_open_view(r):
    return not r.get("pin_flag") and r.get("view_verified") is True and r.get("v") in (
        "waterfront", "beachfront", "sea_view", "ocean", "ocean_view",
        "panoramic", "lake_view", "water_view", "mountain_view")


def score(r, groups, duplicate=False, cohort=None, had_support=None):
    r.pop("comp", None)
    r.pop("comp_basis", None)
    w = WEIGHTS
    tp = r.get("tp") or "land"
    size, usd = area(r), number(r.get("usd"))
    valid_price = 1000 <= usd <= 500_000_000
    valid_pin = (not th_local_comps.invalid_pin(r) and abs(number(r.get("lat"), 91)) <= 90
                 and abs(number(r.get("lon"), 181)) <= 180)
    blocked = not valid_pin or not market_ask(r)
    warnings, reasons = [], []
    points = w["quality"]
    strong = 0
    unit, keys = (0, []) if duplicate else comparison(r)
    if r.get("price_suspect"):
        warnings.append("⚠ verify price and area: below 5% of district median per rai")
        points -= w["outlier"]
    if suspect_area(tp, size, usd):
        warnings.append(f"⚠ verify {tp} area")
        points -= w["outlier"]
        blocked = True
        keys = []
    if th_local_comps.applies(r):
        # Never let a national or unbanded pool contribute rank points here.
        if cohort and not cohort.radius_km:
            r["comp_thin_n"] = cohort.local_n
        keys = keys[:1] if cohort and len(cohort.values) > MIN_LOCAL_PEERS else []
    elif r.get("cf") == "Thailand":
        # A same-district apartment pool beats a region-wide view match.
        keys.sort(key=district_key, reverse=True)
    floor_percentile = .5 if "comp_thin_n" in r else 0
    unverified = False
    for key in keys:
        values = cohort.values if cohort else groups.get(key)
        if not values:
            continue
        mid, cheaper = peer_stats(values, unit)
        ratio = unit / mid
        local = bool(cohort.radius_km) if cohort else district_key(key)
        n = len(values) - 1
        regional = (cohort and r.get("pin_flag")) or (r.get("cf") == "Thailand" and not local)
        per_bed = key[3] == "beds" and r.get("cf") in BED_CAPPED
        if per_bed:
            r["comp_basis"] = "beds"
        # A typo or bait price is implausible against any pool. Thai radius
        # cohorts without a local radius keep the 5% district land screen.
        if ratio < .2 and not (cohort and regional):
            warnings.append("⚠ suspiciously cheap")
            points -= w["outlier"]
            blocked = True
            if per_bed:
                reasons.append(f"{BED_NOTE} ({key[4]:g}-bed): under a fifth of {n} bedroom peers' median ask, "
                               "verify the price")
            break
        if ratio < .2:
            # Distant regional asks are too loose to penalize a cheap Thai
            # plot or home, but it must be verified before any promotion.
            warnings.append(VERIFY_REGIONAL)
            unverified = True
        if regional:
            # Regional estimates never supply a local price signal.
            if (cohort or local_key(key)) and .2 <= ratio <= MAX_LOCAL_RATIO:
                r["comp"] = local_comp(r, key, n, mid, ratio, cohort)
                if not cohort:
                    # Judge a clean row as if priced at parity, like a thin local pool.
                    floor_percentile = .5 if ratio <= 1 else cheaper
            break
        indicative = indicative_only(r, n, local)
        if (cohort or local_key(key)) and not blocked and ratio <= MAX_LOCAL_RATIO:
            r["comp"] = local_comp(r, key, n, mid, ratio, cohort)
            if needs_discount_verification(ratio, n) and not tenure_pool(r):
                # Unknown sales also need the ordinary deep-discount check.
                # Withhold credit without penalizing a loss of previously sufficient peers.
                if r.get("cf") == "Thailand" and had_support and had_support(r, key):
                    indicative = True
                else:
                    warnings.append("⚠ verify price and area")
                    if r.get("cf") == "Thailand":
                        r["comp"]["verify"] = True
                    points -= w["outlier"]
                    blocked = True
                    break
        if indicative:
            # A premium gets its actual percentile, never the median floor.
            # This only distinguishes weak from standard, without price points.
            if n < MIN_DEEP_DISCOUNT_PEERS:
                floor_percentile = .5 if ratio <= 1 else cheaper
            break
        if per_bed:
            # Same bedroom count, any size: a low ask per bed is usually a smaller home, not a
            # discount. No discount points or leverage, and the app shows no per-m² comp.
            points += w["percentile"] * min(cheaper, BED_PERCENTILE)
            reasons.append(f"{BED_NOTE} ({key[4]:g}-bed): no floor area, no discount")
            break
        points += w["percentile"] * cheaper + w["discount"] * min(1, max(0, (1 - ratio) * 2))
        strong += cheaper >= .70 and ratio < 1
        if cheaper >= .6:
            basis = f"{key[4]:g}-bed homes" if key[3] == "beds" else ("plots" if tp == "land" else "homes") + " per m²"
            region = key[2] if key[0] == "Thailand" else r.get("rg")
            place = str(region if key[2] else key[0])[:28]
            if cohort:
                place = f"{place} ({cohort.radius_km} km)"
            reasons.append(f"💰 cheaper than {cheaper:.0%} of similar {basis} in {place}")
        break

    if size > 0 and not r.get("area_est") and not plot_only_home(r):
        target = 20234 if tp == "land" else 90 if tp == "apartment" else 200
        scale = min(1, math.sqrt(size / target))
        points += w["scale"] * scale
        strong += scale >= .7
        if scale >= .7:
            reasons.append(f"🌲 {size / 4046.86:.2f} ac" if tp == "land" else f"🏠 {size:,.0f} m²")
    for factor, (strength, reason) in (("setting", setting(r)), ("motivation", motivation(r))):
        points += w[factor] * strength
        strong += strength >= .70
        if strength >= .4:
            reasons.append(reason)
    # Personal picks keep their place; everything else waits for verification.
    flag = bench_flag(r)
    if flag:
        if not any(flag in x for x in warnings):
            warnings.insert(0, f"⚠ {flag}")
        blocked = blocked or not personal(r)
    view_deal = not blocked and bench_deal(r)
    if view_deal:
        b = r["bench"]
        points += w["bench"]
        basis = "plots" if (r.get("tp") or "land") == "land" else "homes"
        reasons.insert(0, f"💎 {b['disc']:g}% below {b['n']} {basis} in its {b['lvl']}")

    for condition, penalty, label in (
        (r.get("deal"), "deal", "deal-breaker"),
        (not valid_price, "no_price", "missing or invalid price"),
        (not valid_pin, "no_pin", "missing or invalid pin"),
        (r.get("restricted_foreign"), "restricted", "ownership restricted"),
        (r.get("area_est"), "estimated", "estimated area"),
        (size <= 0, "no_area", "no area"),
        (r.get("loc_approx"), "approx", "approximate pin"),
        (not has_photo(r), "no_photo", "no photos"),
        (r.get("warn"), "warning", "listing warning"),
    ):
        if condition:
            points -= w[penalty]
            warnings.append(f"⚠ {label}")
    if size <= 0 and not any(k in groups for k in keys):
        blocked = True
    result = max(0, min(100, round(points)))
    r["rank_score"] = result
    # A verified view or strong non-price signals cannot promote a lease sale.
    eligible = not blocked and not unverified and r.get("tenure_class") != "leasehold" and (
        confirmed_open_view(r) or (result >= MIN_CANDIDATE and (strong >= 2 or acquisition(r) or view_deal)))
    # A soft shoreline warning removes two scoring dimensions. Keep an
    # otherwise valid listing neutral even if the remaining points are few.
    # Far below regional asks holds back promotion only, never the floor.
    soft = r.get("pin_flag") == "at sea" or (
        warnings in ([], [VERIFY_REGIONAL]) and round(points + w["percentile"] * floor_percentile) >= 25)
    r["rank_tier"] = ("weak" if blocked or (result < 25 and not soft) else
                      "strong" if eligible and result >= MIN_STRONG else "standard")
    r["rank_reasons"] = (warnings[:1] + reasons + warnings[1:])[:4] or [
        "Limited comparable listings" if not any(k in groups for k in keys) else "No standout signals"]
    return eligible


def priority(r):
    return (not confirmed_open_view(r), not acquisition(r), not bench_deal(r),
            -r["rank_score"], r.get("u") or "")


def flag_cheap(rows):
    """Refresh the cleaner's bottom-quartile flag within each country and region."""
    def cohort_key(r):
        region = (r.get("cf"), r.get("rg"))
        # Cyprus homes use built m² and plots use lot m². Compare each on its own basis.
        if r.get("cf") == "Cyprus":
            return (*region, "land" if (r.get("tp") or "land") == "land" else "built")
        return region

    cohorts = defaultdict(list)
    for r in rows:
        upm = r.get("upm")
        if r.get("cf") and r.get("rg") and isinstance(upm, (int, float)) and upm > 0:
            cohorts[cohort_key(r)].append(upm)
    q1 = {key: sorted(vals)[len(vals) // 4] for key, vals in cohorts.items() if len(vals) >= 8}
    flagged = 0
    for r in rows:
        upm = r.get("upm")
        key = cohort_key(r)
        if key in q1 and isinstance(upm, (int, float)) and 0 < upm <= q1[key]:
            r["distressed"] = True
            flagged += 1
        elif r.get("distressed"):
            r.pop("distressed", None)
    return flagged


def rank_listings(rows):
    """Annotate in place, preserving source ratings and input order."""
    buckets = defaultdict(list)
    countries = Counter()
    # Cleanup normally deduplicates URLs. Exclude ambiguous duplicates on
    # independent re-ranks too, without deleting or reordering any rows.
    urls = Counter(r.get("u") for r in rows)
    th_local_comps.flag_pins(rows, market_area)
    flag_thai_price_outliers(rows, urls)
    benchmark(rows, urls)
    local = th_local_comps.LocalMarket()
    subjects = {}
    # Count support before the split only for the deep-discount guard.
    # Neither index below can supply the median, percentile or discount.
    unsplit = th_local_comps.LocalMarket()
    unsplit_counts = Counter()
    for r in rows:
        unit, keys = comparison(r) if urls[r.get("u")] == 1 else (0, [])
        if th_local_comps.applies(r):
            size = area(r)
            if unit > 0 and size > 0 and not r.get("loc_approx"):
                _, kind, region = keys[0][:3]
                key = (region, kind, not_buildable(r), tenure_pool(r))
                view = None if r.get("pin_flag") else number(r.get("view_score"), None)
                peer = th_local_comps.Peer(size, unit, r["lat"], r["lon"], view)
                # An at-sea pin (often a portal placeholder such as 10.0, 98.0)
                # is still judged against its region but never sets anyone's price.
                if r.get("pin_flag") != "at sea":
                    local.add(key, peer)
                    unsplit.add(key[:3], peer)
                subjects[id(r)] = (key, peer)
        elif unit > 0:
            for key in keys:
                buckets[tenure_pool(r), key].append(unit)
                if r.get("cf") == "Thailand":
                    unsplit_counts[key] += 1
        countries[r.get("cf")] += 1
    local.prepare()
    unsplit.prepare()

    def had_support(r, key):
        # Both counts include the subject. Repeat the same radius, size,
        # view and deduplication rules before attributing a loss to tenure.
        if id(r) in subjects:
            market_key, subject = subjects[id(r)]
            before = unsplit.select(market_key[:3], subject)
            return bool(before.radius_km) and len(before.values) > MIN_DEEP_DISCOUNT_PEERS
        return unsplit_counts[key] > MIN_DEEP_DISCOUNT_PEERS

    groups = defaultdict(dict)
    for (tenure, key), values in buckets.items():
        if len(values) >= (MIN_LOCAL_PEERS + 1 if local_key(key) else MIN_COMPS):
            values.sort()
            groups[tenure][key] = values
    candidates = defaultdict(list)
    for r in rows:
        cohort = local.select(*subjects[id(r)]) if id(r) in subjects else None
        if score(r, groups[tenure_pool(r)], duplicate=urls[r.get("u")] > 1, cohort=cohort,
                 had_support=had_support):
            candidates[r["cf"]].append(r)
    for cf, market in candidates.items():
        limit = max(COUNTRY_FLOOR, math.ceil(TOP_SHARE * countries[cf]))
        regions, seen = Counter(), set()
        for r in sorted(market, key=priority):
            # Known farm / unbuildable land is never an automatic Top Pick.
            if not_buildable(r) and not personal(r):
                continue
            region = market_area(r)[0] if cf == "Thailand" else r.get("rg")
            spot = (r["usd"], round(r["lat"], 3), round(r["lon"], 3))
            if regions[region] >= REGION_CAP or spot in seen:
                continue
            r["rank_tier"] = "top"
            regions[region] += 1
            seen.add(spot)
            if len(seen) >= limit:
                break
    return rows


def preview_rows(rows, limit=PREVIEW_MAX):
    """Top and strong rows in feed order, capped at `limit`.

    Top rows go first (if they alone pass the limit, each country keeps its
    COUNTRY_FLOOR best, then the best overall). Strong rows fill what is left
    one country at a time, best first, so small markets keep a share."""
    top = [r for r in rows if r["rank_tier"] == "top"]
    if len(top) > limit:
        by_cf = defaultdict(list)
        for r in sorted(top, key=priority):
            by_cf[r.get("cf")].append(r)
        floor = [r for market in by_cf.values() for r in market[:COUNTRY_FLOOR]]
        picked = {id(r) for r in sorted(floor, key=priority)[:limit]}
        rest = [r for r in sorted(top, key=priority) if id(r) not in picked]
        picked |= {id(r) for r in rest[:limit - len(picked)]}
    else:
        picked = {id(r) for r in top}
        queues = defaultdict(list)
        for r in sorted((r for r in rows if r["rank_tier"] == "strong"), key=priority):
            queues[r.get("cf")].append(r)
        queues = [q[::-1] for _, q in sorted(queues.items(), key=lambda kv: str(kv[0]))]
        while queues and len(picked) < limit:
            for q in queues:
                if len(picked) >= limit:
                    break
                picked.add(id(q.pop()))
            queues = [q for q in queues if q]
    return [r for r in rows if id(r) in picked]


def prepare_feeds(rows, limit=PREVIEW_MAX):
    rank_listings(rows)
    slim = []
    for row in preview_rows(rows, limit):
        item = {k: row[k] for k in SLIM_FIELDS if row.get(k) is not None}
        # Keep the initial Top Picks view filter consistent with the full shards.
        if row["rank_tier"] == "top":
            for key in ("name", "perks", "view_verified", "owner_pick", "user_added"):
                if row.get(key):
                    item[key] = row[key]
        if row.get("imgs"):
            item["imgs"] = row["imgs"][:1]
        slim.append(item)
    for row in rows:
        # The full feed ships through GitHub. Keep explanations for the default
        # view there, and for both tiers in the preview.
        if row["rank_tier"] != "top":
            # A benchmark flag needs no reason line: the app reads bench.flag.
            # The regional price warning has no flag, so it keeps its line.
            if row.get("price_suspect"):
                row["rank_reasons"] = row["rank_reasons"][:1]
            elif VERIFY_REGIONAL in row.get("rank_reasons", ()) and not bench_flag(row):
                row["rank_reasons"] = [VERIFY_REGIONAL]
            elif row.get("comp_basis") == "beds":
                # The app shows rank_reasons, not comp_basis: keep why there is no discount (and a warning).
                reasons = row.get("rank_reasons") or []
                row["rank_reasons"] = ([x for x in reasons[:1] if x.startswith("⚠")]
                                       + [x for x in reasons if x.startswith(BED_NOTE)])[:2]
            else:
                row.pop("rank_reasons", None)
            # Thai plots and homes always carry their computed basis. Other
            # markets publish estimates for top, view and motivated rows.
            if not (th_local_comps.applies(row) or standout_view(row) or confirmed_open_view(row)
                    or motivation(row)[0] >= .4):
                row.pop("comp", None)
            # Likewise keep benchmarks where they can be screened: below market or flagged.
            bench = row.get("bench") or {}
            if not (bench.get("flag") or number(bench.get("disc")) >= BENCH_PUBLISH_DISC):
                row.pop("bench", None)
    return {"counts": Counter(r.get("cf") or "" for r in rows), "total": len(rows), "rows": slim}


def invalidate_preview(path=LISTINGS):
    """Remove the preview beside a full feed that is about to change.

    The app falls back to the full feed when the preview is missing, so this
    keeps an interrupted refresh or a restored catalogue from showing old picks.
    """
    Path(path).with_name("top_picks.json").unlink(missing_ok=True)


def publish_shards(store, rows, preview, expect, countries=None):
    """Stage the shared preview and publish the full inventory or selected shards."""
    path = store.legacy
    with store.locked(), TemporaryDirectory(dir=path.parent) as tmp:
        if expect is not None:   # ranking ran unlocked: check again under the write lock
            shards.check_version(path, expect)
        staged = Path(tmp) / "top_picks.json"
        with staged.open("w", encoding="utf-8") as f:
            json.dump(preview, f, ensure_ascii=False, separators=(",", ":"))
        invalidate_preview(path)
        store.save(rows, countries)
        staged.replace(path.with_name("top_picks.json"))


def write_ranked(rows, path=LISTINGS, expect=None):
    """Publish `rows` and their preview. With `expect` (shards.version() taken
    when the rows were read), refuse before touching any file if the inventory
    changed in between."""
    path = Path(path)
    if expect is not None:
        shards.check_version(path, expect)
    try:
        preview = prepare_feeds(rows)
    except Exception:
        logging.exception("Ranking failed, writing unranked listings")
        # Both previous runs and a partly completed pass can leave rank fields.
        for row in rows:
            for key in ("rank_score", "rank_tier", "rank_reasons", "tenure_class", "comp", "bench", "pin_flag", "comp_thin_n"):
                row.pop(key, None)
        preview = {"counts": {}, "rows": []}

    # Stage both files on the destination filesystem. Write failures must
    # propagate, and a partial JSON document must never replace a good feed.
    store = shards.store_for(path)
    if store is not None:
        # docs/listings.json: the full feed is the per-country shards
        publish_shards(store, rows, preview, expect)
        return
    with shards.locked(path), TemporaryDirectory(dir=path.parent) as tmp:
        if expect is not None:
            shards.check_version(path, expect)
        feeds = ((path, rows), (path.with_name("top_picks.json"), preview))
        for dest, data in feeds:
            with (Path(tmp) / dest.name).open("w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        # Drop the old preview first. If the full feed is replaced and the
        # preview write then fails, the app loads the new full feed.
        invalidate_preview(path)
        for dest, _ in feeds:
            (Path(tmp) / dest.name).replace(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true", help="print country counts without writing files")
    args = parser.parse_args()
    rows = shards.read_json(LISTINGS)
    if not args.report:
        write_ranked(rows)
        return
    counts = defaultdict(Counter)
    for r in rank_listings(rows):
        counts[r.get("cf") or "Unknown"][r["rank_tier"]] += 1
    print("| Country | Top | Strong | Standard | Weak |")
    print("|---|---:|---:|---:|---:|")
    for cf, c in sorted(counts.items()) + [("Total", sum(counts.values(), Counter()))]:
        print(f'| {cf} | {c["top"]} | {c["strong"]} | {c["standard"]} | {c["weak"]} |')


if __name__ == "__main__":
    main()
