"""Read public indexes and dated sale pages. Keep only anonymous findings."""

from sources116 import *


def scan(u, kind, remaining=3):
    out = dict(day=str(date.today()), url=u, kind=kind)
    try:
        r = fetch(u)
        out["status"] = r.status_code
        if remaining and r.is_redirect:
            from urllib.parse import urlsplit

            nxt = urljoin(u, r.headers["location"])
            if (
                nxt.startswith("https://")
                and urlsplit(nxt).hostname.removeprefix("www.")
                == urlsplit(u).hostname.removeprefix("www.")
                and "?" not in nxt
            ):
                return scan(nxt, kind, remaining - 1)
        if r.status_code == 200:
            html = BeautifulSoup(r.content, "html.parser")
            text = html.get_text(" ", strip=True)
            out.update(
                chars=len(text),
                challenge=bool(
                    re.search("captcha|verify you are human|access denied", text, re.I)
                ),
                id_hits=[
                    i
                    for i in triple
                    if re.search(
                        r"(?<!\d)" + "[-. ]?".join((i[:2], i[2:5], i[5:])) + r"(?!\d)",
                        text,
                    )
                ],
            )
            if kind == "county":
                out["links"] = sorted(
                    {
                        urljoin(u, a["href"])
                        for a in html.select("a[href]")
                        if re.search(
                            "plow|road|winter|snow removal|easement",
                            a.get_text(" ", strip=True),
                            re.I,
                        )
                        and not re.search("mailto:|tel:|@|javascript:", a["href"], re.I)
                    }
                )
    except Exception as exc:
        out["error"] = error(exc)
    return out


def run():
    jobs = [
        ("https://www.webercountyutah.gov/", "county"),
        ("https://www.webercountyutah.gov/Engineering/", "county"),
        ("https://www.webercountyutah.gov/Roads/", "county"),
        ("https://www.ranchland.com/utah-ranches-for-sale", "sale"),
        ("https://www.hallhall.com/ranches-for-sale/utah/", "sale"),
        ("https://www.landleader.com/land-for-sale/utah", "sale"),
    ]
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(lambda x: scan(*x), jobs))
        put("public", rows)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard):
        run()
