"""Weekly public land check. Raw responses and address fragments stay in memory."""
from datetime import date, datetime, timezone, timedelta
from io import BytesIO
import json
from pathlib import Path
import re
import time
import unicodedata
from urllib.parse import urlencode, urljoin, urlsplit, parse_qs
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
from pypdf import PdfReader
import requests

MOF = "https://lfb.mof.go.jp"
INDEX = MOF + "/hokkaido/kokuyuu/pagehkhp017000068.html"
NTA = "https://www.koubai.nta.go.jp/auctionx/public/"
GSI = "https://msearch.gsi.go.jp/address-search/AddressSearch?"
UA = "SnowRecon/1.0 (public land availability research)"
OUT = Path("/tmp/hokkaido_landsale.json")
MIN_AREA = 30000
# Reviewed place names only. Stop for review on an unfamiliar qualifying row.
PLACES = frozenset("""
室蘭市 夕張市 岩見沢市 苫小牧市 深川市 北竜町 沼田町 白老町 日高町 浦河町
旭川市 留萌市 稚内市 士別市 富良野市 札幌市 小樽市 根室市 厚岸町 標茶町
弟子屈町 鶴居村 白糠町 北見市 網走市 遠軽町 釧路市 倶知安町 ニセコ町
京極町 喜茂別町 真狩村 留寿都村 蘭越町 共和町 赤井川村
""".split())
EXCLUDED = set("""
函館市 北斗市 松前町 福島町 知内町 木古内町 七飯町 鹿部町 森町 八雲町 長万部町
江差町 上ノ国町 厚沢部町 乙部町 奥尻町 今金町 せたな町 岩内町
""".split())
PDF = re.compile(re.escape(MOF) + r"/hokkaido/content/honkyoku/022/kongonyusatsu_"
                 r"(?:honkyoku_[23]tou|asahikawa|kushiro|kitami|otaru|obihiro)20\d{4}\.pdf")


class Fetch:
    def __init__(self):
        self.rules = {}
        self.last = 0

    def request(self, url, delay=2):
        time.sleep(max(0, self.last + delay - time.monotonic()))
        response = requests.get(url, timeout=40, headers={"User-Agent": UA}, allow_redirects=False)
        self.last = time.monotonic()
        return response

    def __call__(self, url):
        host = urlsplit(url).netloc
        if urlsplit(url).scheme != "https" or host not in {
                "lfb.mof.go.jp", "www.koubai.nta.go.jp", "msearch.gsi.go.jp"}:
            raise ValueError("unexpected source")
        if host not in self.rules:
            result = self.request("https://" + host + "/robots.txt")
            if result.status_code not in (200, 404):
                raise ValueError("robots unavailable")
            rules = RobotFileParser()
            rules.parse(result.text.splitlines() if result.ok else [])
            self.rules[host] = rules
        rules = self.rules[host]
        if not rules.can_fetch(UA, url):
            raise ValueError("robots exclusion")
        result = self.request(url, max(2, rules.crawl_delay(UA) or 0))
        if result.status_code != 200:
            raise ValueError("source unavailable")
        return result.content


def planned_rows(text):
    """Require sequential rows and exactly one two-decimal area per row, even across wraps."""
    if "面積（平方メートル）" not in text:
        raise ValueError("unknown table")
    parts = re.split(r"(?m)^(\d+)\s+(?=[一-龯ぁ-んァ-ン])", text)
    if len(parts) < 3 or text.count("面積（平方メートル）") > len(parts[1::2]):
        raise ValueError("empty table")
    for i, (number, body) in enumerate(zip(parts[1::2], parts[2::2]), 1):
        areas = re.findall(r"(?<![\d,.])(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}(?!\d)", body)
        if int(number) != i or len(areas) != 1:
            raise ValueError("ambiguous tender row")
        yield body.split(areas[0])[0].strip(), float(areas[0].replace(",", ""))


def municipality(address):
    address = address.removeprefix("北海道")
    for name in sorted(PLACES | EXCLUDED, key=len, reverse=True):
        if address.startswith(name) or re.match(r"^[一-龯ぁ-んァ-ン]{1,6}郡" + name, address):
            return name
    raise ValueError("review municipality against the allowlist")


def html(fetch, url):
    return BeautifulSoup(fetch(url), "html.parser", from_encoding="utf-8")


def link(page, label, base):
    links = [urljoin(base, a["href"]) for a in page.select("a[href]") if label == a.get_text(strip=True)]
    if len(set(links)) != 1:
        raise ValueError("source navigation changed")
    return links[0]


def tenders(fetch):
    index = html(fetch, INDEX)
    current = html(fetch, link(index, "現在公示中の一般競争入札物件", INDEX))
    lists = [a for a in current.select("a") if "入札物件一覧表" in a.text]
    if not lists or len(lists) != current.text.count("受付終了"):
        raise ValueError("review new active tender before refreshing planned supply")
    page = html(fetch, link(index, "一般競争入札予定物件", INDEX))
    regions = page.select("#section1 li")
    if len(regions) != 8 or "入札予定の物件はありません" not in page.select_one("#section2").text:
        raise ValueError("review planned sale sections")
    for li in regions:
        if "渡島・檜山" in li.text or "予定している物件はありません" in li.text:
            continue
        url = urljoin(INDEX, li.a["href"])
        if not PDF.fullmatch(url):
            raise ValueError("unknown tender format")
        pages = PdfReader(BytesIO(fetch(url))).pages
        yield url, list(planned_rows("\n".join(p.extract_text() for p in pages)))


AUCTION = re.compile(re.escape(NTA) + r"hp0201\.php\?kyoku_no=04001&koubai_nendo=20\d\d"
                     r"&koubai_no=\d{1,4}&koubai_kind=\d&baikyaku_no=\d{1,10}")


def auction_terms(page):
    fields = {th.get_text(strip=True): unicodedata.normalize("NFKC", th.find_next_sibling("td").get_text(strip=True))
              for th in page.select("th") if th.get_text(strip=True) in ("見積価額", "入札期間")}
    dates = re.findall(r"令和(\d+)年(\d+)月(\d+)日", fields["入札期間"])
    start, end = [date(2018 + int(y), int(m), int(d)) for y, m, d in dates]
    price = int(fields["見積価額"].removesuffix("円").replace(",", ""))
    return dict(opens=start.isoformat(), closes=end.isoformat(), estimate_yen=price)


def auction_rows(page, expected):
    boxes = page.select(".search_result_box")
    if len(boxes) != expected:
        raise ValueError("incomplete auction results")
    for box in boxes:
        href = box.select_one('a[href^="hp0201.php"]')["href"]
        if parse_qs(urlsplit(href).query).get("kyoku_no") != ["04001"]:
            continue
        kind = box.select_one(".result_type_body").get_text(strip=True)
        category = box.select_one(".real_estate_timoku dd").get_text(strip=True)
        if kind != "土地" and category != "山林":
            yield None
            continue
        address = box.select_one(".real_estate_title").get_text(strip=True)
        area = box.select_one(".real_estate_tomenseki dd").get_text(strip=True)
        if not address.startswith("北海道") or not re.fullmatch(r"[\d,]+(?:\.\d+)?平米", area):
            raise ValueError("review auction format")
        url = urljoin(NTA, href)
        if not AUCTION.fullmatch(url):
            raise ValueError("unknown detail link")
        yield address, float(area[:-2].replace(",", "")), url


def scrape(fetch):
    leads = []
    counts = dict(planned_pdfs=0, planned_rows=0, keyword_hits=0, sapporo=0, land_auctions=0)
    for url, rows in tenders(fetch):
        counts["planned_pdfs"] += 1
        for address, area in rows:
            counts["planned_rows"] += 1
            if area < MIN_AREA:
                continue
            town = municipality(address)
            if town in EXCLUDED:
                continue
            # Only send the district prefix. Never accept a fuzzy/longer place name.
            district = re.match(r"字?([一-龯ぁ-んァ-ン]+)", address.split(town, 1)[1].strip())
            reason = "district_unresolved"
            if district:
                query = "北海道" + town + district[1]
                hits = json.loads(fetch(GSI + urlencode({"q": query})))
                if any(h["properties"]["title"] == query for h in hits):
                    reason = "parcel_review"
            leads.append(dict(municipality=town, area_m2=area, notice=url, status="planned",
                              location_basis="municipality", blocker=reason))
    search = NTA + "hp001_01.php?" + urlencode(dict(doc=2, top_keyword="北海道", search="検索"))
    page = html(fetch, search)
    counts["keyword_hits"] = int(page.select_one(".keyword_num").text)
    if counts["keyword_hits"]:
        results = html(fetch, link(page, "検索結果を表示する", NTA))
        for row in auction_rows(results, counts["keyword_hits"]):
            counts["sapporo"] += 1
            if row:
                counts["land_auctions"] += 1
                if row[1] >= MIN_AREA and municipality(row[0]) not in EXCLUDED:
                    address, area, url = row
                    terms = auction_terms(html(fetch, url))
                    today = datetime.now(timezone(timedelta(hours=9))).date()
                    if terms["closes"] >= today.isoformat():
                        leads.append(dict(municipality=municipality(address), area_m2=area,
                                          notice=url, status="auction", location_basis="municipality",
                                          blocker="parcel_review", **terms))
    return dict(checked_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                counts=counts, leads=leads)


if __name__ == "__main__":
    result = scrape(Fetch())
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(result["counts"], len(result["leads"]), "municipality leads")
