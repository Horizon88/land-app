"""Free public records only. Never repeat a URL or follow a redirect."""

from pathlib import Path
import os, subprocess, json
import snowrecon_b71_r21_sources as fetcher

D = Path(os.environ["SNOWRECON_SCRATCH"]) / "lane25"
city = "https://www.city.uonuma.lg.jp"
pref = "https://www.pref.niigata.lg.jp"
sources = dict(
    council=city + "/site/gikai/list22-48.html",
    works=city + "/soshiki/18/",
    roads=city + "/page/2283.html",
    minutes="https://ssp.kaigiroku.net/tenant/uonuma/SpTop.html",
    archive="https://archive.org/wayback/available?url=www.city.uonuma.lg.jp%2Fpage%2F2271.html",
    ledger=pref + "/uploaded/attachment/519753.pdf",
    warning=pref + "/uploaded/attachment/282993.pdf",
    region=pref + "/site/uonuma-seibi/",
    snow11=pref + "/sec/uonuma_seibi/1300136493563.html",
    snow12=pref + "/sec/uonuma_seibi/1348002102104.html",
    mlit="https://www.hrr.mlit.go.jp/chokoku/99/125/",
    records="https://www.hrr.mlit.go.jp/chokoku/98/116/",
    roadinfo="https://www.road-info-prvs.mlit.go.jp/roadinfo/pc/",
    ski=city + "/life/6/31/148/",
    tour=city + "/life/5/24/112/",
    price="https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-L01-2026.html",
    historic="https://cyberjapandata.gsi.go.jp/xyz/gazo2/16/58096/25432.jpg",
)
sources.update(
    archivecopy="https://web.archive.org/web/20260615195845/https://www.city.uonuma.lg.jp/page/2271.html",
    park=city + "/page/2371.html",
    pricepoints="https://nlftp.mlit.go.jp/ksj/gml/data/L01/L01-26/L01-26_15_GML.zip",
    storm=pref + "/uploaded/attachment/101839.pdf",
    storm12=pref + "/uploaded/life/867444_2827804_misc.pdf",
    winter=city + "/soshiki/9/",
    agriculture=city + "/soshiki/17/",
    historic3="https://cyberjapandata.gsi.go.jp/xyz/gazo3/16/58096/25432.jpg",
    worksarchive="https://archive.org/wayback/available?url=www.city.uonuma.lg.jp%2Fsoshiki%2F18%2F",
    ledgerarchive="https://archive.org/wayback/available?url=www.pref.niigata.lg.jp%2Fsite%2Fdourokanri%2Fdouro-daichou-zumen.html",
    **{
        "vote" + str(i): city + "/site/gikai/" + n + ".html"
        for i, n in enumerate(["1039062", "1021881", "1030597", "1011626", "2849"])
    }
)
sources.update(
    archivedworks="https://web.archive.org/web/20260513153152/https://www.city.uonuma.lg.jp/soshiki/18/",
    archivedledger="https://web.archive.org/web/20260901012033/https://www.pref.niigata.lg.jp/site/dourokanri/douro-daichou-zumen.html",
)


def run():
    assert os.getenv("LANE25_FETCH") == "1"
    fetcher.root = D
    fetcher.log = D / "public"
    old = set()

    def collect(data):
        if isinstance(data, dict):
            for v in data.values():
                collect(v)
        elif isinstance(data, list):
            for v in data:
                collect(v)
        elif isinstance(data, str) and data.startswith("https://"):
            old.add(data.rstrip("/"))

    for i in range(6, 25):
        p = Path("docs/snowrecon_b71_r%d.json" % i)
        if p.exists():
            collect(json.loads(p.read_bytes()))
    for p in D.parent.glob("**/log.json"):
        if p.stat().st_size < 10000000:
            collect(json.loads(p.read_bytes()))
    for k, url in sources.items():
        if url.rstrip("/") in old:
            continue
        rows = json.loads(fetcher.log.read_bytes()) if fetcher.log.exists() else []
        if len(rows) >= 25:
            break
        assert sum(x.get("bytes", 0) for x in rows) < 900 * 2**20
        subprocess.run(["df", "-h", "."], check=True)
        fetcher.fetch(k, url)


if __name__ == "__main__":
    run()
