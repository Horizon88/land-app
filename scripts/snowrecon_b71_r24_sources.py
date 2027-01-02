"""Read-only official records. No automatic redirects or repeated requests."""

from snowrecon_b71_r24_cache import *
import snowrecon_b71_r21_sources as fetcher
import subprocess


def sources():
    fetcher.root = D
    fetcher.log = D / "public"
    links = {
        0: "https://www.city.uonuma.lg.jp/page/1027785.html",
        1: "https://www.pref.niigata.lg.jp/uploaded/attachment/210474.pdf",
        2: "https://www.pref.niigata.lg.jp/uploaded/attachment/210481.pdf",
        5: "https://www.pref.niigata.lg.jp/uploaded/attachment/210503.pdf",
        6: "https://www.pref.niigata.lg.jp/sec/dourokanri/1356799432521.html",
        7: "https://www.pref.niigata.lg.jp/uploaded/attachment/470157.pdf",
        14: "https://www.pref.niigata.lg.jp/sec/dourokanri/1296590553911.html",
        15: "https://www.pref.niigata.lg.jp/site/dourokanri/douro-daichou-zumen.html",
        16: "https://web.archive.org/web/20261019234744/https://www.city.uonuma.lg.jp/page/1023279.html",
        17: "https://web.archive.org/web/20261019234744/https://www.city.uonuma.lg.jp/page/1022378.html",
        20: "https://web.archive.org/web/20261019234744/https://www.city.uonuma.lg.jp/page/2271.html",
        22: "https://www.pref.niigata.lg.jp/uploaded/attachment/282992.pdf",
        23: "https://www.pref.niigata.lg.jp/uploaded/attachment/282991.pdf",
        24: "https://cyberjapandata.gsi.go.jp/xyz/gazo1/16/58096/25432.jpg",
        25: "https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/16/58096/25432.jpg",
    }
    seen = set()
    for j in [10, *range(12, 23)]:
        data = json.load(open("docs/snowrecon_b71_r%d.json" % j))
        for key in ("sources", "public"):
            for row in data.get(key, []):
                if isinstance(row, dict) and "url" in row:
                    seen.add(row["url"].rstrip("/"))
    for i in links:
        u = links[i]
        assert u.rstrip("/") not in seen
        subprocess.run(["df", "-h", "."], check=True)
        fetcher.fetch("source" + str(i), u)


if __name__ == "__main__":
    sources()
