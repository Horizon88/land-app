"""For-sale homes and lots on propertyskipper (Bermuda) and Barbados Property Search.

python scripts/bermuda_barbados_scrape.py --limit 10 --max-minutes 2 --out /tmp/sample.json
python scripts/bermuda_barbados_scrape.py --countries bm,bb --max-minutes 30

Alternate public sale indexes under one run budget, reserving time to publish. --limit
counts unique ads examined per country including rejections. Skip POA, rentals,
unavailable and commercial ads. Only upsert fetched rows, never prune absences.
"""
import argparse
import datetime
import math
import re
from collections import Counter, defaultdict
from decimal import Decimal
from urllib.parse import parse_qsl, unquote, urljoin, urlsplit

import requests
from bs4 import NavigableString, Tag

if __package__:
    from . import shards
    from .fetch import robots_fetcher
    from .listings_update import edit_listings
    from .pacific_tax_haven import (Blocked, COMMERCIAL_TITLE, CONTACT, DASHES, OWNER_FIELD, PATH, TRAILING_OWNER,
                                    area_m2, blurb, for_sale, request_target, text)
    from .scrape_budget import publication, run_budget
    from .view_fields import TOWN_PIN, VIEW_CARRY
else:
    import shards
    from fetch import robots_fetcher
    from listings_update import edit_listings
    from pacific_tax_haven import (Blocked, COMMERCIAL_TITLE, CONTACT, DASHES, OWNER_FIELD, PATH, TRAILING_OWNER,
                                   area_m2, blurb, for_sale, request_target, text)
    from scrape_budget import publication, run_budget
    from view_fields import TOWN_PIN, VIEW_CARRY

COUNTRIES = {"bm": "Bermuda", "bb": "Barbados"}
SOURCES = {"bm": "propertyskipper", "bb": "Barbados Property Search"}
RB = {"bm": "src:propertyskipper-bm", "bb": "src:barbadospropertysearch-bb"}
BOX = {"bm": (32.23, 32.40, -64.90, -64.63), "bb": (13.03, 13.35, -59.66, -59.40)}
BM = "https://www.propertyskipper.com"
BB = "https://www.barbadospropertysearch.com"
FEEDS = {"bm": ("land", "residential"), "bb": ("bb",)}
INDEX = {"land": BM + "/properties/all/tender_type/sale/property_type/land",
         "residential": BM + "/properties/all/tender_type/sale/property_type/residential",
         "bb": BB + "/for-sale"}
LINK = {"bm": re.compile(re.escape(BM) + r"/property/[a-zA-Z0-9_-]+"),
        "bb": re.compile(re.escape(BB) + r"/for-sale/(?:[a-zA-Z0-9_.~-]|%[0-9a-fA-F]{2})+")}
# propertyskipper's geo.position is the same site-wide pin, including on
# search pages. Only use #map-display, or a marked approximate parish centre.
PARISHES = {
    "City of Hamilton": (32.294, -64.782), "Devonshire": (32.305, -64.755),
    "Hamilton Parish": (32.337, -64.727), "Paget": (32.282, -64.777),
    "Pembroke": (32.300, -64.795), "Sandys": (32.298, -64.868),
    "Smith's": (32.318, -64.733), "Southampton": (32.254, -64.837),
    "St. Georges": (32.380, -64.678), "Warwick": (32.266, -64.808),
}
TYPES = {"Land": "land", "House": "house", "Townhouse": "house", "Villa": "villa",
         "Condo": "apartment", "Apartment": "apartment", "Condo/Apartment": "apartment"}
SALE_LISTING = r"(?:(?:being )?(?:listed|offered|advertised|put up) |up )?for sale"
PRICE_RESTRICTION = r"(?:POA|POR|price on (?:request|application))"
LABELLED_PRICE = (rf"(?:the )?(?:(?:asking|sale|listing) )?price(?:\s*:\s*| is )"
                  rf"(?:{PRICE_RESTRICTION}|on (?:request|application))")
EXCLUDE = re.compile(r"\b(?:under offer|offer (?:(?:has been|was|is) )?accepted|in contract|reserved|pending|"
                     r"sale (?:agreed|completed|cancelled|canceled)|"
                     r"closed|subject to contract|withdrawn|off (?:the )?market|"
                     rf"unavailable|inactive|expired|(?:not|no longer) (?:currently )?(?:available|{SALE_LISTING}|on the market)|"
                     rf"lease only|fractional|time ?share|{PRICE_RESTRICTION})\b", re.I)
NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
PRICE_AMOUNT = rf"(?:(?P<prefix>USD?|BMD?|BBD|BDS)\s*)?\$?\s*(?P<amount>{NUMBER})"
PRICE_SUFFIX = r"(?:\s*(?P<suffix>USD?|BMD|BBD|BDS))?"
PRICE = re.compile(PRICE_AMOUNT + PRICE_SUFFIX, re.I)
CUR = {"US": "USD", "USD": "USD", "BBD": "BBD", "BDS": "BBD", "BMD": "BMD", "BM": "BMD"}
SQUARE_UNITS = (r"(?:sq\.?\s*(?:ft|feet|m(?:t|tr|eters?|etres?)?)\.?|"
                r"square\s+(?:feet|foot|met(?:er|re)s?)|ft[²2]|m\s*[²2])")
INDOOR_SIZE = re.compile(rf"{NUMBER}\s*{SQUARE_UNITS}", re.I)
SIZE = re.compile(rf"{NUMBER}\s*(?:{SQUARE_UNITS}|acres?)", re.I)


# Only accept a single measurement with the parcel as the subject. Nearby
# parks, surrounding developments and adjoining lots can also quote acreage.
LOT_SIZE = rf"({NUMBER}\s*-?\s*(?:acres?|{SQUARE_UNITS}))(?!\w)"
PARCEL = r"(?:lot|plot|parcel)"
LOT_SUBJECT = rf"(?:{PARCEL}(?: of land)?|land|site)"
BUILDING = r"(?:house|home|villa|townhouse|condo(?:minium)?|apartment|unit|residence)"
HOME = rf"(?:{BUILDING}|property)"
# Status text has hyphens folded to spaces. Allow bedroom/bathroom lists,
# but stop at a new subject, predicate or reference to another property.
PROPERTY = rf"(?:{HOME}|{LOT_SUBJECT}|listing)"
OTHER_PARCEL = r"(?:neighbou?ring|adjacent|adjoining|nearby)"
QUALIFIER = (rf"(?!(?:{PROPERTY}|{OTHER_PARCEL}|next|other|another|"
             r"across|beside|overlooks|near|of|and|with|in|on|the|an?|is|was|has)\b)\w+(?:-\w+)*,? ")
# "This second villa" identifies the listing. "The first villa" and
# "the show home" commonly identify a different unit in the development.
ORDINAL = r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|\d+(?:st|nd|rd|th))"
OTHER_UNIT = rf"(?:show|model|display|{ORDINAL}(?! (?:floor|storey|story|level)\b))"
DETERMINER = rf"(?:this |the (?!(?:{QUALIFIER}){{0,7}}{OTHER_UNIT} ))"
PLACE_WORD = rf"(?!(?:{PROPERTY}|is|was|has|and|but|which|that|sold|available)\b)(?:St\.|[\w'’]+)"
LOCATION = rf"(?:,?(?: (?:located|situated))? (?:in|at|on|near) {PLACE_WORD}(?: {PLACE_WORD}){{0,5}},?)?"
SUBJECT = rf"\b{DETERMINER}(?:{QUALIFIER}){{0,8}}{PROPERTY}{LOCATION}"
RENTAL_TERM = r"(?:(?:long|short) term )?"
RENTAL = rf"(?:for|to) {RENTAL_TERM}(?:rent(?:al)?|lease)"
RENTAL_NOUN = rf"(?:a )?{RENTAL_TERM}(?:rental|lease)"
STATUS_MODIFIER = r"(?:(?:just|already|now|[a-z]+ly) )*"
STATUS_LABEL = r"(?:(?:property|listing|sale) )?status(?:\s*:\s*|\s+)"
MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
         r"aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b")
# A bare digit is not a date ("sold 100% furnished").
PERIOD = r"(?:day|week|month|year)"
SALE_DATE = (rf"(?:{MONTH}|(?:19|20)\d\d\b|\d{{1,2}}(?:st|nd|rd|th)? (?:of )?{MONTH}|"
             r"\d{1,2}[./ -]\d{1,2}(?:[./ -]\d{2,4})?\b|"
             rf"yesterday|(?:last|this) {PERIOD}|\w+ {PERIOD}s? ago)")
# Body copy also discusses other homes and sale terms ("sold unfurnished").
# Require a statement about the listing or a standalone status announcement.
UNAVAILABLE = re.compile(
    rf"(?:^|[.!?]\s+)(?:{STATUS_LABEL})?(?:{PRICE_RESTRICTION}|{LABELLED_PRICE})(?=[.!?,;:]|$)|"
    rf"(?:^|[.!?]\s+){STATUS_MODIFIER}sold by\b|"
    rf"(?:^|[.!?]\s+){STATUS_LABEL}{STATUS_MODIFIER}(?:sold\b|{RENTAL}(?=[.!?,;:]|$))|"
    rf"{SUBJECT} (?:was|has(?: {STATUS_MODIFIER}been)?) {STATUS_MODIFIER}sold\b|"
    rf"(?:{SUBJECT} (?:is |has been )?|\bthis is |"
    rf"(?:^|[.!?]\s+)(?:{STATUS_LABEL}|{PROPERTY} (?={STATUS_MODIFIER}sold\b))?){STATUS_MODIFIER}"
    rf"(?:(?:(?:available|offered|listed) )?(?:only|exclusively) (?:available )?{RENTAL}|"
    rf"(?:(?:being )?(?:available|[a-z]+ed) )?(?:{RENTAL}|{RENTAL_NOUN})(?: only|[,;: ]+not (?:for )?sale)|"
    r"""(?:listed|marked|shown|advertised|recorded)(?: as)? ["'“‘]?sold|"""
    rf"sold(?=[.!?,;:]|$|\s*\(\s*(?:stc|subject to contract)\s*\)|"
    rf" (?:subject to contract|stc|out|as of|to|pending completion|"
    rf"and (?:is )?(?:now )?(?:unavailable|off (?:the )?market|(?:no longer|not) (?:available|for sale|on the market)))\b|"
    rf" on \d| \(?\s*(?:(?:on|in) )?{SALE_DATE})|"
    r"(?:no longer|not) (?:currently )?"
    rf"(?:{SALE_LISTING}|available(?! {RENTAL})|on the market)|"
    r"under (?:offer|contract)|(?:taken )?off (?:the )?market|withdrawn|unavailable|sale (?:agreed|pending)|"
    r"(?:pending|offer (?:(?:has been|was|is) )?accepted|sale (?:completed|cancelled|canceled|closed)|"
    r"subject to contract|in contract|reserved|closed|inactive|expired)(?=[.!?,;:]|$))\b", re.I)
PLANS = re.compile(rf"\bplans for {INDOOR_SIZE.pattern}", re.I)
# Count unit mentions independently of conversion. Fractions, words and
# unsupported units can all contradict an otherwise valid decimal acreage.
AREA_UNIT = re.compile(rf"(?<![a-z])(?:{SQUARE_UNITS}|acres?|ac|hectares?|ha|"
                       r"sq\.?\s*(?:yards?|yds?)|square yards?|yd[²2])(?![a-z0-9])", re.I)
# Require a price cue so zoning density ("two homes per acre") is harmless.
ASK_CURRENCY = r"(?:USD?|BMD?|BBD|BDS)"
ASK_AMOUNT = (rf"(?:{ASK_CURRENCY}\s*)?\$?\s*{NUMBER}"
              rf"(?:\s*(?:million|k|m)\b)?(?:\s*{ASK_CURRENCY}\b)?")
MONEY = rf"(?=\$|\b{ASK_CURRENCY}){ASK_AMOUNT}"
LARGE_AMOUNT = r"\b(?:\d{1,3}(?:,\d{3})+|\d{4,})\b"
PRICE_CUE = (r"\b(?:price(?:(?: is)? (?:shown|listed|quoted|advertised|given))?(?: is)?|"
             r"asking|priced|listed|offered)(?:\s*:)?"
             rf"(?: (?:of |at )?{ASK_AMOUNT}(?: is)?)?")
PER_UNIT = r"(?:\s*[(\[,:\-]?\s*(?:(?:on a )?per[\s-]+|/)\s*|\s+an?\s+)"
CARDINALS = "one two three four five six seven eight nine".split()
ONES = "(?:" + "|".join(CARDINALS) + ")"
WRITTEN_AREA = re.compile(rf"\b{ONES}(?=[ -]+{AREA_UNIT.pattern})", re.I)
WRITTEN_NUMBER = (rf"(?:{ONES}|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|"
                  rf"(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[- ]{ONES})?)")
WRITTEN_PERCENT = rf"\b{WRITTEN_NUMBER} per\s*cent\b"
FRACTION = (rf"(?:{WRITTEN_PERCENT}|\b(?:{ONES}[- ])?"
            r"(?:half|halves|thirds?|quarters?|fourths?|fifths?|sixths?|sevenths?|eighths?|"
            r"ninths?|tenths?|elevenths?|twelfths?|sixteenths?|thirty[- ]seconds?)\b|"
            r"\b\d+\s*/\s*\d+(?:\s*(?:st|nd|rd|th)\b)?|[¼½¾⅐-⅞]|"
            r"(?<![\w.])\d{1,2}(?:\.\d+)?\s*(?:%|per\s*cent\b))")
# Allow short noun phrases like "this 4-acre residential lot" without
# crossing a sentence or treating a percentage of the price as a share.
SUBJECT_NOUN = (r"(?:the |this |an? )?"
                r"(?:(?!(?:price|deposit|payment|cost|value)\b)[\w-]+(?:\.\d+[\w-]*)?,? ){0,5}")
OF_SUBJECT = rf"of {SUBJECT_NOUN}"
PORTION = (rf"(?:(?:{FRACTION}|\b(?:part|portion|section|share)) {OF_SUBJECT}|"
           rf"\bhalf (?=(?:the|this) ){SUBJECT_NOUN})")
EQUITY = rf"{FRACTION}[\s-]+equity(?: (?:in|of) {SUBJECT_NOUN}{PROPERTY})?\b"
HOME_PORTION = rf"(?:{PORTION}{HOME}\b|{EQUITY})"
SALE_TERMS = (rf"(?:(?:is|are|will be) )?{STATUS_MODIFIER}"
              rf"(?:{SALE_LISTING}|(?:being )?(?:sold|offered|available|"
              r"included in (?:this|the) (?:sale|(?:asking )?price)))\b")
SHARE_OFFER = re.compile(rf"(?:^|[.!?,;:] |\bonly ){FRACTION}[\s-]+{SALE_TERMS}|"
                         rf"\b(?:selling|offering|sale of) (?:only )?{FRACTION}(?=[.!?,;:]|$)", re.I)
# Look for an offer or identification of the property, not a nearby resort.
TIMESHARE_OFFER = (rf"(?:{SUBJECT} is |\b(?:this|it) is |\b(?:sold|offered|available|for sale) as |"
                   r"\b(?:selling|offering|sale of|for sale:?) )(?:a )?time[ -]?share\b|"
                   rf"\btime[ -]?share (?:ownership\b|{SALE_TERMS})|(?:^|[.!?] )(?:a )?time[ -]?share(?=[.!?]|$)")
# Limit share modifiers so "each of the villas shares a pool" remains a whole-home offer.
SHARE_COUNT = rf"(?:\d+|{WRITTEN_NUMBER})"
SHARE = r"(?:equal )?(?:ownership )?share"
SHARE_GROUP = rf"(?:the )?(?:(?:{SHARE_COUNT}|several|multiple) )?{SHARE}s\b"
# Require a sale predicate after the subject. A villa that shares a pool
# or a lot with a shared driveway is not itself a partial interest.
PRICED_SUBJECT = (r"(?:\s*:\s*| )(?:(?:is|are|will be) )?(?:priced\b|(?:offered|listed|available) at\b|"
                  r"(?:(?:offered|listed|available) for |for |costs? |will cost )?"
                  rf"(?:{MONEY}|{LARGE_AMOUNT}(?!\s*{AREA_UNIT.pattern})))")
SHARE_SUBJECT = rf"\bshares?(?: (?:in|of) {SUBJECT_NOUN}{PROPERTY})?"
FRACTIONAL_INTEREST = re.compile(
    rf"{TIMESHARE_OFFER}|"
    rf"(?:\b(?:buy(?:s|ing)?|purchase[sd]?|purchasing|selling|offering|sale of|for sale:?|listing offers|"
    rf"(?:listing|offer|sale) (?:(?:is )?for|represents))|"
    rf"(?:{PRICE_CUE}|{MONEY}) (?:for|represents|covers)) (?:only )?"
    rf"(?:(?:a (?:single )?)?{SHARE}\b|{SHARE_COUNT} {SHARE}s?\b|{SHARE}s (?:in|of) )|"
    rf"{SHARE_SUBJECT}(?: {SALE_TERMS}|{PRICED_SUBJECT})|"
    rf"\b(?:(?:{SHARE_COUNT}|each) of|(?:for sale|sold|offered|available) in) {SHARE_GROUP}|"
    rf"\bin shares? of {FRACTION}|"
    r"\bfractional[\s-]+(?:sale|basis)\b|"
    rf"(?:{FRACTION}[\s-]*|\b(?:fractional|partial|undivided)[\s-]+)"
    r"(?:(?:equity|ownership|undivided)[\s-]+)?(?:ownership|interests?|shares?|stakes?)\b|"
    rf"\b(?:sale|price) (?:is )?for (?:an? )?{FRACTION}(?: [\w-]+){{0,3}} in (?:the |this |an? )?{HOME}\b|"
    rf"{FRACTION} (?:is|will be) (?:being )?sold\b|"
    rf"\b(?:selling|offering|sale of|for sale:?|price (?:is )?for) (?:only )?{HOME_PORTION}"
    r"(?! (?:price|cost|value|financing|deposit|loan)\b)|"
    rf"{HOME_PORTION}(?: {SALE_TERMS}|(?=[.!?]|$))", re.I)
# A fraction must describe the offer, not e.g. a third floor or 24/7 security.
PARTIAL_LOT = re.compile(
    rf"\bpartial sale\b|{PORTION}{LOT_SUBJECT}\b(?! (?:price|cost|value)\b)|"
    rf"\b(?:selling|offering|sale of) (?:only )?{FRACTION}|"
    rf"{FRACTION}[\s-]*(?:{PARCEL}|only|{SALE_TERMS})\b", re.I)
AMBIGUOUS_LOT = re.compile(
    rf"\b(?:{PARCEL}s|{PARCEL}\s+#?\d+|sub-?div\w*|divided|split|separate\w*|adjoining|adjacent|"
    rf"(?:another|other|additional|second|remaining) {PARCEL}|"
    r"neighbou?ring|next door|(?:part|portion|section|share) of|parent parcel|hectares?|"
    r"fractional|undivided)\b", re.I)
LABEL_VALUE = re.compile(rf"\s*(?:[:-]|is|of)?\s*{LOT_SIZE}", re.I)
APPROX = r"(?:(?:about|approx\.?|approximately|around|roughly) )?"
# Recognize area expressions more broadly than we can convert. Require an
# area unit after ambiguous verbs ("the lot is 5 minutes from a park").
MEASUREMENT = (rf"{APPROX}(?:{NUMBER}(?:\s*{FRACTION})?|{FRACTION}|[a-z-]+)"
               rf"(?: of)?(?: an?)?\s*-?\s*{AREA_UNIT.pattern}")
AREA_LABEL = r"(?:(?:total|overall|combined) )?(?:size|area)"
LOT_LABEL = re.compile(rf"\b{LOT_SUBJECT}(?:[\s-]+{AREA_LABEL}\b|(?=\s*:\s*{MEASUREMENT}))", re.I)
ALTERNATIVE_SIZE = re.compile(rf"\s*(?:or|to|and|/|-)\s*{MEASUREMENT}", re.I)
CLAIM_VALUE = re.compile(rf"{APPROX}{LOT_SIZE}", re.I)
EQUIVALENT_SIZE = re.compile(rf"\s*\(\s*{APPROX}{LOT_SIZE}\s*\)", re.I)
EQUIVALENT_CLAIM = re.compile(rf"\s*\(\s*{MEASUREMENT}", re.I)
PARCEL_NOUN = rf"(?:building |residential )?{PARCEL}\b"
SHARE_NOUN = rf"{SHARE}\b"
SIZED_PARCEL = rf"({MEASUREMENT})\s+{PARCEL_NOUN}"
# The price must denote the deposit itself. Ordinary terms such as
# "10% of the price is the deposit" qualify only a portion of that price.
DEPOSIT_AMOUNT = PRICE_AMOUNT + r"(?:\s*(?P<scale>million|k|m)\b)?" + PRICE_SUFFIX
DEPOSIT_ASK = re.compile(
    rf"(?P<portion>{FRACTION} {OF_SUBJECT})?"
    r"(?:\bprice(?: (?:shown|listed|quoted|advertised|given))?"
    rf"|(?<![\w.,])(?=\S){DEPOSIT_AMOUNT})"
    r"(?:\s*:\s*| (?:is|represents|covers) (?:for )?)(?:only |just )?(?:the |an? )?"
    rf"(?:(?:{FRACTION}|{MONEY})[ -]+)?deposit\b", re.I)
DEPOSIT_FIRST = re.compile(rf"\bdeposit(?: is |:\s*){DEPOSIT_AMOUNT}\b(?![.,]\d|\s*(?:%|per\s*cent\b))", re.I)
# A unit price remains unsafe even if the advertised lot happens to
# match the structured acreage. Before a measured lot, require a price cue
# or a large amount so "1/2-acre lot" isn't read as a price per two acres.
LOT_PRICE = rf"(?:{PRICE_CUE}|{MONEY}|{LARGE_AMOUNT})"
UNIT_ASK = re.compile(
    rf"{LOT_PRICE}{PER_UNIT}{MEASUREMENT}|"
    rf"{PRICE_CUE}{PER_UNIT}{AREA_UNIT.pattern}|"
    rf"(?:\b(?:price(?: is)?|priced|asking)|\d(?:\s*(?:USD?|BMD|BBD|BDS|million|k|m))?)"
    rf"{PER_UNIT}(?:{AREA_UNIT.pattern}|{PARCEL_NOUN}|{SHARE_NOUN}|(?:site|unit)\b)|"
    rf"{LOT_PRICE}(?: for each (?:{PARCEL_NOUN}|(?:site|unit)\b)|"
    rf"(?:{PER_UNIT}| for (?:each|one|1|a) ){SHARE_NOUN}|"
    rf" for each {SIZED_PARCEL}|"
    rf" for (?:one|1|each) of (?:the )?(?:\w+ )?(?:{MEASUREMENT} )?{PARCEL}s\b)", re.I)
LAND_TOPIC = re.compile(rf"(?:(?:a|an|this|the) )?(?:{SIZED_PARCEL}|(?:{PARCEL}|land)\b(?! of\b))", re.I)
LOT_DESCRIPTION = re.compile(
    rf"(?:^|[.!?]\s+)(?:a |an |this |the )?{SIZED_PARCEL}"
    r"(?: (?:is (?:(?:offered|available) )?for sale|has planning permission))?(?=[.!?]|$)", re.I)
MEASURE_SUBJECT = rf"(?:{PARCEL} (?:measures|comprises|is)|(?:house|home|villa) sits on)"
LOT_MEASURE = re.compile(
    rf"(?:^|[.!?]\s+)(?:(?:this |the )?{MEASURE_SUBJECT}|(?:lot size|land area)\s*[:\-])\s*"
    rf"{LOT_SIZE}(?: of land)?(?=[.!?]|$)", re.I)
# An explicit contradiction can occur in running prose. Keep the stricter
# sentence boundaries above for inferring an otherwise missing size.
# Allow descriptive words on either side of the size, but don't cross
# another subject or a reference to a nearby parcel.
LOT_MODIFIERS = rf"(?:(?=[a-z])(?!(?:each|per|park|borders?|within|to)\b){QUALIFIER}){{0,4}}?"
OFFERED_AREA = re.compile(rf"(?:(?:\b(?:selling|offering|sale of|for sale:?) |"
                          rf"(?:{PRICE_CUE}|{MONEY}) for )"
                          rf"(?:only )?(?:(?:(?:an?|the|this) |(?<=: )){LOT_MODIFIERS})?({MEASUREMENT})|"
                          rf"\b({MEASUREMENT})(?: {LOT_MODIFIERS}{PARCEL_NOUN}| (?:out )?{OF_SUBJECT}{LOT_SUBJECT}|"
                          rf" (?:out )?of (?:the |this )?{MEASUREMENT})? (?={SALE_TERMS}))", re.I)
# An advertised group of lots or a price for each cannot value the parent parcel.
EACH_LOT_PRICE = re.compile(rf"\beach (?:{MEASUREMENT} )?{PARCEL_NOUN}{PRICED_SUBJECT}|"
                            rf"{LOT_PRICE} for (?:one|1|a single) {PARCEL_NOUN}", re.I)
MULTIPLE_LOTS = re.compile(
    rf"{PRICE_CUE}{PER_UNIT}(?:{PARCEL_NOUN}|(?:site|unit)\b)|"
    rf"\b{PARCEL}s {SALE_TERMS}|"
    rf"\b{PARCEL}s (?:of |measuring )?{MEASUREMENT} (?:each|apiece)\b|"
    rf"\b{PARCEL}s[,:]? (?:priced )?(?:at )?(?:USD? |BMD |BBD )?\$?\s*{NUMBER} each\b|"
    rf"\b(?:selling|offering|for sale:?) (?:\w+ )?(?:{MEASUREMENT} )?{PARCEL}s\b", re.I)
# The quantity and the per-parcel price can occur in separate sentences.
PLURAL_PARCEL = re.compile(rf"\b{PARCEL}s\b", re.I)
PRICE_EACH = re.compile(
    rf"(?:\$|\b(?:USD?|BMD|BBD|BDS|asking|priced at)\b)\s*{NUMBER}"
    r"(?:\s*(?:USD?|BMD|BBD|BDS|million|k|m))? (?:each|apiece)\b|"
    rf"{PRICE_CUE} for a {PARCEL_NOUN}", re.I)
# A subdivided parent's area cannot establish the size of an individual lot.
DIVISION = r"(?:split|(?:sub[ -]?)?divided)"
DIVIDED_PARCEL = re.compile(rf"\b{LOT_SUBJECT} (?:has been |is |was )?{DIVISION}\b|"
                            rf"\b{DIVISION} into \w+ {PARCEL}s\b", re.I)
LOT_PREDICATE = (rf"(?: (?:measures |comprises |(?:has|covers|spans) (?:an? )?{AREA_LABEL} of |"
                 rf"(?:is (?:an? )?|consists of |spans |covers |totals |extends to )(?={MEASUREMENT}))|"
                 rf",? (?:measuring|comprising|spanning|covering) |\s*[(,:-]\s*(?={MEASUREMENT}))")
LOT_CLAIM = re.compile(rf"(?:^|[.!?]\s+|\b(?:this|the|for sale:?|selling|offering) )"
                       rf"(?:{LOT_SUBJECT}(?: #?\d+[a-z]?)?(?: for sale)?{LOT_PREDICATE}|"
                       rf"property (?:measures|comprises|consists of|spans|covers|totals|is|sits on|"
                       rf"(?:has|covers|spans) (?:an? )?{AREA_LABEL} of) (?={MEASUREMENT})|"
                       rf"(?:house|home|villa) sits on (?={MEASUREMENT}))", re.I)
# A leading parcel can have descriptive copy after it. Only use this
# broader match to check an existing area, never to infer a missing one.
QUALIFIED_PARCEL = rf"({MEASUREMENT}) {LOT_MODIFIERS}{PARCEL}\b"
ON_PARCEL = r"(?:(?:is )?(?:set |located |situated |built |sitting )?|sits )on"
# Keep the building size separate from either "on a 1-acre lot" or "on a lot of 1 acre".
OFFERED_BUILDING = re.compile(
    rf"{APPROX}{NUMBER}\s*-?\s*{SQUARE_UNITS} (?:{QUALIFIER}){{0,4}}{BUILDING}\b(?! {LOT_SUBJECT}\b)", re.I)
BUILDING_ON = rf" {ON_PARCEL} (?:an? |the )?{LOT_MODIFIERS}"
BUILDING_ON_SIZE = re.compile(rf"{BUILDING_ON}{QUALIFIED_PARCEL}", re.I)
BUILDING_ON_LOT = re.compile(rf"{BUILDING_ON}{LOT_SUBJECT}(?: of |{LOT_PREDICATE})(?={MEASUREMENT})", re.I)
THIS_PARCEL = re.compile(
    rf"(?:(?:^|[.!?]\s+)(?:an? |the )?|\b(?:this (?:is )?|"
    rf"(?:this|the) {HOME} (?:is|{ON_PARCEL}) )(?:an? )?)"
    rf"{QUALIFIED_PARCEL}(?! (?:is )?(?:next door|nearby)\b)", re.I)
TITLE_PARCEL = re.compile(rf"\b{QUALIFIED_PARCEL}", re.I)


def normalize_square_units(raw):
    # Joining HTML text nodes separates the exponent in e.g. ft<sup>2</sup>.
    raw = re.sub(r"(?<![a-z])(ft|m|yd)\s*[2²]\b", r"\1²", raw, flags=re.I)
    return re.sub(r"(?<![a-z])s\.?\s*f\b", "ft²", raw, flags=re.I)


def described_lot(desc):
    # Plans can give a future building's size. Other measurements anywhere
    # in the description make the acreage unsafe for a price comparison.
    desc = normalize_square_units(" ".join(desc.split()))
    if (FRACTIONAL_INTEREST.search(desc) or PARTIAL_LOT.search(desc) or AMBIGUOUS_LOT.search(desc)
            or len(AREA_UNIT.findall(PLANS.sub("", desc))) != 1):
        return None
    match = LOT_DESCRIPTION.search(desc) or LOT_MEASURE.search(desc)
    if not match or not match[1].lower().endswith(("acre", "acres")):
        return None
    # Any other labeled measurement must veto inference, even if its value
    # has no recognizable unit. The matched phrase can itself be "Lot size: …".
    if LOT_LABEL.search(desc, 0, match.start()) or LOT_LABEL.search(desc, match.end()):
        return None
    return size(match[1].replace("-", " "))


def lot_agrees(lot, desc, *, headline=False):
    """Check structured sizes against explicit claims, not every nearby area."""
    desc = normalize_square_units(DASHES.sub("-", desc))
    # Compare simple written quantities too, without inferring new acreage
    # from free text or interpreting fractional terms like "one half".
    desc = WRITTEN_AREA.sub(lambda m: str(CARDINALS.index(m[0].lower()) + 1), desc)
    if (PARTIAL_LOT.search(desc) or DIVIDED_PARCEL.search(desc) or MULTIPLE_LOTS.search(desc)
            or EACH_LOT_PRICE.search(desc) or (PLURAL_PARCEL.search(desc) and PRICE_EACH.search(desc))):
        return False

    def agrees(value):
        if not value or size(value[1].replace("-", " ")) != lot:
            return False
        equivalent = EQUIVALENT_SIZE.match(desc, value.end())
        if not equivalent and EQUIVALENT_CLAIM.match(desc, value.end()):
            return False
        if equivalent and size(equivalent[1].replace("-", " ")) != lot:
            return False
        return not ALTERNATIVE_SIZE.match(desc, (equivalent or value).end())

    for offer in OFFERED_AREA.finditer(desc):
        if offer[2] and re.search(rf"\b{OTHER_PARCEL} $", desc[:offer.start()], re.I):
            continue
        start = offer.start(1) if offer[1] else offer.start(2)
        building = OFFERED_BUILDING.match(desc, start)
        if building:
            parcel = BUILDING_ON_SIZE.match(desc, building.end())
            claim = BUILDING_ON_LOT.match(desc, building.end())
            if (parcel and not agrees(parcel)) or (claim and not agrees(CLAIM_VALUE.match(desc, claim.end()))):
                return False
            continue
        if not agrees(CLAIM_VALUE.match(desc, start)):
            return False
    for label in LOT_LABEL.finditer(desc):
        if re.search(rf"\b{OTHER_PARCEL} $", desc[:label.start()], re.I):
            continue
        value = LABEL_VALUE.match(desc, label.end())
        if not agrees(value):
            return False
    for claim in LOT_CLAIM.finditer(desc):
        if not agrees(CLAIM_VALUE.match(desc, claim.end())):
            return False
    pattern = TITLE_PARCEL if headline else THIS_PARCEL
    return all(agrees(m) for m in pattern.finditer(desc))


def exact_usd(amount, cur):
    return amount / 2 if cur == "BBD" else amount


def price(code, raw):
    """Whole USD asks. Only propertyskipper specifies a default for bare dollars."""
    match = PRICE.fullmatch((raw or "").strip().upper())
    if not match or (match["prefix"] and match["suffix"]):
        return None
    cur = CUR.get(match["prefix"] or match["suffix"])
    if not cur and code == "bm" and raw.strip().startswith("$"):
        cur = "BMD"
    if cur not in ("USD", "BMD" if code == "bm" else "BBD"):
        return None
    local = match["amount"].replace(",", "")
    usd = exact_usd(Decimal(local), cur)
    if 10_000 <= usd <= 500_000_000:
        return dict(cur=cur, lp=local, usd=round(usd))


def same_price(ask, card):
    # Compare before rounding or converting to USD. Keep the portal's lp for display.
    return (ask is not None and card is not None and ask["cur"] == card["cur"]
            and Decimal(ask["lp"]) == Decimal(card["lp"]))


def detail_price(code, field, selector):
    """Only the portal’s own field label may accompany the nested amount."""
    if field:
        amount = text(field.select_one(selector))
        label = "Price:" if code == "bm" else "Sale Price:"
        if text(field) in (amount, f"{label} {amount}"):
            return price(code, amount)


def size(raw, *, indoor=False):
    raw = normalize_square_units((raw or "").strip().rstrip(".,;:").rstrip())
    if (INDOOR_SIZE if indoor else SIZE).fullmatch(raw):
        return area_m2(raw)


def measurement(values, *, indoor=False):
    """Reserve None for absent fields. Invalid or conflicting sizes cannot waive floor checks."""
    sizes = {size(value, indoor=indoor) for value in values if value}
    if sizes:
        return (sizes.pop() or 0) if len(sizes) == 1 else 0


def available_status(key, value):
    status = re.sub(r"[\s-]+", " ", DASHES.sub("-", value)).strip().casefold()
    # Propertyskipper also uses Availability for buyer eligibility.
    if key.casefold() == "availability" and status in {"bermudian", "international"}:
        return True
    return status in {"available", "for sale", "available for sale", "active"}


def deposit_matches(claim, ask):
    if not claim["amount"] or not ask:
        return True
    amount = Decimal(claim["amount"].replace(",", ""))
    if claim["scale"]:
        amount *= 1000 if claim["scale"].lower() == "k" else 1_000_000
    currency = claim["prefix"] or claim["suffix"]
    local = Decimal(ask["lp"])
    if not currency:
        return amount == local
    return exact_usd(amount, CUR[currency.upper()]) == exact_usd(local, ask["cur"])


def partial_ask(raw, ask=None):
    offer = normalize_square_units(DASHES.sub("-", raw))
    if UNIT_ASK.search(offer):
        return True
    for claim in DEPOSIT_ASK.finditer(offer):
        if not claim["portion"] and deposit_matches(claim, ask):
            return True
    return any(deposit_matches(claim, ask) for claim in DEPOSIT_FIRST.finditer(offer))


def sale_title(title, ask=None):
    title = re.sub(r"[\s-]+", " ", DASHES.sub("-", title or "")).strip()
    return (title and for_sale(status=[title]) and not EXCLUDE.search(title)
            and not FRACTIONAL_INTEREST.search(title) and not PARTIAL_LOT.search(title)
            and not EACH_LOT_PRICE.search(title) and not partial_ask(title, ask) and not COMMERCIAL_TITLE.search(title))


CONTACT_LINK = re.compile(
    r"^\s*(?:(?:tel|sms|mailto|whatsapp|telegram|tg|viber|signal):|"
    r"(?:https?:)?//(?:[\w-]+\.)*(?:wa\.me|whatsapp\.com|t\.me|m\.me|signal\.me)(?:[/?#:]|$))", re.I)


def mark_contacts(node):
    # Keep a contact marker so blurb can remove the surrounding solicitation
    # even when the visible label is just a name or an unformatted number.
    if node:
        for link in node.find_all("a", href=CONTACT_LINK):
            link.replace_with(" [contact] ")
        # Preserve label/value boundaries before joining inline tags or
        # flattening line breaks, including single-word owner names.
        for label in node.find_all(string=re.compile(rf"\b{OWNER_FIELD}\s*$", re.I)):
            if (re.fullmatch(OWNER_FIELD, label.strip(), re.I)
                    or getattr(label.next_sibling, "name", None) == "br"):
                label.replace_with(label.rstrip() + ": ")
    return node


def contact_path(path):
    # A title-derived slug loses label punctuation. Screen the decoded words
    # and never rewrite the slug, which could point to a different property.
    words = re.sub(r"[-_]+", " ", DASHES.sub("-", unquote(path)))
    return re.search(rf"\b(?:{OWNER_FIELD}|owned by)\b", words, re.I) or CONTACT.search(words)


def public_listing(code, url):
    return LINK[code].fullmatch(url) and not contact_path(urlsplit(url).path)


# Only publish public image transformations and cache hints. Unknown query
# parameters may carry signed access credentials, even on an HTTPS URL.
IMAGE_PARAMS = {"w", "h", "width", "height", "q", "quality", "fit", "crop", "format", "fm", "auto", "v"}


def public_image(url):
    if not isinstance(url, str) or not url.startswith("https://"):
        return False
    try:
        parts = urlsplit(url)
        if not parts.hostname or parts.username is not None or parts.fragment or contact_path(parts.path):
            return False
        return all(key.lower() in IMAGE_PARAMS and re.fullmatch(r"[\w.,-]+", value)
                   for key, value in parse_qsl(parts.query, keep_blank_values=True))
    except ValueError:
        return False


STATUS_CLASS = re.compile(r"(?:^|[-_])(?:badge|label|ribbon|status|sold)(?:[-_]|$)", re.I)
STATUS_FIELD = re.compile(r"(?:^|[-_])status(?:[-_]|$)", re.I)
RENTAL_BADGE = re.compile(
    rf"(?:{STATUS_LABEL})?{STATUS_MODIFIER}(?:(?:available|offered|listed) )?"
    rf"(?:{RENTAL}|{RENTAL_NOUN}|rented|leased)(?: only)?[.!]?", re.I)


def description(node):
    """Keep block breaks for standalone statuses, joining inline markup as prose."""
    blocks = {"p", "br", "div", "li", "section", "h1", "h2", "h3", "h4", "h5", "h6", "tr"}
    parts = []

    def visit(tag):
        for child in tag.children:
            if type(child) is NavigableString:
                # Preserve inline punctuation, ordinals and addresses split by <wbr>.
                parts.append(re.sub(r"\s+", " ", child))
            elif isinstance(child, Tag):
                # A status badge is a separate announcement even inside a paragraph.
                # Plain emphasis in "Sold fully furnished" remains inline.
                block = child.name in blocks or (
                    any(STATUS_CLASS.search(cls) for cls in child.get("class", []))
                    and text(child).casefold() == "sold")
                if block:
                    parts.append("\n")
                elif (isinstance(child.previous_sibling, Tag) and child.name not in ("sup", "wbr")
                      and child.previous_sibling.name != "wbr"):
                    # Adjacent formatted labels can be separate words without a text node.
                    parts.append(" ")
                visit(child)
                if block:
                    parts.append("\n")

    if node:
        visit(mark_contacts(node))
    return "\n".join(" ".join(line.split()) for line in "".join(parts).splitlines() if line.strip())


def partial_home(offer):
    # A standalone share is of the listed home unless the description has
    # shifted to its land ("A 4-acre lot. Only half is offered.").
    for share in SHARE_OFFER.finditer(offer):
        previous = re.split(r"(?<=[.!?])\s+", offer[:share.start()].strip())[-1]
        if not LAND_TOPIC.match(previous):
            return True
    return False


def unavailable(prose, *, badge=False):
    # Preserve label and announcement separators before folding hyphenated words.
    status = re.sub(r"\s*[•·●▪]\s*", ". ", DASHES.sub("-", prose))
    # A closing badge ends the status even when listing copy follows on the same line.
    status = re.sub(r"[\[(*_]+\s*(sold)\s*[\])*_]+", r"\1.", status, flags=re.I)
    status = re.sub(r"\b(status|sold)\s*[-|]", r"\1:", status, flags=re.I)
    status = re.sub(r"\s+([.!?,;:])", r"\1", status)
    status = re.sub(r"[\s-]+", " ", status).strip()
    return UNAVAILABLE.search(status) or (badge and RENTAL_BADGE.fullmatch(status))


def unavailable_badge(node):
    """Check the current card or detail block, skipping nested property cards."""
    def listing_container(tag):
        classes = tag.get("class", [])
        return (tag is node or "node-property-for-sale" in classes
                or ("item" in classes and tag.select_one("a.p-detail[href]") is not None))

    for badge in node.find_all(class_=STATUS_CLASS):
        if listing_container(badge) or badge.find_parent(listing_container) is not node:
            continue
        value = text(badge)
        if (unavailable(value, badge=True)
                or (any(STATUS_FIELD.search(cls) for cls in badge.get("class", []))
                    and not for_sale(status=[value]))):
            return True
    return False


def listing(code, url, ref, title, kind, parish, pin, ask, beds, image, desc, *,
            headlines=(), lot=None, living=None, construction=None, floor=None, unqualified=None):
    tp = TYPES.get(kind)
    if (not ask or not ref or not tp or not parish or blurb(parish) != parish
            or not sale_title(title, ask) or not public_listing(code, url)):
        return None
    # A share price cannot value the whole property. A partial parcel
    # invalidates either source of lot size, even a structured field.
    body = DASHES.sub("-", desc)
    offer = " ".join(body.split())
    if FRACTIONAL_INTEREST.search(offer) or partial_ask(offer, ask):
        return None
    # A block can start a new announcement or continue the previous sentence.
    for prose in {offer, body.replace("\n", ". ")}:
        if (tp != "land" and partial_home(prose)) or unavailable(prose):
            return None
        if lot and not lot_agrees(lot, prose):
            lot = None
    if lot and any(not lot_agrees(lot, field, headline=True) for field in (title, *headlines)):
        lot = None
    point = PARISHES.get(parish) if pin is None and code == "bm" else pin
    if not point or len(point) != 2:
        return None
    try:
        lat, lon = map(float, point)
    except (ValueError, TypeError):
        return None
    south, north, west, east = BOX[code]
    if not (south <= lat <= north and west <= lon <= east):
        return None
    # An owner label can identify either side of the separator. Only recover
    # a property title before such a label if a separate headline confirms it.
    name = blurb(title, 140)
    if not name:
        parts = re.split(r"\s+[-–—|]\s+", title, maxsplit=1)
        if len(parts) == 2 and not TRAILING_OWNER.match(parts[1]) and not blurb(parts[1]):
            if parts[0] in headlines or not re.match(rf"(?:the )?{OWNER_FIELD}\b", parts[1], re.I):
                name = blurb(parts[0], 140)
    row = dict(cf=COUNTRIES[code], rg=parish[:40], a=parish[:40], tp=tp, t=tp, u=url,
               name=name or kind, desc=blurb(desc), lat=round(lat, 5), lon=round(lon, 5), loc_approx=True,
               r=50, rb=RB[code], source=SOURCES[code], source_id=ref, perks=[], **ask,
               imgs=[image] if public_image(image) else [],
               beds=int(beds) if tp != "land" and re.fullmatch(r"[1-9]\d?", beds) else None)
    if pin is None:
        row["loc_src"] = TOWN_PIN
    if lot and 1 <= lot < 1e8:
        row.update(plot_m2=lot, ac=round(lot / 4046.86, 3))
    if tp == "land":
        if not row.get("plot_m2"):
            return None
        row["m2"] = lot
    else:
        # Ranking falls back to m2 for homes. Neither a gross floor area
        # nor an unspecified property size establishes usable living space.
        for key, value in (("construction_m2", construction), ("floor_m2", floor),
                           ("property_m2", unqualified)):
            if value and 1 <= value < 100_000:
                row[key] = value
        # Screen out placeholders and unit mistakes while keeping the home.
        # Only a missing floor can waive the check. Allow for rounding across units.
        if (living and max(15, 8 * (row["beds"] or 0)) <= living <= 5_000
                and (floor is None or living <= row.get("floor_m2", 0) * 1.05)):
            row.update(living_m2=living, m2=living)
    return row


def bermuda(soup, url, card):
    if any(unavailable_badge(block) for block in soup.select(".block.detail")):
        return None
    attrs = {}
    measurements = defaultdict(list)
    for label in soup.select(".block.detail .attribute .data-label"):
        key = text(label).rstrip(":").strip()
        value = text(label.find_parent(class_="row").select_one(".data-data"))
        if key.lower().endswith(("status", "availability")) and value and not available_status(key, value):
            return None
        if key.lower().endswith((" area", " size")):
            measurements[key.lower()].append(value)
        attrs[key] = value
    kind = attrs.get("Type")
    parish, _, country = attrs.get("Location", "").rpartition(", ")
    ref = card.select_one('input[name="compare"][value]')
    ask = detail_price("bm", soup.select_one(".price"), "span")
    heading = text(soup.select_one(".title h2"))
    if (not ref or not ref["value"].isdigit() or not attrs.get("Property Reference", "").endswith("#" + ref["value"])
            or country != "Bermuda" or "For Sale in " not in heading or not sale_title(heading, ask)
            or not same_price(ask, price("bm", text(card.select_one(".price"))))):
        return None
    title = text(mark_contacts(soup.select_one(".title + .location")))
    desc = description(soup.select_one(".block.detail .description"))
    marker = soup.select_one("#map-display")
    pin = (marker.get("data-lat"), marker.get("data-lng")) if marker else None
    lot = measurement(measurements["lot size"] + measurements["land area"])
    if lot is None and kind in ("Land", "House", "Villa"):
        lot = described_lot(desc)
    image = soup.select_one('meta[property="og:image"]')
    return listing("bm", url, ref["value"], title, kind, parish, pin, ask, attrs.get("Bedrooms", ""),
                   image.get("content", "") if image else "", desc, headlines=(text(card.h4), heading), lot=lot,
                   living=measurement(measurements["living area"], indoor=True),
                   construction=measurement(measurements["construction area"]),
                   floor=measurement(measurements["floor area"], indoor=True),
                   unqualified=measurement(measurements["property size"]))


def barbados(soup, url, card):
    node = soup.select_one(".node-property-for-sale.view-mode-full.status_live")
    canonical = soup.select_one('link[rel="canonical"][href]')
    short = soup.select_one('link[rel="shortlink"][href]')
    ref = short and re.fullmatch(re.escape(BB) + r"/node/(\d+)", short["href"])
    if not node or not canonical or unquote(canonical["href"]) != unquote(url) or not ref or unavailable_badge(node):
        return None

    # Remove related listings before reading any field, including nested
    # markup inside the description or price itself.
    for related in node.select(".node-property-for-sale"):
        related.extract()

    def fields(name):
        return [text(item) for item in node.select(".field-name-field-" + name + " .field-item")]

    def field(name):
        values = set(fields(name))
        return values.pop() if len(values) == 1 else ""

    if (field("property-status") != "live" or text(node.select_one(".field-name-listing-type-ds-")) != "sale"
            or node.select_one(".field-name-old-listing-ds-")):
        return None
    ask = detail_price("bb", node.select_one(".field-name-sale-price"), ".field-item")
    parish, _, country = text(node.select_one(".field-name-location-ds-")).rpartition(", ")
    geo = soup.select_one('meta[name="geo.position"][content]')
    if (country != "Barbados" or not geo
            or not same_price(ask, price("bb", text(card.select_one(".field-name-sale-price"))))):
        return None
    image = soup.select_one('meta[property="og:image"]')
    title = text(mark_contacts(node.select_one(".field-name-title")))
    return listing("bb", url, ref[1], title, field("property-type"),
                   parish, geo["content"].split(","), ask, field("bedrooms"),
                   image.get("content", "") if image else "", description(node.select_one(".field-name-body")),
                   headlines=(text(card.h5),), lot=measurement(fields("land-area")),
                   living=measurement(fields("living-area"), indoor=True),
                   construction=measurement(fields("construction-area")),
                   floor=measurement(fields("floor-area"), indoor=True),
                   unqualified=measurement(fields("property-size")))


def page_url(feed, page):
    suffix = f"?page={page}" if feed == "bb" else f"/rec/{10 * page}"
    return INDEX[feed] + (suffix if page else "")


def cards(code, feed, fetch):
    """Follow only advertised next pages, excluding promos, sidebars and related ads."""
    page, seen = 0, set()
    while True:
        soup = fetch.get(page_url(feed, page))
        if not soup or f"for sale in {COUNTRIES[code].lower()}" not in text(soup.h1).lower():
            raise ValueError("missing sale index")
        if code == "bm":
            items, link = soup.select(".search-list .item"), "a.p-detail[href]"
        else:
            items, link = soup.select("#content .view-properties .node-property-for-sale"), "h5 a[href]"
        before = len(seen)
        for card in items:
            anchor = card.select_one(link)
            url = urljoin(INDEX[feed], anchor["href"]) if anchor else ""
            if not LINK[code].fullmatch(url) or url in seen:
                continue
            seen.add(url)
            yield url, card
        if len(seen) == before:
            raise ValueError("empty or repeated results")
        page += 1
        if not any(urljoin(INDEX[feed], a["href"]) == page_url(feed, page) for a in soup.select("a[href]")):
            return


def detail(code, url, card, fetch):
    if code == "bb":
        if "status_live" not in card.get("class", []) or card.select_one(".field-name-old-listing-ds-"):
            return None
        title, amount = text(card.h5), text(card.select_one(".field-name-sale-price"))
    else:
        title, amount = text(card.h4), text(card.select_one(".price"))
    ask = price(code, amount)
    if not ask or not sale_title(title, ask) or contact_path(urlsplit(url).path) or unavailable_badge(card):
        return None
    soup = fetch.get(url)
    if soup:
        return barbados(soup, url, card) if code == "bb" else bermuda(soup, url, card)


def request_error(url, exc):
    # Exceptions can include the entire redirect chain or private page text.
    category = type(exc).__name__
    if isinstance(exc, Blocked) and exc.target:
        return f"{category} HTTP {exc.status} on {exc.target}"
    if isinstance(exc, requests.RequestException) and exc.response is not None:
        category += f" HTTP {exc.response.status_code}"
    return f"{category} on {request_target(url)}"


def crawl(codes, limit, fetch):
    feeds = {(code, feed): cards(code, feed, fetch) for code in codes for feed in FEEDS[code]}
    seen = {code: set() for code in codes}
    found, errors = {}, Counter()
    while feeds:
        for code, feed in list(feeds):
            if (code, feed) not in feeds:
                continue
            if len(seen[code]) == limit:
                del feeds[code, feed]
                continue
            try:
                url, card = next(feeds[code, feed])
                if url in seen[code]:
                    continue
                seen[code].add(url)
                try:
                    row = detail(code, url, card, fetch)
                except (requests.RequestException, ValueError, AttributeError, OverflowError) as exc:
                    errors[code] += 1
                    print(request_error(url, exc), flush=True)
                    continue
                if row:
                    found.setdefault((code, row["source_id"]), row)
            except StopIteration:
                del feeds[code, feed]
            except (Blocked, requests.RequestException, ValueError) as exc:
                if isinstance(exc, Blocked) and str(exc) == "crawl budget exhausted":
                    print("Crawl deadline reached")
                    return list(found.values()), errors
                print(feed, "stopped:", request_error(INDEX[feed], exc), flush=True)
                errors[code] += 1
                del feeds[code, feed]
                if isinstance(exc, Blocked):
                    for sibling in FEEDS[code]:
                        feeds.pop((code, sibling), None)
    for code in codes:
        print(COUNTRIES[code], len(seen[code]), "examined")
    return list(found.values()), errors


def merge(rows, fresh, today=None):
    """Keep other sources, absent ads, first-seen dates and compatible enrichment."""
    today = today or datetime.date.today().isoformat()
    held = {(r.get("cf"), r["source_id"]): r for r in rows
            if r.get("source_id") and (r.get("rb") or "").split("+")[0] in RB.values()}
    urls = {r.get("u"): r for r in rows}
    added = updated = 0
    for row in fresh:
        code = next((c for c in COUNTRIES if COUNTRIES[c] == row.get("cf")), None)
        if (not code or row.get("rb") != RB[code] or not public_listing(code, row.get("u") or "")
                or not row.get("source_id")):
            continue
        key = row["cf"], row["source_id"]
        old = held.get(key)
        if row["u"] in urls and urls[row["u"]] is not old:
            continue
        item = dict(row, last_seen=today)
        if old is None:
            item["first_seen"] = today
            rows.append(item)
            held[key] = urls[item["u"]] = item
            added += 1
            continue
        if (old.get("rb") or "").split("+")[0] != row["rb"]:
            continue
        item["first_seen"] = old.get("first_seen") or today
        skip = {"loc_src", "living_m2", "plot_m2", "construction_m2", "floor_m2", "property_m2",
                "m2", "ac", "area_est", "poa"}
        if not item.get("m2") or any(old.get(k) != item.get(k) for k in ("tp", "usd", "m2")):
            skip.add("upm")
        if old.get("u") != row["u"]:
            skip.add("code")
        if any(old.get(k) != item.get(k) for k in ("lat", "lon", "loc_src")):
            # Price history and the URL-based code survive a pin correction.
            # Start again from the source score until the new pin is enriched.
            skip.update(VIEW_CARRY)
            skip.update(("v", "coast_km", "ski_km", "ski_r", "ski_lifts",
                         "r", "rb", "rank_score", "rank_tier", "rank_reasons"))
        for k, v in old.items():
            if k not in skip and (k not in item or k in ("r", "rb", "perks") or
                                  (k in ("desc", "imgs") and not item[k])):
                if k == "desc":
                    v = blurb(v)
                    # Older blurbs lost paragraph breaks, so a once-standalone
                    # measurement may no longer be recognizable as a lot claim.
                    plot = item.get("plot_m2")
                    changed_plot = old.get("plot_m2") != plot
                    if (old.get("tp") != item.get("tp") or partial_ask(v, item) or FRACTIONAL_INTEREST.search(v)
                            or unavailable(v) or not lot_agrees(plot, v)
                            or (changed_plot and AREA_UNIT.search(normalize_square_units(v)))):
                        v = ""
                elif k == "img" and not public_image(v):
                    # The cleaner promotes a legacy thumbnail into an empty gallery.
                    continue
                elif k == "imgs":
                    v = [url for url in (v or []) if public_image(url)]
                item[k] = v
        if old != item:
            urls.pop(old.get("u"), None)
            old.clear()
            old.update(item)
            urls[item["u"]] = old
            updated += 1
    return added, updated


def upsert(path, fresh):
    countries = sorted({row["cf"] for row in fresh})
    with edit_listings(path, countries, create=True, publish=publication(shards.store_for(path))) as rows:
        return merge(rows, fresh)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--countries", default="bm,bb", help="comma-separated codes or names")
    ap.add_argument("--max-minutes", type=float, default=30)
    ap.add_argument("--limit", type=int, help="maximum unique ads examined per country")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", default=PATH, help="listings.json in a shard store or a plain JSON array")
    args = ap.parse_args(argv)
    aliases = {v.lower(): k for k, v in COUNTRIES.items()}
    codes = list(dict.fromkeys(aliases.get(k.strip(), k.strip()) for k in args.countries.lower().split(",")))
    if set(codes) - COUNTRIES.keys():
        ap.error("choose bm (Bermuda) and/or bb (Barbados)")
    if not 0 < args.max_minutes * 60 < math.inf or (args.limit is not None and args.limit < 1):
        ap.error("budgets must be positive and finite")
    with run_budget(args.max_minutes, reserve=2 if args.dry_run else 20) as (_, deadline):
        fetch = robots_fetcher(deadline)
        fresh, errors = crawl(codes, args.limit, fetch)
        print("HTTP statuses:", dict(fetch.stats), "errors:", dict(errors))
        for code in codes:
            group = [r for r in fresh if r["cf"] == COUNTRIES[code]]
            print(COUNTRIES[code], len(group), dict(Counter(r["tp"] for r in group)))
        if fresh and not args.dry_run:
            print("added, updated:", upsert(args.out, fresh))
        return int(bool(errors) or not fresh)


if __name__ == "__main__":
    raise SystemExit(main())
