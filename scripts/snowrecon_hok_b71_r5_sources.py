"""Archive free institutional pages privately. Only source metadata is public."""

import hashlib, json, time, requests, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from bs4 import BeautifulSoup

D = Path.home() / ".cache/snowrecon/hok-b71-r5/sources"
D.mkdir(exist_ok=True, parents=True)


def visit(key, url):
    p = D / key
    meta = D / (key + ".pin")
    if meta.exists():
        pin = json.loads(meta.read_bytes())
        assert pin["url"] == url
        return
    for attempt in range(2):
        try:
            r = requests.get(url, timeout=15)
            raw = r.content
            pin = dict(
                url=url,
                final=r.url,
                status=r.status_code,
                date=r.headers.get("Date"),
                modified=r.headers.get("Last-Modified"),
                sha256=hashlib.sha256(raw).hexdigest(),
            )
            if r.status_code < 500:
                break
        except requests.RequestException as exc:
            raw = b""
            pin = dict(url=url, status=type(exc).__name__)
        if not attempt:
            time.sleep(1)
    p.write_bytes(raw)
    pin["checked"] = datetime.date.today().isoformat()
    meta.write_text(json.dumps(pin))
    print(key, pin["status"], len(raw), flush=True)


def links(key, pattern):
    import re

    u = json.loads((D / (key + ".pin")).read_bytes())
    if u["status"] != 200:
        return
    for a in BeautifulSoup((D / key).read_bytes(), "html.parser").select("a[href]"):
        text = " ".join(a.stripped_strings)
        if re.search(pattern, text):
            print(text[:64], urljoin(u["final"], a["href"]))


roots = dict(
    rusutsu="https://www.vill.rusutsu.lg.jp/",
    sobetsu="https://www.town.sobetsu.lg.jp/",
    resort="https://rusutsu.com/",
    hok="https://www.pref.hokkaido.lg.jp/kn/ddr/",
    forest="https://www.pref.hokkaido.lg.jp/sr/srs/",
    winter="https://info-road.hdb.hkd.mlit.go.jp/",
)
if __name__ == "__main__":
    for k, v in roots.items():
        visit(k, v)
pages = dict(
    rmap=roots["rusutsu"] + "hotnews/sitemap/",
    roads=roots["rusutsu"] + "hotnews/detail/00004599.html",
    smap=roots["sobetsu"] + "sitemap.html",
    development=roots["resort"] + "rusutsu-maps/",
    snow=roots["resort"] + "snow-and-weather-report/",
    trail=roots["resort"] + "trail-map/",
    forestRoads=roots["forest"] + "a0004/b0001/",
    farm="https://www.pref.hokkaido.lg.jp/ns/nbt/",
    fees="https://www1.touki.or.jp/service/index.html",
)
if __name__ == "__main__":
    for k, v in pages.items():
        visit(k, v)
if __name__ == "__main__":
    d = json.loads(Path("docs/snowrecon_r149.json").read_bytes())
    for k in ("forestinfo", "farminfo", "plowlist", "winter"):
        visit("regionWinter" if k == "winter" else k, d["sources"][k]["url"])
    visit("feePage", d["pins"]["fees"]["url"])
    visit("ordinance", "http://houmu.h-chosonkai.gr.jp/~reikidb/top/search/t:0.12454700%201458122124")
    visit("sobetsuCouncil", roots["sobetsu"] + "gikai.html")
    visit("notice", "https://www.vill.rusutsu.lg.jp/hotnews/files/00004500/00004599/20261218094142.pdf")
    visit("council", roots["rusutsu"] + "hotnews/detail/00004407.html")
    visit("fieldmap", roots["resort"] + "wp-content/uploads/fieldmap_winter_jp.pdf")
    visit("trailmap", roots["resort"] + "wp-content/uploads/trailmap_jp.pdf")
    for name, pattern in [
        ("council", "議会だより"),
        ("plowlist", "道路除雪_3M"),
        ("regionWinter", "R8冬期"),
    ]:
        for j, a in enumerate(BeautifulSoup((D / name).read_bytes(), "html.parser").select("a[href]")):
            if pattern in a.get_text():
                visit(
                    name + str(j),
                    urljoin(json.loads((D / (name + ".pin")).read_bytes())["url"], a["href"]),
                )
