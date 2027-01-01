from agenda113 import *


def run():
    pages = [
        "https://www.webercountyutah.gov/planning/new_planning_commission.php",
        "https://www.cachecounty.gov/meetings.html",
        "https://www.cachecounty.gov/pz/county-council-meetings.html",
    ]
    out = []
    for u in pages:
        v = probe(u)
        out.append(v)
    u = read(D / "agenda.json")[0]["url"].replace("/pz/assets/", "/assets/")
    v = dict(url=u)
    out.append(v)
    try:
        r = fetch(u)
        v.update(status=r.status_code)
        if r.content.startswith(b"%PDF"):
            doc = pypdf.PdfReader(io.BytesIO(r.content))
            txt = " ".join(a.extract_text() or "" for a in doc.pages)
            v.update(
                pages=len(doc.pages),
                readable=len(txt) > 60,
                hits=check(txt, CACHE.split("|")[-1].split("+")),
                signal=bool(
                    re.search("Whisper Ridge|cat skiing|Powder Mountain", txt, re.I)
                ),
            )
    except Exception as e:
        v.update(error=error(e))
    write(D / "archive.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
