"""Only fresh public documents, no redirects or retries."""

from snowrecon_b71_r15_sources import *
from snowrecon_b71_r16_bounds import L, prior15


def fetch16():
    source.public = L / "public"
    source.public.mkdir(exist_ok=True)
    source.manifest = source.public / "log.json"
    source.log = read(source.manifest) if source.manifest.exists() else []
    old = {
        urldefrag(x)[0].rstrip("/")
        for x in source.seen | {x["url"] for x in fourteen()["public"] + prior15()["public"]}
    }
    for name, url in items.items():
        assert urldefrag(url)[0].rstrip("/") not in old and len(items) <= 20
        source.get(name, url)


items = {
    "doc1": "https://www.hrr.mlit.go.jp/road/doro_bousaijoho_webmap/main/map.html",
    "doc4": "https://www.city.uonuma.lg.jp/page/2283.html",
    "doc5": "https://www.pref.niigata.lg.jp/uploaded/attachment/210477.pdf",
    "doc18": "https://www.pref.niigata.lg.jp/sec/dourokanri/1356852262106.html",
    "doc20": "https://www.pref.niigata.lg.jp/uploaded/attachment/340433.pdf",
    "doc21": "https://www.pref.niigata.lg.jp/uploaded/attachment/381912.pdf",
    "doc25": "https://www.thr.mlit.go.jp/yamagata/syucho/sagaeiji/contents/news/202612-1/index.pdf",
    "doc85": "https://www.town.nishikawa.yamagata.jp/life/1/4/",
    "doc87": "https://www.mlit.go.jp/road/bosai/fuyumichi/list/list82.pdf",
    "doc88": "https://www.iine-uonuma.jp/32680/",
}
if __name__ == "__main__":
    fetch16()
