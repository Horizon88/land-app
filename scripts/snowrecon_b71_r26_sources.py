"""Free public records only. Never repeat a URL or follow a redirect."""

from pathlib import Path
import os, subprocess, json
import snowrecon_b71_r21_sources as fetcher

D = Path(os.environ["SNOWRECON_SCRATCH"]) / "lane26"
city = "https://www.city.uonuma.lg.jp"
gsi = "https://cyberjapandata.gsi.go.jp/xyz/"
sources = dict(
    vector=gsi + "optimal_bvmap-v1/14/14524/6358.pbf",
    mixed=gsi + "seamlessphoto/17/116192/50865.jpg",
    ort=gsi + "ort/17/116192/50865.jpg",
    historic=gsi + "gazo4/16/58096/25432.jpg",
    permit=city + "/life/6/28/138/",
    ski="https://www.suhara-ski.com/",
)
for i in ("1045761", "1045132", "1044915", "1044548"):
    sources["news" + i] = city + "/site/shihou/" + i + ".html"
for i in ("30971", "30752"):
    sources["pdf" + i] = city + "/uploaded/attachment/" + i + ".pdf"
for i in ("2304", "2354", "2355", "2359"):
    sources["page" + i] = city + "/page/" + i + ".html"
sources.update(oku="https://www.okutadami.co.jp/ski/", koide="https://www.sp-koide.org/")


def run():
    assert os.getenv("LANE26_FETCH") == "1"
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

    for i in range(6, 26):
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
        if len(rows) >= 15:
            break
        assert sum(x.get("bytes", 0) for x in rows) < 900 * 2**20
        subprocess.run(["df", "-h", "."], check=True)
        fetcher.fetch(k, url)


if __name__ == "__main__":
    run()
