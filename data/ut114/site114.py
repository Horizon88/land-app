from first114 import *

base = "https://www.wasatchcounty.gov"


def probe(path):
    try:
        r = fetch(base + path)
        p = BeautifulSoup(r.content, "html.parser")
        links = [
            a["href"]
            for a in p.select("a[href]")
            if re.search(
                "mayflower|jordanelle|deer valley|master plan|general plan|parcel map|parcel viewer|planning department|gis map|planning commission",
                str(a),
                re.I,
            )
        ]
        print(
            path,
            r.status_code,
            r.headers.get("location"),
            list(dict.fromkeys(links))[:22],
            flush=True,
        )
    except Exception as e:
        print(error(e), flush=True)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102), ThreadPoolExecutor(
        3
    ) as pool:
        list(pool.map(probe, ["/sitemap", "/279/Meeting-Agendas-Video", "/"]))
