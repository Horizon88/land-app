from terrain113 import *

links = [
    "https://www.cachecounty.gov/pz/planningcommission.html",
    "https://www.webercountyutah.gov/planning/planning_commission.php",
    "https://whisperridgeutah.com/",
    "https://www.whisperridge.com/",
]


def probe(u):
    try:
        r = fetch(u)
        p = BeautifulSoup(r.content, "html.parser")
        links = [
            urljoin(u, a["href"])
            for a in p.select("a[href]")
            if re.search(
                "agenda|minutes|packet|terrain|ski map|cat ski|archives|whisper|201[56789]",
                str(a),
                re.I,
            )
        ]
        print(
            u,
            r.status_code,
            r.headers.get("location"),
            len(links),
            links[:8],
            flush=True,
        )
        return dict(
            url=u,
            status=r.status_code,
            links=len(links),
            terms=bool(re.search("Whisper Ridge", p.get_text(" ", strip=True), re.I)),
        )
    except Exception as e:
        return dict(url=u, error=error(e))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102), ThreadPoolExecutor(
        3
    ) as pool:
        write(D / "packets.json", list(pool.map(probe, links)))
