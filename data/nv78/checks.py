from audit import *
from records import dd, patch, ut as ut63
import snowrecon_us72 as us72
import csv, io
from bs4 import BeautifulSoup

edges.W = W


def probe(job):
    key, url = job
    try:
        r = edges.get(url)
        if key.startswith("IRS"):
            rows = list(csv.DictReader(io.StringIO(r.content.decode("latin1"))))
            return dict(
                rows=len(rows),
                counts=dict(Counter(us72.category(v, names) for v in rows)),
            )
        return r.status_code
    except Exception as e:
        return status(e)


if __name__ == "__main__":
    names = us72.operating()
    urls = {
        "IRS" + s: "https://www.irs.gov/pub/irs-soi/eo_" + s.lower() + ".csv"
        for s in ["NV", "UT"]
    }
    urls.update(
        Elko="https://elko-search.gsacorp.io/parcel/008120022",
        Lander="https://www.landercountynv.org/",
        Nye="https://www.nyecountynv.gov/150/Assessor",
        Humboldt="https://www.humboldtcountynv.gov/149/Assessor",
        WhitePine="https://www.whitepinecounty.net/152/Assessor",
        Tooele="https://tooelecounty.gov/assessor/",
        Utah="https://www.utahcounty.gov/landrecords/",
        Summit=dd.SOURCES["Summit"],
    )
    with ThreadPoolExecutor(5) as pool:
        results = dict(zip(urls, pool.map(probe, urls.items())))
    print(results, flush=True)
    write(W / "checks", dict(urls=urls, results=results))
