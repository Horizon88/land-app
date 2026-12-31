"""Public documentary checks. Do not follow redirects or query village servers."""

from snowrecon_r150 import *
import requests
from urllib.parse import urlsplit, quote


def visit(name, url):
    assert urlsplit(url).hostname not in {"www.akaigawa.com", "akaigawa.com"}
    f = T / ("src-" + name)
    if f.exists():
        return
    meta = dict(url=url, checked="2026-12-31", status="not found")
    for attempt in range(2):
        try:
            response = requests.get(url, allow_redirects=False, timeout=12)
            if response.status_code >= 500 and not attempt:
                continue
            meta.update(
                http=response.status_code,
                sha256=hashlib.sha256(response.content).hexdigest(),
                date=response.headers.get("Date"),
            )
            if response.status_code == 200:
                (T / ("body-" + name)).write_bytes(response.content)
            break
        except requests.RequestException:
            continue
    dump(f, meta)
    print(name, meta.get("http"), flush=True)


def check():
    old = data()["sources"]
    for k in ("village", "town", "townroads", "council", "municipal"):
        visit(
            "archive-" + k,
            "https://web.archive.org/cdx/search/cdx?output=json&filter=statuscode:200&limit=-1&url="
            + quote(old[k]["url"], safe=""),
        )
    for k, u in dict(
        law="https://www1.g-reiki.net/akaigawa/reiki_menu.html",
        minutes="https://ssp.kaigiroku.net/tenant/akaigawa/SpTop.html",
        pref="https://www.pref.hokkaido.lg.jp/kn/ddr/",
        region="https://www.shiribeshi.pref.hokkaido.lg.jp/kk/okk/",
    ).items():
        visit(k, u)
    for k in ("legal", "ledger", "forestinfo", "farminfo", "plowlist", "winter"):
        visit(k, old[k]["url"])
    for k, u in dict(
        national="https://maps.gsi.go.jp/development/vt.html",
        attributes="https://github.com/gsi-cyberjapan/experimental_rdcl",
        transport="https://www.hkd.mlit.go.jp/ky/kn/dou_kan/",
        kiroro="https://www.kiroro.co.jp/ja/snowworld/",
        tengu="https://tenguyama.ckk.chuo-bus.co.jp/",
        asari="https://asari-ski.com/",
        niki="https://www.town.niki.hokkaido.jp/",
        fee=data()["pins"]["fees"]["url"],
    ).items():
        visit(k, u)


def snapshots():
    for k in ("village", "townroads", "municipal"):
        index = read(T / ("body-archive-" + k))
        if len(index) > 1:
            _, date, url, *_ = index[-1]
            visit("snapshot-" + k, "https://web.archive.org/web/" + date + "id_/" + url)
    for k, url in dict(
        kiroroMap="https://www.kiroro.co.jp/ja/guide_map/",
        tenguMap="https://tenguyama.ckk.chuo-bus.co.jp/winter/",
        asariMap="https://asari-ski.com/slopes",
        roads="https://www.pref.hokkaido.lg.jp/kn/ddr/docs/",
        classification="https://maps.gsi.go.jp/development/ichiran.html",
    ).items():
        visit(k, url)


def records():
    for k, path in dict(
        minutes="gikai_jimukyoku/post_95.html",
        resolutions="gikai_jimukyoku/index19.html",
        bylaws="gyosei/post_90.html",
    ).items():
        url = "https://www.akaigawa.com/kurashi/" + path
        visit(
            "index-" + k,
            "https://web.archive.org/cdx/search/cdx?output=json&filter=statuscode:200&limit=-1&url="
            + quote(url, safe=""),
        )
        f = T / ("body-index-" + k)
        if f.exists() and len(read(f)) > 1:
            _, date, target, *_ = read(f)[-1]
            visit(
                "snapshot-" + k, "https://web.archive.org/web/" + date + "id_/" + target
            )
    visit("asariSlopes", "https://asari-ski.com/slopes/")
    visit(
        "regionalRoads",
        "https://www.shiribeshi.pref.hokkaido.lg.jp/kk/okk/a0003/b0001/",
    )
    visit("prefRouteMap", "https://www.pref.hokkaido.lg.jp/kn/ddr/a0001/b0003/")


def official():
    visit("bylawPublisher", "https://houmu.h-chosonkai.gr.jp/~reikidb/")
    visit(
        "councilPdfs",
        "https://web.archive.org/cdx/search/cdx?output=json&filter=statuscode:200&filter=mimetype:application/pdf&collapse=urlkey&url=www.akaigawa.com/manage/wp-content/uploads/*",
    )
    visit("roadInventory", "https://www.pref.hokkaido.lg.jp/kn/ddr/a0010/")
    visit("skiNiki", "https://www.consadole-sports.jp/")


def council():
    from bs4 import BeautifulSoup
    import fitz, re

    visit("lawSearch", "https://houmu.h-chosonkai.gr.jp/~reikidb/top/search")
    index = read(T / "body-councilPdfs")[1:]
    for kind in ("resolutions", "minutes"):
        soup = BeautifulSoup(
            (T / ("body-snapshot-" + kind)).read_bytes(), "html.parser"
        )
        files = {i["href"].split("/")[-1] for i in soup.select('a[href$=".pdf"]')}
        for i, row in enumerate(index):
            if row[2].split("/")[-1] not in files:
                continue
            belt.guard()
            name = kind + str(i)
            visit(name, "https://web.archive.org/web/" + row[1] + "id_/" + row[2])
            m = read(T / ("src-" + name))
            if m.get("http") in (401, 402, 403, 429):
                return
            f = T / ("body-" + name)
            if not f.exists() or not f.read_bytes().startswith(b"%PDF"):
                continue
            with fitz.open(f, filetype="pdf") as doc:
                pages = [re.sub(r"\s+", "", p.get_text()) for p in doc]
                m["pages"] = len(pages)
                m["textPages"] = sum(len(p) > 30 for p in pages)
                m["hits"] = [
                    j + 1
                    for j, p in enumerate(pages)
                    if re.search(
                        "村道路線|村道の認定|道路台帳|路線の認定|村道.{0,8}変更", p
                    )
                ]
                if m["hits"]:
                    print("review", name, m["hits"], flush=True)
                dump(T / ("src-" + name), m)


def ordinances():
    from bs4 import BeautifulSoup

    root = "https://houmu.h-chosonkai.gr.jp/~reikidb/"
    s = requests.Session()
    page = s.get(root + "?choson_no=2", allow_redirects=False, timeout=14)
    if page.status_code != 302:
        return
    url = root + "top/search"
    page = s.get(url, allow_redirects=False, timeout=14)
    if page.status_code != 200 or "赤井川村" not in page.content.decode():
        return
    for j, keywords in enumerate(
        [["道路台帳", "村道路線", "路線の認定"], ["林道", "農道", "村道"]]
    ):
        form = {
            x["name"]: x.get("value", "")
            for x in BeautifulSoup(page.content, "html.parser").select(
                "#SearchSearchForm input[name]"
            )
            if x.get("type") != "radio" or x.has_attr("checked")
        }
        for i, k in enumerate(keywords):
            form[f"data[Search][honbun{i+1}]"] = k
        name = f"ordinances{j}"
        rec = dict(url=url, keywords=keywords, checked="2026-12-31", status="not found")
        for _ in range(2):
            try:
                res = s.post(url, data=form, allow_redirects=False, timeout=14)
                rec.update(
                    http=res.status_code,
                    date=res.headers.get("Date"),
                    sha256=hashlib.sha256(res.content).hexdigest(),
                )
                if res.status_code == 200:
                    (T / ("body-" + name)).write_bytes(res.content)
                break
            except requests.RequestException:
                continue
        dump(T / ("src-" + name), rec)
        print(name, rec.get("http"))
        if rec.get("http") != 200:
            return


def laws():
    root = "https://houmu.h-chosonkai.gr.jp/~reikidb/"
    s = requests.Session()
    if (
        s.get(root + "?choson_no=2", allow_redirects=False, timeout=15).status_code
        != 302
    ):
        return
    for i in (4218248, 4218236, 4218325):
        url = root + "top/detail/" + str(i)
        res = s.get(url, allow_redirects=False, timeout=15)
        if res.status_code != 200:
            return
        name = "text" + str(i)
        (T / ("body-" + name)).write_bytes(res.content)
        dump(
            T / ("src-" + name),
            dict(
                url=url,
                checked="2026-12-31",
                status="not found",
                http=200,
                date=res.headers.get("Date"),
                sha256=hashlib.sha256(res.content).hexdigest(),
            ),
        )


def published():
    from bs4 import BeautifulSoup

    for i in (4218248, 4218236, 4218325):
        frame = BeautifulSoup(
            (T / ("body-text" + str(i))).read_bytes(), "html.parser"
        ).select_one("iframe#myframe")
        if frame and frame["src"].startswith("/~reikidb/"):
            visit("bylaw" + str(i), "https://houmu.h-chosonkai.gr.jp" + frame["src"])
