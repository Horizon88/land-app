from source111 import *
from bs4 import BeautifulSoup
from urllib.parse import urljoin

pages = {
    "Summit recorder": "https://www.summitcountyutah.gov/287/Recorder",
    "Cache recorder": "https://www.cachecounty.gov/recorder/",
    "Weber recorder": "https://www.webercountyutah.gov/Recorder/",
    "Snowbasin": "https://www.snowbasin.com/the-mountain/trail-maps/",
    "Powder Mountain": "https://powdermountain.com/trail-map",
}


def inspect(item):
    k, u = item
    try:
        r = edges.get(u, allow_redirects=False)
        p = BeautifulSoup(r.content, "html.parser")
        links = [
            urljoin(u, a["href"])
            for a in p.select("a[href]")
            if re.search(
                "trail.?map|map.*pdf|parcel search|public access|terms of use",
                a.get_text(" ", strip=True) + " " + a["href"],
                re.I,
            )
        ]
        return dict(url=u, status=r.status_code, relevant_links=len(links))
    except Exception as e:
        return dict(url=u, status=error(e))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102), ThreadPoolExecutor(
        3
    ) as pool:
        write(D / "pages.json", dict(zip(pages, pool.map(inspect, pages.items()))))
