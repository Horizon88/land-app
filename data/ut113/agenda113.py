from packets113 import *
from doc112 import check
import pypdf, logging

logging.getLogger("pypdf").setLevel(logging.ERROR)


def run():
    out = []
    for u in links[:2]:
        r = fetch(u)
        p = BeautifulSoup(r.content, "html.parser")
        print(
            [
                (a.get_text(" ", strip=True)[:40], a.get("href", "")[:100])
                for a in p.select("a[href]")
                if re.search(
                    "meeting|commission|utah.gov/pmn|archive|packet", str(a), re.I
                )
            ][:15],
            flush=True,
        )
        for v in sorted(
            set(
                urljoin(u, a["href"])
                for a in p.select("a[href]")
                if re.search("Agenda.*pdf", a["href"], re.I)
            )
        ):
            rec = dict(url=v)
            out.append(rec)
            try:
                x = fetch(v)
                rec.update(status=x.status_code)
                if not x.content.startswith(b"%PDF"):
                    continue
                doc = pypdf.PdfReader(io.BytesIO(x.content))
                txt = " ".join(p.extract_text() or "" for p in doc.pages)
                rec.update(
                    pages=len(doc.pages),
                    readable=len(txt) > 60,
                    hits=check(txt, CACHE.split("|")[-1].split("+")),
                    signal=bool(
                        re.search("Whisper Ridge|cat skiing|Powder Mountain", txt, re.I)
                    ),
                )
            except Exception as e:
                rec["error"] = error(e)
    write(D / "agenda.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
