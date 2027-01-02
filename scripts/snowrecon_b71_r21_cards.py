"""Use the pinned Commons imageinfo, including author-provided attribution."""

from pathlib import Path
import hashlib, json, os
from bs4 import BeautifulSoup

U = Path(os.environ["SNOWRECON_SCRATCH"]) / "lane21"


def read(file):
    return json.loads(Path(file).read_bytes())


def verified_photos(source, ids, subject):
    info = read(U / source)["query"]["pages"]
    photos = []
    for key in ids:
        file = info[key]
        im = file["imageinfo"][0]
        meta = im["extmetadata"]
        assert subject in meta["ImageDescription"]["value"] or subject in file["title"]
        src = im["url"].split("?")[0]
        digest = hashlib.sha256((U / ("image" + key)).read_bytes()).hexdigest()
        assert any(r["url"] == src and r.get("sha256") == digest for r in read(U / "photos"))
        photos.append(
            dict(
                url=src,
                title=file["title"][5:],
                page=im["descriptionurl"].split("?")[0],
                credit=BeautifulSoup(meta["Artist"]["value"], "html.parser").get_text().strip(),
                licence=meta["LicenseShortName"]["value"],
                licenceUrl=meta["LicenseUrl"]["value"].replace("http:", "https:"),
                embed=True,
                sha256=digest,
            )
        )
    return photos


def cards():
    photos = verified_photos("sumon", ("5847947", "2003466", "72509254"), "守門岳")
    iwaki = verified_photos("iwaki", ("158128071", "15405324"), "Iwaki")
    records = {}
    previous = read("docs/snowrecon_b71_r20.json")["sites"]
    for h, x in read(U / "peaks")["rows"].items():
        peak = x["peak"]
        method = "No named peak in the cached ascent sector. Coverage incomplete."
        images = []
        if peak:
            method = (
                "Ascent reaches the mapped summit."
                if peak["end"] <= 10
                else "Highest mapped summit in the 5 km ascent sector. The traced climb stops short."
            )
            if peak["node"] == 4382929357:
                images = iwaki
            if peak["name"] == "守門岳":
                images = photos
                assert "1,537.2" in BeautifulSoup((U / "wiki3").read_bytes(), "html.parser").get_text()
                peak = dict(
                    peak, published="1537.2", publishedSource="https://ja.wikipedia.org/wiki/守門岳"
                )
        item = dict(peak=peak, method=method, photos=images, status="verified" if images else "unknown")
        for n in (19, 20, 21):
            if n == 20 and not any(d["id"] == h for d in previous.values()):
                continue
            records[f"D-b71_r{n}-{h}"] = item
    return records


if __name__ == "__main__":
    Path("docs/snowrecon_peaks_honshu.json").write_text(
        json.dumps(cards(), ensure_ascii=False, indent=2) + "\n"
    )
