from whisper112 import *

D = Path("data/ut113")
urls = [
    "https://www.whisperridgeutah.com/",
    "https://www.cachecounty.gov/pz/",
    "https://www.webercountyutah.gov/planning/",
    "https://www.utah.gov/pmn/",
]


def inspect_page(u):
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
                    "agenda|minutes|packets|planning commission|terrain|ski map|cat ski",
                    a.get_text(" ", strip=True),
                    re.I,
                )
            ][:12],
            flush=True,
        )
        return dict(url=u, status=r.status_code)
    except Exception as e:
        return dict(url=u, error=error(e))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102), ThreadPoolExecutor(
        4
    ) as pool:
        write(D / "pages.json", list(pool.map(inspect_page, urls)))
        write(D / "whisper.json", run())
