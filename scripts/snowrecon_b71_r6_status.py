"""Private evidence search. Only approved institution URLs and response pins leave scratch."""

from snowrecon_b71_r6 import *
import re, time, requests
from urllib.parse import urlsplit, urlencode
from bs4 import BeautifulSoup


def query(x):
    n = x["name"]
    return n.split("(")[-1].rstrip(")").split(",")[0]


def check():
    seeds = sorted(
        (x for x in read(T / "all") if selected(x) and x["pref"] <= "35"),
        key=lambda x: (x["pref"], x["id"]),
    )
    jobs = {}
    for j in range(0, len(seeds), 6):
        group = seeds[j : j + 6]
        q = (
            "("
            + " OR ".join('"' + query(x) + '"' for x in group)
            + ") (閉鎖 OR 廃止 OR 営業 OR 再開 OR クラブ)"
        )
        url = "https://news.google.com/rss/search?" + urlencode(
            dict(q=q, hl="ja", gl="JP", ceid="JP:ja")
        )
        jobs["press" + str(j)] = (url, [x["id"] for x in group])
    for x in seeds:
        for u in x["sites"] or []:
            if urlsplit(u).hostname in (
                "www.town.ajigasawa.lg.jp",
                "www.city.yokote.lg.jp",
                "www.town.rankoshi.hokkaido.jp",
                "www.snova246.com",
                "www.akasawa.biz",
                "www.wakabuna.com",
                "www.asahikawa-dpc.co.jp",
            ):
                jobs[x["id"]] = (u, [x["id"]])
    out = {}
    blocked = set()
    for k, (url, ids) in jobs.items():
        domain = urlsplit(url).hostname
        if domain in blocked:
            continue
        guard()
        for attempt in range(2):
            try:
                r = requests.get(url, timeout=12, allow_redirects=False)
                b = r.content
                out[k] = dict(
                    url=url, ids=ids, status=r.status_code, date=r.headers.get("Date"), sha256=digest(b)
                )
                if r.status_code in (401, 403):
                    blocked.add(domain)
                if r.status_code < 500:
                    break
            except requests.RequestException as e:
                b = b""
                out[k] = dict(url=url, ids=ids, status=type(e).__name__)
            time.sleep(1)
        (T / k).write_bytes(b)
        print(k, out[k]["status"], len(b), flush=True)
        write(T / "evidence", out)
        time.sleep(0.75)


if __name__ == "__main__":
    check()
