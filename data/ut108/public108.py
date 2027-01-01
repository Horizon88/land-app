from summit108 import *
from bs4 import BeautifulSoup
from urllib.parse import urljoin

pages = {
    "Park City": "https://www.parkcitymountain.com/the-mountain/about-the-mountain/trail-map.aspx",
    "Deer Valley": "https://www.deervalley.com/explore-the-mountain/mountain/trail-maps",
    "Woodward": "https://www.woodwardparkcity.com/mountain/trail-maps",
}


def run():
    out = {}
    for name, url in pages.items():
        row = out[name] = dict(url=url, date=str(date.today()), type="operator_map")
        try:
            resp = edges.get(url)
            row["status"] = resp.status_code
            soup = BeautifulSoup(resp.content, "html.parser")
            links = sorted(
                {
                    urljoin(resp.url, u)
                    for v in soup.select("a[href],img[src]")
                    for u in [v.get("href") or v.get("src") or ""]
                    if re.search(r"map.*(pdf|jpg|png)|winter.*pdf", u, re.I)
                    and "http" in urljoin(resp.url, u)
                }
            )
            print(name, len(links), [s[:130] for s in links[:4]], flush=True)
            row["links"] = links
        except Exception as e:
            row["status"] = status(e)
    url = ROOT.rstrip("/")
    try:
        entries = get(url, f="json")["services"]
        services = [
            a["name"].split("/")[-1]
            for a in entries
            if re.search(r"plat|subdiv|pud|planned.unit", a["name"], re.I)
        ]
        print(services, flush=True)
        out["catalog"] = dict(url=url, services=services, date=str(date.today()))
    except Exception as e:
        print(status(e))
    safe(out)
    write(W / "web", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
