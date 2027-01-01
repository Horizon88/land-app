from maps112 import *
import pypdf, logging

logging.getLogger("pypdf").setLevel(logging.ERROR)


def check(text, ids):
    text = re.sub(r"\s", "", text)
    return {
        i: bool(
            re.search(r"(?<!\d)" + "[-.]?".join(i.split("-")) + r"(?!\d)", text, re.I)
        )
        for i in ids
    }


def pdf(url, ids, r):
    try:
        if r.status_code != 200:
            return dict(url=url, status=r.status_code)
        doc = pypdf.PdfReader(io.BytesIO(r.content))
        texts = [p.extract_text() or "" for p in doc.pages]
        return dict(
            url=url,
            status=200,
            pages=len(texts),
            text_pages=sum(len(t.strip()) > 50 for t in texts),
            hits=check("\n".join(texts), ids),
        )
    except Exception as e:
        return dict(url=url, status=error(e))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        url = "https://www.webercountyutah.gov/GIS/zoning/2511941.pdf"
        r = fetch(url)
        result = pdf(url, CACHE.split("|")[-1].split("+"), r)
        write(D / "weber.json", result)
    with patch.object(edges.requests, "request", guard102):
        assert r.content.startswith(b"%PDF")
        data = subprocess.check_output(
            [str(W / "scan"), *CACHE.split("|")[-1].split("+")], input=r.content
        )
        write(D / "ocr.json", json.loads(data))
