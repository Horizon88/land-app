"""Offline checks for th_portals_scrape.py on small fixtures (no external network, no repo files written).

  .venv/bin/python scripts/check_th_portals.py

Covers: Livinginsider RSC initialData parsing, Thaihometown cp874 cards, Teedin108 list cards, offset
pagination and detail JSON-LD, per-rai price detection, rai/ngan/wah -> m2, THB -> USD at 36, province
mapping, URL dedupe, the >50 % drop guard, WAF/empty-body handling, rotating cursors, atomic writes, and an
end-to-end offline run of main() against a fixtures dir. Review fixes: a stale saved page count, error
pages, filtered pages and duplicate-page cut-offs never complete a sweep; cached Teedin108 unit prices; merge
re-done when another writer changes listings.json; time budget before a request; duplicate --portals; cross-
portal geo duplicates; zlib-wrapped and raw deflate. Round 3: pages that cannot be confirmed as read in full
(another page served, no cards inside the advertised range, linked listings that did not parse) keep a sweep
partial; the shared docs/ publication lock; verified unit prices across failed rechecks and changed prices;
trickling bodies and stuck workers cut off at the budget; geo check on refreshed prices; file mode kept.
"""
import argparse, gzip, io, json, os, subprocess, sys, tempfile, time, urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import th_portals_scrape as t

t.CACHE_DIR = tempfile.mkdtemp()                                         # merge locks: keep out of ~/.cache
FAILS = []


def check(name, cond, detail=""):
    print(f"{'ok  ' if cond else 'FAIL'} {name}" + (f"  ({detail})" if detail else ""))
    if not cond:
        FAILS.append(name)


TODAY = "2026-12-17"

# ---------------------------------------------------------------- fixtures


def li_item(pid, title, slug, price, rai=0, ngan=0, wah=0, zone="ภูเก็ต", post_type=1, useful=0, rent=None):
    return {"property": {
        "id": pid, "listing": {"post_type": post_type, "building_type": 3},
        "content": {"title": title, "slug": slug},
        "commerce": {"pricing": {"current": price, "rent": rent}},
        "specs": {"area_size": {"rai": rai, "ngan": ngan, "square_wa": wah}, "useful_space": useful},
        "zone": {"id": 1, "name": zone},
        "media": {"photos": {"base_path": "https://image.livinginsider.com/upload/topic1/", "files": ["a.jpeg", "b.jpeg"]}},
        "activity": {"timeline": {"created_date": "2026-11-01T03:14:26.000Z"}}}}


def li_page(items, sticky=(), page=1, total_page=316):
    data = {"items": items, "sticky": list(sticky),
            "meta": {"total": 15133, "totalPage": total_page, "hasNext": page < total_page, "page": page, "limit": 48}}
    payload = '0:["$","$L1",null,{}]\na6:["$","$La8",null,' + json.dumps({"lang": "th", "initialUrl": "/land-buysell",
                                                                         "initialData": data}, ensure_ascii=False) + "]\n"
    half = len(payload) // 2                                     # split across two push() chunks, like the real page
    chunks = [json.dumps(payload[:half], ensure_ascii=False), json.dumps(payload[half:], ensure_ascii=False)]
    return "<html><body>" + "".join(f"<script>self.__next_f.push([1,{c}])</script>" for c in chunks) + "</body></html>"


def tht_card(pid, title, zone_links, price, area, date_txt, promoted=False):
    zone = (f'<a href="x">{zone_links[0]}</a> ' + " ".join(f'<a href="y">{z}</a>' for z in zone_links[1:])
            if not promoted else f'<a href="z">{" ".join(zone_links)}</a>')
    price_html = f'<div class="priceSP">฿ {price} <span>บาท</span></div>' if price else ""
    return (f'<div class="showlisting" id="iDivThumb1" ><div class="thumbnail"><div class="SwiperS Sprem{pid}">'
            f'<a href="https://www.thaihometown.com/land/ขายที่ดิน-{pid}"><img src="https://www.thaihometown.com/photo/'
            f'image_file183/{pid}/{pid}-1.jpg" alt="ขายที่ดิน"></a><div class="dateSP"><span>{date_txt}</span></div>'
            f'</div></div><div class="infoSP"> <div class="title"><a href="https://www.thaihometown.com/ขายที่ดิน-land-{pid}"'
            f' target="_blank">{title}</a></div><div class="zoneSP">{zone}</div>{price_html}<div class="infomation">'
            f'<div class="area"><a href="land-{pid}" target="_blank">{area}</a></div></div></div>')


def tht_page(cards, total="87,281"):
    return ('<html><head><meta charset="windows-874"></head><body><h3 class="h3name">ขายที่ดิน มีทรัพย์  '
            f'{total} ประกาศ</h3>' + "".join(cards) + "</body></html>")


def td_card(pid, title, price_txt, prov_id, prov, cat="land", picture=True, when="วันนี้ 11:46 น."):
    if picture:
        return (f'<div class="col-12 col-sm-4 column adslist"><div class="row card margin-right-5"><div class="img-thumb">'
                f'<a target="_blank" href="https://www.teedin108.com/{cat}/view/{pid}/" title="{title}"><img class="img-fluid" '
                f'src="https://www.teedin108.com/photo/2026_{pid}-267x200.jpeg"></a></div><div class="sub"><a href="https://'
                f'www.teedin108.com/{cat}/view/{pid}/" title="{title}">{title}</a></div><div class="price padding-top-5">'
                f'<i class="icon"></i>{price_txt}</div><div class="col-12 category"><a href="https://www.teedin108.com/{cat}/'
                f'province/{prov_id}/" title="ขาย ที่ดิน {prov}">ขาย ที่ดิน {prov}</a></div></div></div>')
    return (f'<div class="col-12 postlist"><div class="row"><div class="col-12"><a target="_blank" href="https://www.'
            f'teedin108.com/{cat}/view/{pid}/" title="{title}">{title}</a></div><div class="col-12 priceinlist"><i></i>'
            f'{price_txt}</div><div class="col-12 category"><a href="https://www.teedin108.com/{cat}/province/{prov_id}/" '
            f'title="ขาย ที่ดิน {prov}">ขาย ที่ดิน {prov}</a></div><div class="col-12 postdate"><svg></svg>{when}</div></div></div>')


def td_page(cards, provinces=(("66", "ภูเก็ต"), ("11", "ชลบุรี"), ("1", "กรุงเทพมหานคร"))):
    links = "".join(f'<a href="https://www.teedin108.com/land/province/{i}/" title="ที่ดิน{n}">ที่ดิน{n}</a>' for i, n in provinces)
    return f"<html><body><nav>{links}</nav>" + "".join(cards) + "</body></html>"


def td_detail_page(pid, name, desc_full, price, lat=13.078944, lon=101.030823, region="ชลบุรี", locality="ศรีราชา"):
    ld = {"@context": "https://schema.org", "@type": "RealEstateListing", "url": f"https://www.teedin108.com/land/view/{pid}/",
          "name": name, "description": desc_full[:60] + "...",
          "mainEntity": {"@type": "Place", "name": name,
                         "address": {"@type": "PostalAddress", "addressLocality": locality, "addressRegion": region,
                                     "addressCountry": "TH"},
                         "geo": {"@type": "GeoCoordinates", "latitude": lat, "longitude": lon} if lat else {}},
          "datePublished": "2026-11-21T15:08:01+07:00", "offers": {"@type": "Offer", "priceCurrency": "THB", "price": price},
          "image": ["https://www.teedin108.com/photo/a.jpg", "https://www.teedin108.com/photo/a.jpg"]}
    return (f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head><body>'
            f'<div>ที่ดิน จังหวัด{region} อำเภอ{locality}</div><h1>{name}</h1><div>ราคา {price:,} บาท</div>'
            f'<div>{desc_full}</div><div>ดูตำแหน่งบนแผนที่</div><div>รายละเอียดผู้ประกาศ</div></body></html>')


class FakeResp:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.body = status, headers, body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeFetch:
    """Stands in for Fetcher in the scrape_* functions: pages from a dict, URLs recorded."""

    def __init__(self, pages):
        self.pages, self.urls, self.count = pages, [], 0

    def get(self, url, encoding="utf-8"):
        self.urls.append(url)
        self.count += 1
        v = self.pages.get(url)
        if v is None:
            raise t.PortalError(f"HTTP 404 for {url}")
        if isinstance(v, Exception):
            raise v
        return v


def ns(**kw):
    base = dict(categories=["land"], max_pages=5, head_pages=1, max_details=5)
    base.update(kw)
    return argparse.Namespace(**base)


FAR = time.monotonic() + 3600
quiet = lambda *a, **k: None

# ---------------------------------------------------------------- Livinginsider

page = li_page([li_item(2060612, "ขายที่ดิน แปลงใหญ่ 12 ไร่", "land-for-sale-min-buri", 279966000, rai=12, wah=27,
                        zone="มีนบุรี-ร่มเกล้า"),
                li_item(3001, "ขายที่ดินหัวหิน 1 งาน", "land-hua-hin", 2500000, ngan=1, zone="หัวหิน ประจวบคีรีขันธ์"),
                li_item(3002, "ให้เช่าที่ดิน", "land-rent", 0, rai=1, post_type=2, rent=20000)],
               sticky=[li_item(3003, "ขายที่ดิน พัทยา", "land-pattaya", 9000000, wah=100,
                               zone="พัทยา บางแสน ชลบุรี สัตหีบ", post_type=7, rent=50000)])
d = t.li_initial_data(page)
check("Livinginsider: initialData decoded across push() chunks, meta.totalPage", d["meta"]["totalPage"] == 316, d["meta"])
cards = {c["pid"]: c for c in t.li_cards(d, "land")}
c = cards.get("2060612", {})
check("Livinginsider: sale cards kept (items + sticky), rent-only post dropped", set(cards) == {"2060612", "3001", "3003"}, sorted(cards))
check("Livinginsider: price is pricing.current", c.get("thb") == 279966000)
check("Livinginsider: 12 rai 0 ngan 27 wah -> 19308 m2", c.get("m2") == 12 * 1600 + 27 * 4, c.get("m2"))
check("Livinginsider: detail URL from slug + id", c.get("u") == "https://www.livinginsider.com/detail/land-for-sale-min-buri-2060612", c.get("u"))
check("Livinginsider: photos = base_path + files", c.get("imgs") == ["https://image.livinginsider.com/upload/topic1/a.jpeg",
                                                                 "https://image.livinginsider.com/upload/topic1/b.jpeg"])
check("Livinginsider: Bangkok zone -> Bangkok, Hua Hin zone -> Prachuap, Pattaya zone -> Chonburi",
      (c.get("rg"), cards["3001"]["rg"], cards["3003"]["rg"]) == ("Bangkok", "Prachuap Khiri Khan", "Chonburi"))
check("Livinginsider: sale+rent post (7) uses the sale price", cards["3003"]["thb"] == 9000000)
try:
    t.li_initial_data("<html><body>nothing here</body></html>")
    check("Livinginsider: page without initialData is an error", False)
except t.PortalError:
    check("Livinginsider: page without initialData is an error", True)

base = "https://www.livinginsider.com/land-buysell"
ff = FakeFetch({base: li_page([li_item(1, "ขายที่ดิน 1 ไร่", "a", 3000000, rai=1)], total_page=3),
                base + "/2": li_page([li_item(2, "ขายที่ดิน 2 ไร่", "b", 4000000, rai=2)], page=2, total_page=3),
                base + "/3": li_page([li_item(3, "ขายที่ดิน 3 ไร่", "c", 5000000, rai=3)], page=3, total_page=3),
                "https://www.livinginsider.com/house-buysell": t.PortalError("WAF challenge (202)")})
state = {}
out, cats = t.scrape_livinginsider(ff, state, ns(categories=["land", "house"]), FAR, quiet)
check("Livinginsider: /land-buysell, /2, /3 walked to totalPage, complete sweep",
      ff.urls[:3] == [base, base + "/2", base + "/3"] and cats["land"]["complete"] and len(out) == 3, (ff.urls, cats))
check("Livinginsider: challenged house-buysell is skipped, not an error", "skipped" in cats.get("house", {}), cats.get("house"))

# ---------------------------------------------------------------- Thaihometown (cp874)

raw = tht_page([
    tht_card(5320848, "ที่ดินเปล่า เนื้อที่ 119 ตรว. เขตบางเขน", ["ขายที่ดิน", "บางเขน", "กรุงเทพ"], "10,500,000",
             "ที่ดินเนื้อที่ 119 ตร.ว.", "โพสต์ 16 ธ.ค. 2569"),
    tht_card(5300001, "ขายที่ดิน 9 ไร่ ไร่ละ 1,300,000 บาท", ["ขายที่ดิน", "บางละมุง", "ชลบุรี"], "1,300,000",
             "ขายที่ดิน เนื้อที่ 9 ไร่", "อัพเดท 7 ต.ค. 2569"),
    tht_card(4749697, "โรงงาน บางบัวทอง", ["ขายโรงงาน", "บางบัวทอง,", "นนทบุรี"], "2,900,000", "พื้นที่ 400 ตร.ว.",
             "อัพเดท 18 ก.ย. 2569", promoted=True),
    tht_card(5300002, "ขายที่ดิน 2 งาน", ["ขายที่ดิน", "เมือง,", "ภูเก็ต"], "", "เนื้อที่ 2 งาน", "โพสต์ 1 พ.ย. 2569",
             promoted=True),
]).encode("cp874")
check("Thaihometown: fixture really is cp874 (not UTF-8)", b"\xe0\xb8" not in raw)
tmp = tempfile.mkdtemp()
url1 = "https://www.thaihometown.com/land/th/%E0%B8%82%E0%B8%B2%E0%B8%A2%E0%B8%97%E0%B8%B5%E0%B9%88%E0%B8%94%E0%B8%B4%E0%B8%99"
open(os.path.join(tmp, t.Fetcher.fixture_name(url1)), "wb").write(raw)
f = t.Fetcher(fixtures_dir=tmp)
text = f.get(url1, encoding="cp874")
cards = {c["pid"]: c for c in t.tht_cards(text)}
c = cards.get("5320848", {})
check("Thaihometown: land cards parsed, factory card skipped", set(cards) == {"5320848", "5300001", "5300002"}, sorted(cards))
check("Thaihometown: price ฿ 10,500,000", c.get("thb") == 10500000)
check("Thaihometown: 119 ตร.ว. -> 476 m2", c.get("m2") == 476, c.get("m2"))
check("Thaihometown: district + province (กรุงเทพ -> Bangkok)", (c.get("a"), c.get("rg")) == ("บางเขน", "Bangkok"))
check("Thaihometown: canonical URL land-<id>", c.get("u") == "https://www.thaihometown.com/land-5320848", c.get("u"))
check("Thaihometown: Buddhist-era date 16 ธ.ค. 2569 -> 2026-12-16", c.get("posted") == "2026-12-16")
check("Thaihometown: comma zone form 'เมือง, ภูเก็ต' -> Phuket, no price -> None",
      cards["5300002"]["rg"] == "Phuket" and cards["5300002"]["thb"] is None and cards["5300002"]["m2"] == 800)
check("Thaihometown: listing total from header", t.tht_total(text) == 87281)
r = t.make_row("thaihometown_th", cards["5300001"], TODAY)
check("Thaihometown: 'ไร่ละ 1,300,000' equal to the shown price -> x 9 rai", r["baht"] == 11_700_000 and r["price_basis"] == "per_rai", r.get("baht"))

# gzip body over the (fake) network
gz = gzip.compress(raw)
f = t.Fetcher(opener=lambda req, timeout: FakeResp(200, {"Content-Encoding": "gzip"}, gz), sleep=quiet)
check("Fetcher: gzip body decompressed and cp874-decoded", "มีทรัพย์" in f.get(url1, encoding="cp874"))

# ---------------------------------------------------------------- WAF / empty body / throttling

f = t.Fetcher(opener=lambda req, timeout: FakeResp(202, {"x-amzn-waf-action": "challenge"}, b""), sleep=quiet)
try:
    f.get("https://www.livinginsider.com/house-buysell")
    check("Fetcher: 202 + x-amzn-waf-action challenge -> PortalError", False)
except t.PortalError as e:
    check("Fetcher: 202 + x-amzn-waf-action challenge -> PortalError", "WAF" in str(e), e)

calls, slept = [], []
f = t.Fetcher(opener=lambda req, timeout: calls.append(1) or FakeResp(200, {"Content-Length": "0"}, b""),
              retries=2, backoff=30, sleep=slept.append, log=quiet)
try:
    f.get(url1, encoding="cp874")
    check("Fetcher: empty 200 retried with backoff, then PortalError", False)
except t.PortalError as e:
    check("Fetcher: empty 200 retried with backoff, then PortalError",
          len(calls) == 3 and 30 in slept and 60 in slept and "empty" in str(e), (len(calls), slept))

f = t.Fetcher(opener=lambda req, timeout: FakeResp(200, {}, b"x"), sleep=quiet)
check("Fetcher: delay is never below 1.5 s", t.Fetcher(delay=0.2).delay == 1.5)

ff = FakeFetch({url1: t.PortalBlocked("empty body (throttled?) for " + url1)})
out, cats = t.scrape_thaihometown(ff, {}, ns(categories=[]), FAR, quiet)
check("Thaihometown: throttled -> error, no rows, the other categories not hammered",
      not out and "error" in cats["land"] and len(ff.urls) == 1, (cats, ff.urls))

wall = Path(HERE, "fixtures/thaihometown/challenge.html").read_bytes()
for reason, response in [
        ("JavaScript cookie/reload", FakeResp(200, {"Content-Encoding": "gzip"}, gzip.compress(wall))),
        ("CAPTCHA", FakeResp(200, {}, b"<title>CAPTCHA</title>")),
        ("Cloudflare", FakeResp(200, {}, b"<title>Just a moment...</title>")),
        ("WAF", FakeResp(200, {"cf-mitigated": "challenge"}, b"")),
        ("WAF", urllib.error.HTTPError(url1, 503, "Unavailable", {"Cf-Mitigated": "challenge"}, None)),
        ("HTTP 403", urllib.error.HTTPError(url1, 403, "Forbidden", {}, None)),
        ("HTTP 429", urllib.error.HTTPError(url1, 429, "Too Many Requests", {}, None))]:
    with tempfile.TemporaryDirectory() as saved:
        with patch("urllib.request.urlopen", side_effect=[response]) as opener:
            f = t.Fetcher(sleep=quiet, save_dir=saved)
            out, cats = t.scrape_thaihometown(f, {}, ns(categories=[]), FAR, quiet)
        check(f"Thaihometown: {reason} stops the portal immediately without saving the challenge",
              not out and reason in cats["land"]["error"] and opener.call_count == 1 and not os.listdir(saved), cats)

check("Thaihometown: CAPTCHA widget on a real results page is not a wall",
      not t.tht_wall(raw + b'<div class="g-recaptcha"></div>'))
with patch("urllib.request.urlopen", side_effect=[FakeResp(200, {}, raw), FakeResp(200, {}, wall)]) as opener:
    out, cats = t.scrape_thaihometown(t.Fetcher(sleep=quiet), {}, ns(categories=[]), FAR, quiet)
check("Thaihometown: page 2 challenge stops all categories and leaves page 1 partial",
      out and not cats["land"]["complete"] and "challenge" in cats["land"]["error"] and opener.call_count == 2, cats)

# ---------------------------------------------------------------- Teedin108

p1 = td_page([td_card(4151047, "ที่ดินสำหรับทำหมู่บ้าน ต.บึง ขนาด 29.5 ไร่", "ราคา 3,500,000 บาท", "11", "ชลบุรี"),
              td_card(4160001, "ขายที่ดิน 2 ไร่ ถลาง", "ไม่ระบุราคา", "66", "ภูเก็ต", picture=False),
              td_card(4160002, "ให้เช่าที่ดินเปล่า 46 ตร.วา", "ราคา 10,000 บาท", "1", "กรุงเทพมหานคร", picture=False,
                      when="เมื่อวาน 18:43 น.")])
lc = {c["pid"]: c for c in t.td_cards(p1, "land", today=TODAY)}
check("Teedin108: picture + text cards parsed, rent post skipped", set(lc) == {"4151047", "4160001"}, sorted(lc))
check("Teedin108: card price, area from title, province", (lc["4151047"]["thb"], lc["4151047"]["m2"], lc["4151047"]["rg"])
      == (3500000, 29.5 * 1600, "Chonburi"))
check("Teedin108: 'ไม่ระบุราคา' -> no price", lc["4160001"]["thb"] is None and lc["4160001"]["rg"] == "Phuket")
check("Teedin108: 'วันนี้' post date", lc["4160001"]["posted"] == TODAY)
check("Teedin108: own province ids from the page links", t.td_provinces(p1) == {"66": "Phuket", "11": "Chonburi", "1": "Bangkok"})

det = td_detail_page(4151047, "ที่ดินสำหรับทำหมู่บ้าน ต.บึง ขนาด 29.5 ไร่",
                     "ทำเลเหมาะสำหรับทำโครงการ ใกล้นิคม 10 ไร่ ก็แบ่งได้ ราคา 3.5 ล้าน / ไร่ สอบถามเพิ่มเติม", 3500000)
dd = t.td_detail(det)
check("Teedin108: detail JSON-LD coords", (dd.get("lat"), dd.get("lon")) == (13.078944, 101.030823))
check("Teedin108: detail address -> Chonburi / ศรีราชา", (dd.get("rg"), dd.get("a")) == ("Chonburi", "ศรีราชา"))
check("Teedin108: full description taken from the body, not the cut JSON-LD", "3.5 ล้าน / ไร่" in dd.get("desc", ""))
check("Teedin108: duplicate images collapsed", dd.get("imgs") == ["https://www.teedin108.com/photo/a.jpg"])
check("Teedin108: 0/0 coordinates rejected", "lat" not in t.td_detail(td_detail_page(1, "x", "y", 1, lat=0.0, lon=0.0)))

check("Teedin108: cleaner bounds include the edges",
      "lat" in t.td_detail(td_detail_page(1, "x", "y", 1, lat=5.5, lon=105.7)))
check("Teedin108: coordinates outside the cleaner bounds are rejected",
      all("lat" not in t.td_detail(td_detail_page(1, "x", "y", 1, lat=lat, lon=lon))
          for lat, lon in [(5.4, 100), (20.7, 100), (10, 97.2), (10, 105.8)]))

L = "https://www.teedin108.com/land/"
p2 = td_page([td_card(4100000 + i, f"ขายที่ดิน {i} ไร่", "ราคา 1,000,000 บาท", "66", "ภูเก็ต") for i in range(1, 4)])
p3 = td_page([td_card(4000000 + i, f"ขายที่ดิน {i} ไร่", "ราคา 2,000,000 บาท", "66", "ภูเก็ต") for i in range(1, 4)])
ff = FakeFetch({L: p1, L + "page/50/": p2, L + "page/100/": p3, L + "page/150/": td_page([]),
                "https://www.teedin108.com/land/view/4151047/": det})
state = {}
out, cats = t.scrape_teedin108(ff, state, ns(max_details=1), FAR, quiet, known={})
check("Teedin108: offset pagination /land/, /page/50/, /page/100/, /page/150/",
      ff.urls[:4] == [L, L + "page/50/", L + "page/100/", L + "page/150/"], ff.urls)
check("Teedin108: empty offset page ends the sweep (complete, cursor wraps)",
      cats["land"]["complete"] and state["teedin108_th"]["land"]["cursor"] == 1, (cats, state))
row = t.make_row("teedin108_th", next(c for c in out if c["pid"] == "4151047"), TODAY)
check("Teedin108: detail budget used once, coords on the row", cats["land"]["details"] == 1 and row["lat"] == 13.078944)
ff2 = FakeFetch({L: p1, L + "page/50/": td_page([])})
out2, cats2 = t.scrape_teedin108(ff2, {}, ns(max_details=5), FAR, quiet, known={
    "https://www.teedin108.com/land/view/4151047/": {"lat": 13.1, "lon": 101.0, "shown_thb": 3_500_000},
    "https://www.teedin108.com/land/view/4160001/": {"detail_checked": TODAY}})
check("Teedin108: held coords reused, a recently checked pin-less detail is not refetched",
      not any("/view/" in u for u in ff2.urls) and next(c for c in out2 if c["pid"] == "4151047")["lat"] == 13.1, ff2.urls)
ff2 = FakeFetch({L: p1, L + "page/50/": td_page([])})
out2, _ = t.scrape_teedin108(ff2, {}, ns(max_details=5), FAR, quiet, known={
    "https://www.teedin108.com/land/view/4151047/": {"lat": 13.1, "lon": 101.0}})
check("Teedin108: a held pin without a recorded shown price is rechecked, not published from the card",
      "https://www.teedin108.com/land/view/4151047/" in ff2.urls
      and next(c for c in out2 if c["pid"] == "4151047").get("price_pending"), ff2.urls)
check("Teedin108: detail_checked stays out of listings rows", "detail_checked" in row and
      "detail_checked" not in t.merge_listings([], [row], {}, TODAY)[0][0])
check("Teedin108: 3.5M shown + '3.5 ล้าน / ไร่' + 29.5 rai -> 103.25M THB total",
      row["baht"] == 103_250_000 and row["price_basis"] == "per_rai", row["baht"])
check("THB -> USD at 36", row["usd"] == round(103_250_000 / 36), row["usd"])
check("Row schema: rb src tag, src, source_platform, cur, ac, rai, upm",
      row["rb"].startswith("src:teedin108_th+") and row["src"] == "teedin108_th" and row["source_platform"] == "teedin108.com"
      and row["cur"] == "THB" and row["ac"] == round(47200 / 4046.86, 3) and row["rai"] == 29.5 and row["upm"] > 0, row)

# ---------------------------------------------------------------- prices, areas, provinces

check("Area: 2-1-50 ไร่ -> 3800 m2", t.parse_area("ขาย 2-1-50 ไร่") == 3800)
check("Area: 12 ไร่ 2 งาน 50 ตร.ว. -> 20200 m2", t.parse_area("12 ไร่ 2 งาน 50 ตร.ว.") == 20200)
check("Area: bare 10-2-19 -> 16876 m2, a phone number is not an area",
      t.parse_area("แปลงใหญ่ 10-2-19") == 16876 and t.parse_area("โทร 000-000-0000") is None)
check("Area: 75.2 ตารางวา / 35 ตร.ม.", t.parse_area("เนื้อที่ 75.2 ตารางวา") == 300.8 and t.parse_area("ห้อง 35 ตร.ม.") == 35)
check("Area: rai/ngan/wah -> m2 (1600/400/4)", t.area_m2(1, 1, 1) == 2004)
check("Price: no unit phrase -> total", t.resolve_price(5_000_000, "ขายที่ดิน 5 ไร่", 8000) == (5_000_000, "total"))
check("Price: 'ตารางวาละ 25,000' equal to price -> x wah", t.resolve_price(25_000, "ที่ดิน 100 ตร.ว. ตารางวาละ 25,000 บาท", 400)
      == (2_500_000, "per_wah"))
check("Price: '15,000 บาท/ตร.ว.' equal to price, area unknown -> dropped", t.resolve_price(15_000, "ราคา 15,000 บาท/ตร.ว.", None)
      == (None, "unit_no_area"))
check("Price: derived 'ตกไร่ละ 1.2 ล้าน' next to a 6M total -> total kept",
      t.resolve_price(6_000_000, "ขาย 5 ไร่ 6 ล้าน ตกไร่ละ 1.2 ล้าน", 8000) == (6_000_000, "total"))
check("Price: unit marker without an amount -> dropped", t.resolve_price(2_900_000, "ราคาต่อไร่ สอบถาม", 1600) == (None, "unit_unclear"))
check("Price: English 'per rai'", t.resolve_price(800_000, "Land 3 rai, 800,000 baht per rai", 4800) == (2_400_000, "per_rai"))
for label, want in [("ภูเก็ต", "Phuket"), ("หัวหิน ประจวบคีรีขันธ์", "Prachuap Khiri Khan"),
                    ("พัทยา บางแสน ชลบุรี สัตหีบ", "Chonburi"), ("ปากช่อง เขาใหญ่ ", "Nakhon Ratchasima"),
                    ("เกาะสมุย", "Surat Thani"), ("Koh Samui", "Surat Thani"), ("พระราม 9 เพชรบุรีตัดใหม่ RCA", "Bangkok"),
                    ("ชะอำ เพชรบุรี", "Phetchaburi"), ("พระราม 5 ราชพฤกษ์ บางกรวย", "Nonthaburi"), ("กรุงเทพ", "Bangkok"),
                    ("อยุธยา", "Phra Nakhon Si Ayutthaya"), ("สุราษฎร์ธานี", "Surat Thani"), ("ที่ไหนก็ไม่รู้", None)]:
    check(f"Province: {label!r} -> {want}", t.province_en(label) == want, t.province_en(label))

# ---------------------------------------------------------------- dedupe, merge, guards


def mk(portal, pid, u, lat=8.0, lon=98.3, usd=100_000, m2=1600, tp="land"):
    return {"cf": "Thailand", "src": portal, "pid": str(pid), "u": u, "lat": lat, "lon": lon, "usd": usd, "m2": m2,
            "tp": tp, "rb": f"src:{portal}", "lp": str(usd * 36), "baht": usd * 36, "first_seen": TODAY, "last_seen": TODAY}


rows = t.dedupe([mk("teedin108_th", 1, "https://a/1"), mk("teedin108_th", 1, "https://a/1?dup"),
                 mk("teedin108_th", 2, "https://a/2"), mk("livinginsider_th", 9, "https://a/2")])
check("Dedupe: by (portal, id) and by canonical URL", sorted(r["u"] for r in rows) == ["https://a/1?dup", "https://a/2"], rows)

other = {"cf": "Thailand", "u": "https://www.teedin108.com/land/view/77/", "rb": "src:dotproperty+acc+16", "lat": 9.0,
         "lon": 99.0, "usd": 50_000}
near = {"cf": "Thailand", "u": "https://www.fazwaz.com/x", "rb": "src:fazwaz-southth", "lat": 7.50, "lon": 98.50, "usd": 200_000}
ours_old = dict(mk("teedin108_th", 5, "https://www.teedin108.com/land/view/5/"), first_seen="2026-01-01",
                price_basis="per_rai", price_drops=[{"d": "2026-06-01"}], r=99, rb="src:teedin108_th+acc+16+scored")
existing = [other, near, ours_old]
new_rows = [dict(mk("teedin108_th", 77, other["u"])),                                  # URL held by another source
            mk("teedin108_th", 78, "https://www.teedin108.com/land/view/78/", lat=7.5001, lon=98.5001, usd=205_000),  # geo dupe
            dict(mk("teedin108_th", 5, ours_old["u"]), usd=90_000, lp="3240000"),         # our row, price changed
            mk("teedin108_th", 79, "https://www.teedin108.com/land/view/79/"),            # new
            mk("teedin108_th", 80, "https://www.teedin108.com/land/view/80/", lat=None, lon=None),  # no coords
            mk("teedin108_th", 81, "https://www.teedin108.com/land/view/81/", m2=150),    # too small
            mk("teedin108_th", 82, "https://www.teedin108.com/land/view/82/", usd=3000)]  # too cheap
res = {"teedin108_th": {"error": False, "complete_tps": set(), "seen": {r["u"] for r in new_rows}}}
merged, st = t.merge_listings(existing, new_rows, res, TODAY)
mu = {e["u"]: e for e in merged}
check("Merge: URL already held by another source is skipped (that row untouched)",
      mu[other["u"]] == other and st["teedin108_th"]["skipped_other_src"] == 1)
check("Merge: geo+price duplicate of another source skipped", "https://www.teedin108.com/land/view/78/" not in mu)
check("Merge: own row refreshed (price), first_seen / price_drops / score / rb untouched",
      mu[ours_old["u"]]["usd"] == 90_000 and mu[ours_old["u"]]["first_seen"] == "2026-01-01"
      and mu[ours_old["u"]]["price_drops"] == [{"d": "2026-06-01"}] and mu[ours_old["u"]]["r"] == 99
      and mu[ours_old["u"]]["rb"] == "src:teedin108_th+acc+16+scored")
check("Merge: a plain total clears the old unit price basis", "price_basis" not in mu[ours_old["u"]])
check("Merge: cached coordinates outside Thailand are ineligible", not t.eligible(dict(ours_old, lon=97.2)))
check("Merge: new row with coords added", "https://www.teedin108.com/land/view/79/" in mu and st["teedin108_th"]["new"] == 1)
check("Merge: no coords / < 200 m2 land / < $5000 never reach listings",
      not any(u in mu for u in ("https://www.teedin108.com/land/view/80/", "https://www.teedin108.com/land/view/81/",
                                 "https://www.teedin108.com/land/view/82/")))
check("Merge: input list not mutated", existing[2]["usd"] == 100_000)

held = [mk("livinginsider_th", i, f"https://li/{i}") for i in range(10)]
few = {f"https://li/{i}" for i in range(3)}
for label, res, want_left, guard in [
        ("complete sweep that kept 3 of 10 -> guard, nothing removed", {"error": False, "complete_tps": {"land"}, "seen": few}, 10, True),
        ("partial run -> nothing removed", {"error": False, "complete_tps": set(), "seen": few}, 10, False),
        ("portal error -> nothing removed", {"error": True, "complete_tps": {"land"}, "seen": set()}, 10, False),
        ("complete sweep that kept 7 of 10 -> 3 delisted rows removed",
         {"error": False, "complete_tps": {"land"}, "seen": {f"https://li/{i}" for i in range(7)}}, 7, False),
        ("complete house sweep -> land rows untouched", {"error": False, "complete_tps": {"house"}, "seen": set()}, 10, False)]:
    merged, st = t.merge_listings(held + [other], [], {"livinginsider_th": res}, TODAY)
    left = sum(1 for e in merged if t.is_ours(e, "livinginsider_th"))
    check(f"Drop guard: {label}", left == want_left and bool(st["livinginsider_th"].get("guard")) == guard
          and other in merged, (left, st["livinginsider_th"]))

# ---------------------------------------------------------------- cursor rotation

state, got = {}, []


def fp(n):
    got.append(n)
    return [{"pid": f"{n}-a"}], 6


for run_no in range(3):
    got.clear()
    cards, s = t.walk("p", "land", fp, state, max_pages=3, head_pages=1, deadline=FAR, log=quiet)
    if run_no == 0:
        check("Cursor: run 1 fetches head page 1 then 2, 3; cursor saved at 4", got == [1, 2, 3]
              and state["p"]["land"]["cursor"] == 4 and not s["complete"], (got, state))
    elif run_no == 1:
        check("Cursor: run 2 refreshes page 1, resumes at 4, reaches the last page and wraps", got == [1, 4, 5]
              and state["p"]["land"]["cursor"] == 6, (got, state))
    else:
        check("Cursor: run 3 page 1 + page 6 (last) -> wraps to 1, partial (did not start at the top)",
              got == [1, 6] and state["p"]["land"]["cursor"] == 1 and not s["complete"], (got, state, s))
got.clear()
cards, s = t.walk("p", "land", fp, state, max_pages=10, head_pages=1, deadline=FAR, log=quiet)
check("Cursor: a run from the top to the last page is a complete sweep", got == [1, 2, 3, 4, 5, 6] and s["complete"], (got, s))
got.clear()
cards, s = t.walk("p", "land", fp, {}, max_pages=10, head_pages=1, deadline=time.monotonic() - 1, log=quiet)
check("Cursor: past the deadline nothing is fetched", got == [])


def boom(n):
    if n == 1:
        raise t.PortalError("HTTP 500")
    return [], None


try:
    t.walk("p", "land", boom, {}, 3, 1, FAR, quiet)
    check("Cursor: page 1 failure raises (portal error, not zero listings)", False)
except t.PortalError:
    check("Cursor: page 1 failure raises (portal error, not zero listings)", True)
try:
    t.walk("p", "land", lambda n: ([], 5), {}, 3, 1, FAR, quiet)
    check("Cursor: page 1 with 0 cards raises", False)
except t.PortalError:
    check("Cursor: page 1 with 0 cards raises", True)

# ---------------------------------------------------------------- atomic write

d = tempfile.mkdtemp()
p = os.path.join(d, "listings.json")
t.write_json_atomic(p, [{"u": "a"}])
check("Atomic write: file written", json.load(open(p)) == [{"u": "a"}])
try:
    t.write_json_atomic(p, [{"u": "b"}, {"bad": object()}])
except TypeError:
    pass
check("Atomic write: a failed dump leaves the old file and no temp file",
      json.load(open(p)) == [{"u": "a"}] and os.listdir(d) == ["listings.json"], os.listdir(d))

# ---------------------------------------------------------------- end-to-end offline main()

fx, work = tempfile.mkdtemp(), tempfile.mkdtemp()
idx = {}
for url, body in [(L, p1), (L + "page/50/", td_page([])), ("https://www.teedin108.com/land/view/4151047/", det)]:
    name = t.Fetcher.fixture_name(url)
    open(os.path.join(fx, name), "w", encoding="utf-8").write(body)
    idx[url] = name
json.dump(idx, open(os.path.join(fx, "index.json"), "w"))
lpath = os.path.join(work, "listings.json")
li_rows = [mk("livinginsider_th", i, f"https://www.livinginsider.com/detail/x-{i}") for i in range(4)]
json.dump([other] + li_rows, open(lpath, "w", encoding="utf-8"))
argv = ["--fixtures-dir", fx, "--listings", lpath, "--out", lpath, "--state", os.path.join(work, "state.json"),
        "--store", os.path.join(work, "store.json"), "--categories", "land", "--max-pages", "4", "--head-pages", "1",
        "--max-minutes", "1"]
with redirect_stdout(io.StringIO()):
    summary = t.main(argv)
after = json.load(open(lpath, encoding="utf-8"))
au = {e["u"] for e in after}
store = json.load(open(os.path.join(work, "store.json"), encoding="utf-8"))
check("main(): Livinginsider fixture missing -> portal error, its 4 rows kept",
      summary["livinginsider_th"]["errors"] and all(r["u"] in au for r in li_rows))
check("main(): Teedin108 row with real coords merged into listings",
      "https://www.teedin108.com/land/view/4151047/" in au, summary["teedin108_th"])
check("main(): ungeocoded Teedin108 row kept in the store only",
      "https://www.teedin108.com/land/view/4160001/" in store and "https://www.teedin108.com/land/view/4160001/" not in au)
check("main(): a full land sweep still counts with a category filter", summary["teedin108_th"]["complete_tps"] == ["land"])
check("main(): state cursor written", json.load(open(os.path.join(work, "state.json")))["teedin108_th"]["land"]["cursor"] == 1)
mtime = os.path.getmtime(lpath)
with redirect_stdout(io.StringIO()):
    t.main(argv + ["--dry-run"])
check("main(): --dry-run writes nothing", os.path.getmtime(lpath) == mtime)


def check_abort(label, args, expected):
    stderr = io.StringIO()
    with patch.object(t, "write_json_atomic") as write, redirect_stdout(io.StringIO()), redirect_stderr(stderr):
        try:
            t.main(args)
        except SystemExit as exc:
            aborted = bool(exc.code) and expected in str(exc) + stderr.getvalue()
        else:
            aborted = False
    check(label, aborted and not write.called)


single = argv + ["--portals", "teedin108_th"]
check_abort("main(): reject empty portals", argv + ["--portals", " , "], "--portals")
check_abort("main(): unreadable listings abort before any write", single + ["--listings", work], work)
broken = Path(work, "broken.json")
broken.symlink_to("missing.json")
check_abort("main(): a dangling output link is not a fresh start", single + ["--out", str(broken)], str(broken))
for option, content in [("--listings", b'[{"u":'), ("--listings", b"{}"), ("--out", b"null"),
                        ("--out", b"["), ("--store", b"{"), ("--store", b"[]"), ("--state", b"[]")]:
    bad = Path(work, "bad.json")
    bad.write_bytes(content)
    check_abort(f"main(): invalid {option} {content!r} aborts before any write", single + [option, str(bad)], str(bad))

# Simulate another writer truncating a file between startup and the final reads.
scrape = t.scrape_teedin108
for target in (Path(lpath), Path(work, "store.json")):
    original = target.read_bytes()

    def truncate_during_scrape(*args):
        target.write_bytes(original[:len(original) // 2])
        return scrape(*args)

    with patch.object(t, "scrape_teedin108", truncate_during_scrape):
        check_abort(f"main(): truncated {target.name} at merge time stops all writes", single, str(target))
    target.write_bytes(original)

with tempfile.TemporaryDirectory() as fresh, redirect_stdout(io.StringIO()):
    dest = Path(fresh, "listings.json")
    new_args = single + ["--out", str(dest), "--store", str(Path(fresh, "store.json")),
                         "--state", str(Path(fresh, "state.json"))]
    t.main(new_args + ["--listings", str(dest)])
    created = json.loads(dest.read_text())
    dest.unlink()
    t.main(new_args)
    seeded = json.loads(dest.read_text())
    dest.write_text("[]")
    t.main(new_args)
    empty_base = json.loads(dest.read_text())
check("main(): absent files allow a fresh start", len(created) == 1 and created[0]["src"] == "teedin108_th")
check("main(): absent separate output uses existing listings", other in seeded)
check("main(): an existing empty output takes precedence over listings", other not in empty_base and len(empty_base) == 1)

villa = li_page([li_item(1, "villa", "villa", 3000000)], total_page=1)
Path(fx, t.Fetcher.fixture_name(base.replace("land-buysell", "pool-villa-buysell"))).write_text(villa)
with redirect_stdout(io.StringIO()):
    filtered = t.main(argv + ["--portals", "livinginsider_th", "--categories", "pool_villa", "--dry-run"])
check("main(): pool villas alone cannot complete a house sweep",
      filtered["livinginsider_th"]["rows"] == 1 and "house" not in filtered["livinginsider_th"]["complete_tps"])

# ---------------------------------------------------------------- review fixes

# 1. A saved page count from an earlier run is not trusted: the set grew, held row B moved to page 2.
A = td_card(4200001, "ขายที่ดิน 1 ไร่", "ราคา 1,000,000 บาท", "66", "ภูเก็ต")
B = td_card(4200002, "ขายที่ดิน 2 ไร่", "ราคา 2,000,000 บาท", "66", "ภูเก็ต")
N = td_card(4200003, "ขายที่ดิน 3 ไร่", "ราคา 3,000,000 บาท", "66", "ภูเก็ต")
state = {}
t.scrape_teedin108(FakeFetch({L: td_page([A, B]), L + "page/50/": td_page([])}), state, ns(max_details=0), FAR, quiet, {})
ff = FakeFetch({L: td_page([N, A]), L + "page/50/": td_page([B]), L + "page/100/": td_page([])})
out, cats = t.scrape_teedin108(ff, state, ns(max_details=0), FAR, quiet, {})
check("Sweep: a page count saved by an earlier run is not an end, the walk probes on",
      L + "page/100/" in ff.urls and "4200002" in {c["pid"] for c in out} and cats["land"]["complete"], (ff.urls, cats))
state = {"p": {"land": {"cursor": 1, "last_page": 1}}}
got = []
t.walk("p", "land", lambda n: (got.append(n) or ([{"pid": str(n)}] if n < 3 else []), None, n >= 3), state, 10, 1, FAR, quiet)
check("Sweep: walk ignores the stored last_page and stops at the verified end", got == [1, 2, 3], got)

# 2. Error pages, filtered pages and duplicate cut-offs never complete a sweep.
ff = FakeFetch({L: td_page([A]), L + "page/50/": "<html><body>Service temporarily unavailable</body></html>"})
out, cats = t.scrape_teedin108(ff, {}, ns(max_details=0), FAR, quiet, {})
check("Sweep: an unrecognised Teedin108 page is an error, not an end", not cats["land"]["complete"]
      and cats["land"].get("error"), cats)
rent = td_card(4200009, "ให้เช่าที่ดิน 1 ไร่", "ราคา 9,000 บาท", "66", "ภูเก็ต")
ff = FakeFetch({L: td_page([A]), L + "page/50/": td_page([rent]), L + "page/100/": td_page([B]),
                L + "page/150/": td_page([])})
out, cats = t.scrape_teedin108(ff, {}, ns(max_details=0), FAR, quiet, {})
check("Sweep: a page of filtered (rent) cards is not an end", L + "page/150/" in ff.urls
      and "4200002" in {c["pid"] for c in out} and cats["land"]["complete"], (ff.urls, cats))
q = "%E0%B8%82%E0%B8%B2%E0%B8%A2%E0%B8%97%E0%B8%B5%E0%B9%88%E0%B8%94%E0%B8%B4%E0%B8%99"
promo = tht_page([tht_card(5400001, "ขายที่ดิน 1 ไร่", ["ขายที่ดิน", "เมือง", "ภูเก็ต"], "1,000,000", "1 ไร่", "โพสต์ 1 พ.ย. 2569")],
                 total="200")
pages = {url1: promo}
pages.update({f"https://www.thaihometown.com/land/{n}/tag/{q}": promo for n in range(2, 11)})
state = {}
out, cats = t.scrape_thaihometown(FakeFetch(pages), state, ns(max_pages=10), FAR, quiet)
check("Sweep: Thaihometown duplicate-page cut-off (page 4 of 10) is not complete, cursor restarts",
      not cats["land"]["complete"] and cats["land"].get("cutoff") and state["thaihometown_th"]["land"]["cursor"] == 1, cats)
heldA = mk("teedin108_th", 1, "https://www.teedin108.com/land/view/1/")
res = {"teedin108_th": {"error": False, "complete_tps": set(), "seen": set()}}
check("Sweep: a partial sweep removes nothing", heldA in t.merge_listings([heldA], [], res, TODAY)[0])

# 3. An unchanged Teedin108 listing keeps its verified per-rai price when the detail page is skipped.
fx3, work3 = tempfile.mkdtemp(), tempfile.mkdtemp()


def fixtures(d, pages, encoding="utf-8"):
    idx = {}
    for url, body in pages:
        name = t.Fetcher.fixture_name(url)
        open(os.path.join(d, name), "w", encoding=encoding).write(body)
        idx[url] = name
    json.dump(idx, open(os.path.join(d, "index.json"), "w"))


U4 = "https://www.teedin108.com/land/view/4151047/"
argv3 = ["--fixtures-dir", fx3, "--listings", os.path.join(work3, "listings.json"), "--out", os.path.join(work3, "listings.json"),
         "--state", os.path.join(work3, "state.json"), "--store", os.path.join(work3, "store.json"), "--categories", "land",
         "--portals", "teedin108_th", "--max-pages", "4", "--head-pages", "1", "--max-minutes", "1"]


def run3():
    with redirect_stdout(io.StringIO()):
        t.main(argv3)
    lst = {e["u"]: e for e in json.load(open(os.path.join(work3, "listings.json"), encoding="utf-8"))}
    return lst.get(U4, {}), json.load(open(os.path.join(work3, "store.json"), encoding="utf-8")).get(U4, {})


fixtures(fx3, [(L, p1), (L + "page/50/", td_page([])), (U4, det)])
r1, s1 = run3()
fixtures(fx3, [(L, p1), (L + "page/50/", td_page([]))])                 # detail no longer fetchable
r2, s2 = run3()
check("Cache: unchanged per-rai listing keeps 103.25M THB and its basis without the detail page",
      r1.get("baht") == r2.get("baht") == 103_250_000 and r2.get("price_basis") == "per_rai"
      and s2.get("shown_thb") == 3_500_000, (r1.get("baht"), r2.get("baht"), r2.get("price_basis")))
check("Cache: store-only price fields stay out of listings", not any(k in r2 for k in t.STORE_ONLY), sorted(r2))
p1b = p1.replace("ราคา 3,500,000 บาท", "ราคา 3,600,000 บาท")
fixtures(fx3, [(L, p1b), (L + "page/50/", td_page([]))])
r3, s3 = run3()
check("Cache: a changed shown price without a detail recheck never replaces the verified total",
      r3.get("baht") == 103_250_000 and s3.get("price_basis") == "per_rai" and s3.get("shown_thb") == 3_500_000
      and "price_pending" not in s3, (r3.get("baht"), s3.get("price_basis"), s3.get("shown_thb")))
det36 = det.replace("3500000", "3600000").replace("3,500,000", "3,600,000").replace("3.5 ล้าน", "3.6 ล้าน")
fixtures(fx3, [(L, p1b), (L + "page/50/", td_page([])), (U4, det36)])
r4, s4 = run3()
check("Cache: a changed shown price is rechecked on the detail page", r4.get("baht") == round(3_600_000 * 29.5)
      and r4.get("price_basis") == "per_rai", (r4.get("baht"), r4.get("price_basis")))

# 4. Another writer's row added after the final read survives: the merge is redone.
merge = t.merge_listings
intruder = dict(other, u="https://example.invalid/other-writer")
calls = []


def merge_then_write(existing, *a):
    out = merge(existing, *a)
    if not calls:
        calls.append(1)
        data = json.load(open(os.path.join(work3, "listings.json"), encoding="utf-8"))
        json.dump(data + [intruder], open(os.path.join(work3, "listings.json"), "w", encoding="utf-8"))
    return out


with patch.object(t, "merge_listings", merge_then_write), redirect_stdout(io.StringIO()):
    t.main(argv3)
after3 = {e["u"] for e in json.load(open(os.path.join(work3, "listings.json"), encoding="utf-8"))}
check("Merge: a row written by another process mid-merge survives", intruder["u"] in after3 and U4 in after3)
check("Merge: the lock file stays out of the listings dir", sorted(os.listdir(work3)) ==
      ["listings.json", "state.json", "store.json"], os.listdir(work3))

# 5. The time budget is checked before the delay and caps the request timeout.
calls, slept = [], []
f = t.Fetcher(delay=180, deadline=time.monotonic() + 1, opener=lambda req, timeout: calls.append(timeout) or FakeResp(200, {}, b"x"),
              sleep=slept.append)
f.last["h.example"] = time.monotonic()
try:
    f.get("https://h.example/")
    check("Budget: a delay longer than the remaining budget skips the request", False)
except t.PortalError as e:
    check("Budget: a delay longer than the remaining budget skips the request", not calls and not slept, (calls, slept, e))
f = t.Fetcher(deadline=time.monotonic() + 10, opener=lambda req, timeout: calls.append(timeout) or FakeResp(200, {}, b"x"),
              sleep=quiet)
f.get("https://h.example/")
check("Budget: request timeout capped at the time left", calls and calls[-1] <= 10, calls)

# 6. A repeated portal gets one worker and one rate limiter.
runs = []
with patch.object(t, "scrape_teedin108", lambda *a: runs.append(1) or ([], {})), redirect_stdout(io.StringIO()):
    t.main(argv3 + ["--portals", "teedin108_th,teedin108_th", "--dry-run"])
check("Portals: duplicates in --portals are scheduled once", runs == [1], runs)

# 7. Cross-portal geographic duplicates, held or accepted in the same run.
li_held = mk("livinginsider_th", 1, "https://www.livinginsider.com/detail/a-1")
td_new = mk("teedin108_th", 2, "https://www.teedin108.com/land/view/2/")
tht_new = mk("thaihometown_th", 3, "https://www.thaihometown.com/land-3")
merged, st = t.merge_listings([li_held], [td_new], {}, TODAY)
check("Geo: a new row on another portal's held pin and price is a duplicate",
      td_new["u"] not in {e["u"] for e in merged} and st["teedin108_th"]["geo_dupes"] == 1)
merged, st = t.merge_listings([], [td_new, tht_new], {}, TODAY)
check("Geo: two portals with the same pin in one run -> one row", [e["u"] for e in merged] == [td_new["u"]], merged)
merged, st = t.merge_listings([], [td_new, mk("teedin108_th", 4, "https://www.teedin108.com/land/view/4/")], {}, TODAY)
check("Geo: two listings of the same portal on one pin both kept", len(merged) == 2)

# 8. Deflate: zlib-wrapped (RFC 9110) and raw streams.
import zlib
html_bytes = "มีทรัพย์ 1 ประกาศ".encode("cp874")
raw_deflate = zlib.compressobj(wbits=-zlib.MAX_WBITS)
raw_deflate = raw_deflate.compress(html_bytes) + raw_deflate.flush()
for label, body in [("zlib-wrapped", zlib.compress(html_bytes)), ("raw", raw_deflate)]:
    f = t.Fetcher(opener=lambda req, timeout, body=body: FakeResp(200, {"Content-Encoding": "deflate"}, body), sleep=quiet)
    check(f"Fetcher: {label} deflate body decoded", "มีทรัพย์" in f.get(url1, encoding="cp874"))

# ---------------------------------------------------------------- review fixes, round 3

import fcntl, http.server, socketserver, stat, threading, urllib.request


def e2e(portal, pages, held, extra=(), store=None):
    """main() on one portal's land category against fixture pages, with held listings rows; returns the
    listings rows by URL, the store and the summary."""
    fx, work = tempfile.mkdtemp(), tempfile.mkdtemp()
    fixtures(fx, pages, "cp874" if portal == "thaihometown_th" else "utf-8")
    lp = os.path.join(work, "listings.json")
    json.dump(held, open(lp, "w", encoding="utf-8"))
    if store is not None:
        json.dump(store, open(os.path.join(work, "store.json"), "w", encoding="utf-8"))
    argv = ["--fixtures-dir", fx, "--listings", lp, "--out", lp, "--state", os.path.join(work, "state.json"),
            "--store", os.path.join(work, "store.json"), "--categories", "land", "--portals", portal,
            "--max-pages", "6", "--head-pages", "1", "--max-minutes", "1"] + list(extra)
    with redirect_stdout(io.StringIO()):
        summary = t.main(argv)
    st = json.load(open(os.path.join(work, "store.json"), encoding="utf-8")) if os.path.exists(os.path.join(work, "store.json")) else {}
    return {e["u"]: e for e in json.load(open(lp, encoding="utf-8"))}, st, summary


# 1. Ambiguous pages never complete a sweep, so held rows not seen survive.
LB = "https://www.livinginsider.com/land-buysell"
li_a = li_item(6001, "ขายที่ดิน 1 ไร่", "a", 3000000, rai=1)
li_b = li_item(6002, "ขายที่ดิน 2 ไร่", "b", 4000000, rai=2)
li_ua, li_ub = "https://www.livinginsider.com/detail/a-6001", "https://www.livinginsider.com/detail/b-6002"
held_li = [mk("livinginsider_th", 6001, li_ua, usd=83_333), mk("livinginsider_th", 6002, li_ub, lat=8.5, usd=111_111)]
lst, _, sm = e2e("livinginsider_th", [(LB, li_page([li_a], total_page=2)), (LB + "/2", li_page([li_a], page=1, total_page=2))], held_li)
check("Partial: Livinginsider page 2 answered with page 1 is no complete sweep, the unseen row stays",
      li_ub in lst and not sm["livinginsider_th"]["complete"], sm["livinginsider_th"])
lst, _, sm = e2e("livinginsider_th", [(LB, li_page([li_a], total_page=2)), (LB + "/2", li_page([li_b], page=2, total_page=2))], held_li)
check("Partial: Livinginsider page 2 that really is page 2 completes the sweep", sm["livinginsider_th"]["complete"]
      and li_ua in lst and li_ub in lst, sm["livinginsider_th"])
lst, _, sm = e2e("livinginsider_th", [(LB, li_page([li_a, li_b], total_page=1))], held_li[:1] + [mk("livinginsider_th", 6003,
                 "https://www.livinginsider.com/detail/c-6003", lat=8.6)])
check("Partial: a verified Livinginsider sweep still removes a delisted row",
      "https://www.livinginsider.com/detail/c-6003" not in lst and sm["livinginsider_th"]["complete"], sm["livinginsider_th"])

THT1, THT2 = url1, f"https://www.thaihometown.com/land/2/tag/{q}"
tht_a = tht_card(5500001, "ขายที่ดิน 1 ไร่", ["ขายที่ดิน", "เมือง", "ภูเก็ต"], "1,000,000", "1 ไร่", "โพสต์ 1 พ.ย. 2569")
held_tht = [mk("thaihometown_th", 5500001, "https://www.thaihometown.com/land-5500001"),
            mk("thaihometown_th", 5500002, "https://www.thaihometown.com/land-5500002", lat=8.5)]
with tempfile.TemporaryDirectory() as work:
    lp, sidecar, cursor = [Path(work, name + ".json") for name in ("listings", "store", "state")]
    prior = {r["u"]: r for r in held_tht}
    lp.write_text(json.dumps(held_tht))
    sidecar.write_text(json.dumps(prior))
    cursor.write_text(json.dumps({"thaihometown_th": {"house": {"cursor": 7}}}))
    args = ["--fixtures-dir", work, "--listings", str(lp), "--out", str(lp), "--store", str(sidecar),
            "--state", str(cursor), "--categories", "land", "--portals", "thaihometown_th"]
    for body, reason in [(wall, "JavaScript cookie/reload"), (b"<html>layout changed</html>", "no cards")]:
        Path(work, t.Fetcher.fixture_name(THT1)).write_bytes(body)
        with patch.object(t, "write_json_atomic") as write, redirect_stdout(io.StringIO()):
            sm = t.main(args)["thaihometown_th"]
        check(f"Thaihometown: {reason} leaves listings, store and cursor untouched",
              not write.called and not sm["cards"] and not sm["complete"] and reason in sm["errors"][0], sm)

    Path(work, t.Fetcher.fixture_name(THT1)).write_bytes(wall)
    fixtures(work, [(LB, li_page([li_a], total_page=1))])
    with redirect_stdout(io.StringIO()):
        sm = t.main(args + ["--portals", "thaihometown_th,livinginsider_th"])
    saved = json.loads(sidecar.read_text())
    check("Thaihometown: a mixed run saves another portal and preserves blocked rows and cursor",
          sm["livinginsider_th"]["complete"] and li_ua in saved and json.loads(lp.read_text()) == held_tht
          and all(saved[u] == r for u, r in prior.items())
          and json.loads(cursor.read_text())["thaihometown_th"] == {"house": {"cursor": 7}})

lst, _, sm = e2e("thaihometown_th", [(THT1, tht_page([tht_a], total="21")), (THT2, tht_page([], total="21"))], held_tht)
check("Partial: Thaihometown page 2 of 21 listings with no cards is no complete sweep, the unseen row stays",
      "https://www.thaihometown.com/land-5500002" in lst and not sm["thaihometown_th"]["complete"], sm["thaihometown_th"])
tht_full = tht_page([tht_a] + [tht_a.replace("5500001", str(5510000 + i)) for i in range(19)], total="21")
for label, page in [("repeated first page", tht_full),
                    ("empty listing container", tht_page(['<div class="showlisting">Temporarily unavailable</div>'], total="21"))]:
    lst, _, sm = e2e("thaihometown_th", [(THT1, tht_full), (THT2, page)], held_tht)
    check(f"Partial: Thaihometown {label} on the advertised last page preserves the unseen row",
          held_tht[1]["u"] in lst and not sm["thaihometown_th"]["complete"], sm["thaihometown_th"])
lst, _, sm = e2e("thaihometown_th", [(THT1, tht_page([tht_a], total="21")),
                                     (THT2, tht_page([tht_a, tht_a.replace("5500001", "5500002")], total="21"))], held_tht)
check("Partial: Thaihometown repeated promotion alongside a new listing is complete", sm["thaihometown_th"]["complete"]
      and sm["thaihometown_th"]["rows"] == 2, sm["thaihometown_th"])

td_a = td_card(4400001, "ขายที่ดิน 1 ไร่", "ราคา 1,000,000 บาท", "66", "ภูเก็ต")
td_b = td_card(4400002, "ขายที่ดิน 2 ไร่", "ราคา 2,000,000 บาท", "66", "ภูเก็ต")
td_ub = "https://www.teedin108.com/land/view/4400002/"
held_td = [mk("teedin108_th", 4400001, "https://www.teedin108.com/land/view/4400001/"), mk("teedin108_th", 4400002, td_ub, lat=8.5)]
store_td = {e["u"]: {"lat": e["lat"], "lon": e["lon"], "shown_thb": e["baht"]} for e in held_td}
lst, _, sm = e2e("teedin108_th", [(L, td_page([td_a])), (L + "page/50/", td_page([td_a])), (L + "page/100/", td_page([]))],
                 held_td, ["--max-details", "0", "--head-pages", "2"], store=store_td)
check("Partial: Teedin108 repeated head page followed by an empty page preserves the unseen row",
      td_ub in lst and not sm["teedin108_th"]["complete"], sm["teedin108_th"])
# Count linked listings before filtering rentals. The 50th link makes the following empty page ambiguous.
td_short = [td_a] + [td_a.replace("4400001", str(4410000 + i)) for i in range(48)]
lst, _, sm = e2e("teedin108_th", [(L, td_page(td_short + [rent])), (L + "page/50/", td_page(["Temporarily unavailable"]))],
                 held_td, ["--max-details", "0"], store=store_td)
check("Partial: Teedin108 layout with no listings after 50 links preserves the unseen row",
      td_ub in lst and not sm["teedin108_th"]["complete"], sm["teedin108_th"])
lst, _, sm = e2e("teedin108_th", [(L, td_page(td_short)), (L + "page/50/", td_page([]))],
                 held_td, ["--max-details", "0"], store=store_td)
check("Partial: Teedin108 empty page after 49 links verifies the end and permits pruning",
      td_ub not in lst and sm["teedin108_th"]["complete"], sm["teedin108_th"])
reordered = td_b.replace('class="row card margin-right-5"', 'class="card row margin-right-5"')
check("Partial: Teedin108 card with its classes reordered still parses", [c["pid"] for c in t.td_cards(reordered, "land")]
      == ["4400002"])
lst, _, sm = e2e("teedin108_th", [(L, td_page([td_a])), (L + "page/50/", td_page([reordered])), (L + "page/100/", td_page([]))],
                 held_td, ["--max-details", "0"], store=store_td)
check("Partial: Teedin108 page 2 with reordered card classes is read, not taken as the end",
      td_ub in lst and sm["teedin108_th"]["complete"] and sm["teedin108_th"]["rows"] == 2, sm["teedin108_th"])
unparsed = td_b.replace('<div class="row card margin-right-5">', '<section class="tile">')
lst, _, sm = e2e("teedin108_th", [(L, td_page([td_a])), (L + "page/50/", td_page([unparsed])), (L + "page/100/", td_page([]))],
                 held_td, ["--max-details", "0"], store=store_td)
check("Partial: Teedin108 page linking a listing that did not parse as a card is no end and no complete sweep",
      td_ub in lst and not sm["teedin108_th"]["complete"], sm["teedin108_th"])

# 2. The publication lock high_signal_scrape.publish takes on the output directory is honoured.
work5 = tempfile.mkdtemp()
lp5 = os.path.join(work5, "listings.json")
argv5 = ["--fixtures-dir", fx3, "--listings", lp5, "--out", lp5, "--state", os.path.join(work5, "state.json"),
         "--store", os.path.join(work5, "store.json"), "--categories", "land", "--portals", "teedin108_th",
         "--max-pages", "4", "--head-pages", "1", "--max-minutes", "1"]
fixtures(fx3, [(L, p1), (L + "page/50/", td_page([])), (U4, det)])
json.dump([other], open(lp5, "w", encoding="utf-8"))
before5 = open(lp5, "rb").read()
dfd = os.open(work5, os.O_RDONLY)
fcntl.flock(dfd, fcntl.LOCK_EX)
try:
    with patch.object(t, "PUBLISH_LOCK_WAIT", 0.5), redirect_stdout(io.StringIO()):
        t.main(argv5)
    check("Lock: a held docs/ publication lock blocks the write", False)
except SystemExit as e:
    check("Lock: a held docs/ publication lock blocks the write", open(lp5, "rb").read() == before5
          and not os.path.exists(os.path.join(work5, "store.json")), e)
rival = dict(other, u="https://example.invalid/high-signal-row")
box = {}
th = threading.Thread(target=lambda: box.update(s=t.main(argv5)))
with redirect_stdout(io.StringIO()):
    th.start()
    time.sleep(1.0)
    check("Lock: the scraper waits while the lock is held", th.is_alive() and open(lp5, "rb").read() == before5)
    tmp5 = lp5 + ".rival"
    json.dump([other, rival], open(tmp5, "w", encoding="utf-8"))
    os.replace(tmp5, lp5)                                                # the rival publishes under its lock
    fcntl.flock(dfd, fcntl.LOCK_UN)
    th.join(30)
os.close(dfd)
after5 = {e["u"] for e in json.load(open(lp5, encoding="utf-8"))}
check("Lock: a rival's replacement made under the lock survives our publish", rival["u"] in after5 and U4 in after5, after5)
held_during = []


def merge_probe(*a):
    probe = os.open(work5, os.O_RDONLY)
    try:
        fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        held_during.append(False)
        fcntl.flock(probe, fcntl.LOCK_UN)
    except BlockingIOError:
        held_during.append(True)
    finally:
        os.close(probe)
    return merge(*a)


with patch.object(t, "merge_listings", merge_probe), redirect_stdout(io.StringIO()):
    t.main(argv5)
check("Lock: high_signal's non-blocking docs/ lock fails while we merge and replace", held_during == [True], held_during)

# A child with a hard deadline catches regressions to a blocking flock without
# hanging the suite. Probe the initial sharded read and publication separately.
with tempfile.TemporaryDirectory() as work:
    inventory = t.shards.Store(work)
    manifest = inventory.save([other])
    inventory.legacy.unlink()
    probe = """
import sys
import th_portals_scrape as t
t.CACHE_DIR, path, op = sys.argv[1:]
t.PUBLISH_LOCK_WAIT = 0
if op == 'read':
    t.load_json(path, list)
else:
    with t.merge_lock(path, wait=0):
        t.write_json_atomic(path, [])
"""
    with inventory.locked():
        for op in ("read", "publish"):
            result = subprocess.run([sys.executable, "-c", probe, t.CACHE_DIR, str(inventory.legacy), op],
                                    cwd=HERE, timeout=5, capture_output=True, text=True)
            check(f"Lock: sharded {op} respects zero wait", result.returncode != 0
                  and "stayed locked" in result.stderr and not inventory.legacy.exists()
                  and inventory.manifest() == manifest, result.stderr.strip())
    with t.merge_lock(inventory.legacy, wait=0):
        base = t.load_json(inventory.legacy, list)
        t.write_json_atomic(inventory.legacy, base + [rival], expect=t.file_sig(inventory.legacy))
    check("Lock: nested shard read and publish reuse the directory lock", inventory.load() == [other, rival])

# 3. Verified unit prices survive a failed recheck; a changed price is rechecked before it is published.
held_pr = dict(mk("teedin108_th", 4151047, U4, lat=13.078944, lon=101.030823, usd=round(103_250_000 / 36), m2=47200),
               baht=103_250_000, lp="103250000", price_basis="per_rai")
fx_pr = [(L, p1), (L + "page/50/", td_page([]))]                       # detail page fails
lst, st1, _ = e2e("teedin108_th", fx_pr, [held_pr])
check("Price: failed recheck with no sidecar keeps the held per-rai total", lst[U4]["baht"] == 103_250_000
      and st1[U4].get("price_basis") == "per_rai" and "held_basis" not in st1[U4], st1.get(U4))
lst2, st2, _ = e2e("teedin108_th", fx_pr, [held_pr], store=st1)
check("Price: a second failed recheck still never publishes 3.5M as the total", lst2[U4]["baht"] == 103_250_000
      and lst2[U4].get("price_basis") == "per_rai" and st2[U4].get("price_basis") == "per_rai", (lst2[U4].get("baht"), st2.get(U4)))
U10 = "https://www.teedin108.com/land/view/4300001/"
c10 = td_card(4300001, "ขายที่ดิน 10 ไร่", "ราคา 1,000,000 บาท", "11", "ชลบุรี")
d10 = td_detail_page(4300001, "ขายที่ดิน 10 ไร่", "ขายที่ดิน 10 ไร่ ราคา 1 ล้าน / ไร่ ติดถนน", 1000000)
held10 = dict(mk("teedin108_th", 4300001, U10, lat=13.07, lon=101.03, usd=round(10_000_000 / 36), m2=16000),
              baht=10_000_000, lp="10000000")
store10 = {U10: {"lat": 13.07, "lon": 101.03, "shown_thb": 10_000_000, "m2": 16000}}
lst, st, _ = e2e("teedin108_th", [(L, td_page([c10])), (L + "page/50/", td_page([])), (U10, d10)], [held10], store=store10)
check("Price: a total-priced listing now showing a per-rai price is rechecked -> 10M, not 1M",
      lst[U10]["baht"] == 10_000_000 and lst[U10].get("price_basis") == "per_rai" and st[U10]["shown_thb"] == 1_000_000,
      (lst[U10].get("baht"), lst[U10].get("price_basis")))
lst, st, _ = e2e("teedin108_th", [(L, td_page([c10])), (L + "page/50/", td_page([]))], [held10], store=store10)
check("Price: without the detail page the changed price is not published", lst[U10]["baht"] == 10_000_000
      and st[U10]["shown_thb"] == 10_000_000, (lst[U10].get("baht"), st.get(U10)))

# 4. A trickling body cannot outlive the time budget; neither can a stuck worker.


class Trickle(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "40")
        self.end_headers()
        try:
            for _ in range(40):
                self.wfile.write(b"x")
                self.wfile.flush()
                time.sleep(0.4)
        except OSError:
            pass

    def log_message(self, *a):
        pass


srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Trickle)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
direct = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
f = t.Fetcher(deadline=time.monotonic() + 2.2, opener=direct, sleep=quiet)
t0 = time.monotonic()
try:
    f.get(f"http://127.0.0.1:{srv.server_address[1]}/")
    check("Budget: a body trickling in past the deadline is cut off", False, time.monotonic() - t0)
except t.PortalError as e:
    check("Budget: a body trickling in past the deadline is cut off", time.monotonic() - t0 < 3.0 and "budget" in str(e),
          (round(time.monotonic() - t0, 2), e))
srv.shutdown()
srv.server_close()


def stuck(f, state, *a):
    state["teedin108_th"]["land"] = {"cursor": 99}
    time.sleep(4)
    return [], {}


work6 = tempfile.mkdtemp()
t0 = time.monotonic()
with patch.object(t, "scrape_teedin108", stuck), patch.object(t, "WORKER_GRACE", 0), redirect_stdout(io.StringIO()):
    sm = t.main(["--portals", "teedin108_th", "--max-minutes", "0.01", "--dry-run", "--listings", lp5,
                 "--state", os.path.join(work6, "state.json"), "--store", os.path.join(work6, "store.json")])
check("Budget: a worker stuck past the deadline is abandoned as an error", time.monotonic() - t0 < 3
      and any("past the time budget" in e for e in sm["teedin108_th"]["errors"]), sm["teedin108_th"])

# 5. The geo check sees a held row's refreshed price, whatever the row order.
li_h = mk("livinginsider_th", 1, "https://www.livinginsider.com/detail/h-1", usd=200_000)
li_r = dict(li_h, usd=100_000)
td_n = mk("teedin108_th", 2, "https://www.teedin108.com/land/view/2/", usd=100_000)
for label, rows5 in [("refresh first", [li_r, td_n]), ("new row first", [td_n, li_r])]:
    merged, st = t.merge_listings([li_h], rows5, {}, TODAY)
    check(f"Geo: refreshed held price is used for duplicates ({label})", [e["u"] for e in merged] == [li_h["u"]]
          and merged[0]["usd"] == 100_000 and st["teedin108_th"]["geo_dupes"] == 1, merged)

# 6. Publishing keeps the listings file's permissions.
work7 = tempfile.mkdtemp()
p7 = os.path.join(work7, "listings.json")
json.dump([], open(p7, "w"))
os.chmod(p7, 0o644)
t.write_json_atomic(p7, [{"u": "a"}])
check("Mode: a 0644 listings file stays 0644 after a replace", stat.S_IMODE(os.stat(p7).st_mode) == 0o644,
      oct(stat.S_IMODE(os.stat(p7).st_mode)))
os.chmod(p7, 0o664)
t.write_json_atomic(p7, [{"u": "b"}])
check("Mode: a 0664 listings file stays 0664", stat.S_IMODE(os.stat(p7).st_mode) == 0o664)
mask = os.umask(0o022)
try:
    t.write_json_atomic(os.path.join(work7, "new.json"), [])
finally:
    os.umask(mask)
check("Mode: a new file follows the umask, not mkstemp's 0600", stat.S_IMODE(os.stat(os.path.join(work7, "new.json")).st_mode) == 0o644)

print(f"\n{'FAILED: ' + ', '.join(FAILS) if FAILS else 'all checks passed'}")
sys.exit(1 if FAILS else 0)
