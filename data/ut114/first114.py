from terrain113 import *
from boundary112 import federal
from summit108 import maps
from queue113 import json

D = Path("data/ut114")
anchor = "00-0009-9692"
viewer = "https://maps.wasatch.utah.gov/arcgis/rest/services/MapLayers/Web_Map_Parcels/MapServer/20"


def web(u):
    try:
        r = fetch(u)
        p = BeautifulSoup(r.content, "html.parser")
        print(
            u,
            r.status_code,
            r.headers.get("location"),
            [
                urljoin(u, a["href"])
                for a in p.select("a[href]")
                if re.search(
                    "planning|master plan|agenda|development agreement|jordanelle|mayflower|deer valley|parcel viewer",
                    a.get_text(" ", strip=True),
                    re.I,
                )
            ][:16],
            flush=True,
        )
        return dict(url=u, status=r.status_code)
    except Exception as e:
        return dict(url=u, error=error(e))


def run():
    keys = sorted(read("data/ut113/flags.json"))
    lots = s.get_geo("Wasatch", keys)
    write(W / "wasatch114", {i: g.wkb_hex for i, g in lots.items()})
    p = sh.union_all(list(lots.values()))
    with ThreadPoolExecutor(4) as pool:
        pages = pool.submit(
            lambda: [
                web(u)
                for u in [
                    "https://www.wasatch.utah.gov/",
                    "https://www.wasatch.utah.gov/Planning",
                    "https://www.wasatch.utah.gov/Planning-Commission",
                ]
            ]
        )
        permit = pool.submit(
            federal,
            p,
            [
                '"Wasatch" AND "ski area" AND "permit"',
                '"Deer Valley" AND "permit"',
                '"Mayflower" AND "permit"',
            ],
        )
        write(D / "map.json", maps(lots))
        write(D / "pages.json", pages.result())
        write(D / "permit.json", permit.result())


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
