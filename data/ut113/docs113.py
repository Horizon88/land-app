from archive113 import *


def packet(url):
    rec = dict(url=url)
    try:
        r = fetch(url)
        rec.update(status=r.status_code)
        if r.content.startswith(b"%PDF"):
            pdf = pypdf.PdfReader(io.BytesIO(r.content))
            texts = [p.extract_text() or "" for p in pdf.pages]
            rec.update(
                pages=len(texts),
                text_pages=sum(len(t) > 60 for t in texts),
                hits=check(" ".join(texts), CACHE.split("|")[-1].split("+")),
                mentions={
                    k: [i for i, t in enumerate(texts, 1) if re.search(k, t, re.I)]
                    for k in [
                        "whisper\\s*ridge",
                        "cat[- ]?ski",
                        "powder\\s*mountain",
                        "conditional use",
                    ]
                },
            )
    except Exception as e:
        rec["error"] = error(e)
    return rec


def run():
    jobs = []
    for u in [
        "https://www.webercountyutah.gov/planning/new_planning_commission.php",
        "https://www.cachecounty.gov/meetings.html",
    ]:
        p = BeautifulSoup(fetch(u).content, "html.parser")
        urls = list(
            dict.fromkeys(
                urljoin(u, a["href"])
                for a in p.select("a[href]")
                if re.search("packet|planningcommission|landuse", a["href"], re.I)
                and ".pdf" in a["href"].lower()
            )
        )
        print([v.split("/")[-1] for v in urls[:6]], flush=True)
        jobs += urls[:2]
    write(D / "documents.json", [packet(u) for u in jobs])


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
