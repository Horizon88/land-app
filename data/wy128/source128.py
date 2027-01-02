from lane128 import *
from bs4 import BeautifulSoup
import re, json, subprocess
from urllib.parse import urljoin


def carbon(k, ref="199de884"):
    return json.loads(
        subprocess.check_output(
            ["git", "show", ref + ":data/snowrecon_us_carbon125/" + k + ".json"]
        )
    )


def query(key, url, params=None):
    log = load("sources") if (m.D / "sources.json").exists() else {}
    assert key not in log
    rec = log[key] = dict(url=url)
    try:
        with run.live():
            r = requests.get(url, params=params)
            return r
    except Exception as ex:
        rec["error"] = type(ex).__name__
    finally:
        rec["request"] = len(load("disk")["requests"]) - 1
        m.save("sources", log)


def catalog(key, q):
    r = query(
        key, "https://www.arcgis.com/sharing/rest/search", dict(q=q, f="json", num=60)
    )
    if r:
        out = [(v["title"], v["url"]) for v in r.json()["results"] if v.get("url")]
        (m.W / key).write_text(json.dumps(out))
        print(key, [x[0] for x in out][:15], flush=True)


def page(key, url):
    r = query(key, url)
    if r:
        out = [
            (a.get_text(strip=True)[:80], urljoin(url, a["href"]))
            for a in BeautifulSoup(r.content, "html.parser").select("a[href]")
            if re.search(
                "road|commission|resolution|easement|maps|GIS|lease|right.of.way",
                a.get_text(),
                re.I,
            )
        ]
        (m.W / key).write_text(json.dumps(out))
        print(key, out[:4], flush=True)


if __name__ == "__main__":
    catalog("wydot", 'WYDOT "functional classification" type:"Feature Service"')
    catalog("osli", 'Wyoming "OSLI" type:"Feature Service"')
    catalog("county", 'Carbon County Wyoming roads type:"Feature Service"')
    page("state", "https://lands.wyo.gov/resources/maps-records")
    page("commission", "https://www.carboncountywy.gov/")
