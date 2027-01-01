from docs113 import *


def review():
    u = read(D / "documents.json")[0]["url"]
    pdf = pypdf.PdfReader(io.BytesIO(fetch(u).content))
    out = {}
    for page in [40, 41]:
        text = pdf.pages[page - 1].extract_text()
        out[page] = {
            k: bool(re.search(k, text, re.I))
            for k in [
                "Powder Mountain",
                "Whisper Ridge",
                "Cache County",
                "conditional use",
                "cat skiing",
                "boundary",
                "permit",
                "lease",
                "zone",
                "subdivision",
                "development",
                "resort",
                "ski",
                "road",
                "ordinance",
                "map",
                "agenda",
                "meeting",
                "acres",
            ]
        }
    write(D / "powder.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        review()
