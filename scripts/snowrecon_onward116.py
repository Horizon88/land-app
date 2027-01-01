"""Targeted public access checks on the O19-A endpoint chain."""

import sys, re, json
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import snowrecon_o19_115 as prior
from snowrecon_o19_115 import (
    P,
    patch,
    base,
    r,
    lines,
    read,
    save,
    retry,
    transform,
    xy,
    sh,
)
from snowrecon_access115 import now, MAPS, layer

B = prior.D
D = B / "onward"
W = prior.W.parent / "o19_116"


def stage(k):
    with patch.multiple(prior, D=D, W=W):
        return prior.stage(k)


def clean(k):
    with patch.multiple(prior, D=D, W=W):
        prior.clean(k)


def fetch(k, url, records):
    e = dict(url=url, time=now())
    raw = retry(base.meter.fetch, k, url)
    e.update(http=r.log["requests"][-1].get("http"), available=bool(raw))
    records[k] = e
    print(k, e, flush=True)
    return raw


def lookup():
    stage("inventory")
    rec = {}
    for k, u in [
        ("state", base.a.b.STATE),
        ("county", read(P / "approach/rights.json")["inventory"]["url"]),
    ]:
        d = json.loads(retry(base.meter.fetch, k, u, dict(f="json")) or b"{}")
        print(k, [i["name"] for i in d.get("fields", [])], flush=True)
    for k, url in [
        ("MDT", "https://www.mdt.mt.gov/publications/maps/"),
        ("Ravalli", "https://ravalli.us/"),
        ("roads", "https://www.mdt.mt.gov/publications/maps/county.aspx"),
    ]:
        raw = fetch(k, url, rec)
        if raw:
            print(
                [
                    urljoin(url, x["href"])
                    for x in BeautifulSoup(raw, "html.parser").select("a[href]")
                    if re.search(
                        "road|ravalli|county map|system map|county road",
                        x.get_text(),
                        re.I,
                    )
                ][:20],
                flush=True,
            )
    save(D / "inventory.json", rec)
    clean("inventory")


def federal():
    stage("federal")
    results = {}
    for k in ("usfs", "mvum", "row"):
        hits, v = layer(k, *MAPS[k], sh.union_all(lines()).buffer(0.0003).bounds)
        if hits is not None:
            g = sh.union_all([transform(xy, q) for q, _ in hits])
            v["intersection_m"] = [
                transform(xy, line).intersection(g).length for line in lines()
            ]
        results[k] = v
        print(k, v, flush=True)
        save(D / "federal.json", results)
    clean("federal")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
