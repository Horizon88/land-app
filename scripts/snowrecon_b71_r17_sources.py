"""Allow only fresh public pages and counted WorldCover windows."""

from snowrecon_b71_r17_roads import *
from snowrecon_b71_r15_sources import source, urldefrag
from bs4 import BeautifulSoup
from urllib.parse import urljoin

PUB = R / "public"
PUB.mkdir(exist_ok=True)


def startweb():
    source.public = PUB
    source.manifest = PUB / "log.json"
    source.log = read(source.manifest) if source.manifest.exists() else []
    source.seen.update(x["url"] for x in fourteen()["public"] + prior15()["public"] + prior()["public"])
    source.seen = {urldefrag(u)[0].rstrip("/") for u in source.seen}


def page(name, url):
    if urldefrag(url)[0].rstrip("/") in source.seen:
        return
    if any(x["name"] == name or x["url"] == url for x in source.log):
        return
    assert len(source.log) < 30
    source.get(name, url)


if __name__ == "__main__":
    startweb()
    for arg in sys.argv[1:]:
        page(*arg.split("=", 1))
