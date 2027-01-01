from summit108 import *
from datetime import datetime, timezone
from bs4 import BeautifulSoup


def run():
    url = "https://www.arcgis.com/sharing/rest/search"
    a = read(D / "gaps.json")
    page = get(
        url,
        q=a["regions"]["Nevada"]["query"],
        sortField="modified",
        sortOrder="desc",
        num=100,
        f="json",
    )
    items = [
        dict(
            item=r["id"],
            modified=str(
                datetime.fromtimestamp(r["modified"] / 1000, timezone.utc).date()
            ),
        )
        for r in page["results"]
        if re.search("parcel|cadastr", r["title"], re.I)
    ]
    print(items[:3], flush=True)
    a["recent_statewide"] = items
    safe(a)
    write(D / "gaps.json", a)
    q = 'orgid:gyfpgFh2Wj2gglYD AND (plat OR subdivision OR PUD OR "planned unit") AND type:"Feature Service"'
    entries = get(url, q=q, num=100, f="json")
    print(
        "catalog",
        entries["total"],
        [v["title"][:50] for v in entries["results"][:12]],
        flush=True,
    )
    web = read(W / "web")
    web["planning"] = dict(
        url=url,
        date=str(date.today()),
        query=q,
        items=[v["id"] for v in entries["results"]],
    )
    for u in ["https://woodwardparkcity.com/", "https://www.woodwardparkcity.com"]:
        try:
            resp = edges.get(u)
            links = [
                v["href"]
                for v in BeautifulSoup(resp.content, "html.parser").select("a[href]")
                if "map" in v["href"].lower()
            ]
            print(resp.status_code, [v[:100] for v in links[:4]])
            break
        except Exception as e:
            print(status(e))
            break
    write(W / "web", web)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
