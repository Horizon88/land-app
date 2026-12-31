"""Free public information only. No submission, authentication or paid lookup."""

from snowrecon_r149 import *
import requests


def check(key, url, tries):
    f = T / ("source-" + key)
    if f.exists():
        return read(f)
    for _ in range(tries):
        try:
            res = requests.get(url, timeout=18)
            if res.status_code == 200 or res.status_code in (401, 402):
                break
        except requests.RequestException:
            res = None
    if res is None:
        d = dict(url=url, status="unavailable")
    else:
        d = dict(
            url=url,
            status=res.status_code,
            date=res.headers.get("Date"),
            sha256=hashlib.sha256(res.content).hexdigest(),
        )
        if res.status_code == 200:
            (T / ("body-" + key)).write_bytes(res.content)
            if key == "fee":
                d["confirmed"] = "330円" in res.content.decode(errors="ignore")
    print(key, d["status"], flush=True)
    dump(f, d)
    return d


def collect():
    sources = read(inp.R148)["sources"]
    for k, v in sources.items():
        if v["status"] == 403:
            check(k, v["url"], 1)
    for k in ("legal", "ledger", "plowlist", "winter", "farminfo", "forestinfo"):
        check(k, sources[k]["url"], 2)
    for key, url in dict(
        fee="https://www1.touki.or.jp/getting-started/",
        municipalities="https://www.pref.hokkaido.lg.jp/ss/scs/links.html",
        portal="https://www.harp.lg.jp/opendata/",
        councilIndex="https://www1.g-reiki.net/",
        villageInfo="https://www.akaigawa.com/gyousei/",
        prefData="https://www.pref.hokkaido.lg.jp/ss/dtf/opendata/",
    ).items():
        check(key, url, 1 if "akaigawa" in url else 2)


def catalog():
    root = "https://www.harp.lg.jp/opendata/dataset/"
    check("catalog", root, 2)
    check("search", root + "search/", 2)
    for i, k in enumerate(["", "道路台帳", "認定路線", "村道", "林道", "農道", "除雪"]):
        check("aka" + str(i), root + "search/?s%5Barea_id%5D=80&s%5Bkeyword%5D=" + k, 2)


if __name__ == "__main__":
    collect()
    catalog()
