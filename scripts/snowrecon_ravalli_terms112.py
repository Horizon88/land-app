"""Only the direct public attachment on the county map, with no retained document or identifiers."""

import requests, io
from urllib.parse import urlsplit
from snowrecon_ravalli112 import (
    D,
    stage,
    clean,
    county,
    r,
    transform,
    edge,
    p,
    save,
    datetime,
    timezone,
)


def attachment():
    stage("attachment")
    url = county + "Conservation_Easements/FeatureServer/0"
    hits = r.spatial("County map attachment", url, "URL", transform(edge.ll, p).bounds)
    assert len(hits) == 1
    link = hits[0][1]["URL"]
    parsed = urlsplit(link)
    print(parsed.scheme, parsed.hostname)
    assert parsed.hostname == "rc17.ravallicounty.gov" and parsed.path.lower().endswith(
        ".pdf"
    )
    row = dict(
        source="County conservation layer public PDF",
        url=url,
        method="GET",
        date=r.DAY,
        free_bytes=r.guard(),
        http=None,
    )
    r.log["requests"].append(row)
    info = dict(at=datetime.now(timezone.utc).isoformat(), terms="unknown")
    try:
        with requests.get(link, allow_redirects=False, timeout=25, stream=True) as resp:
            row["http"] = resp.status_code
            print(resp.status_code)
            if resp.status_code != 200:
                return
            data = bytearray()
            for chunk in resp.iter_content(65536):
                r.log["reserved"] += len(chunk)
                assert r.log["reserved"] <= r.budget
                data.extend(chunk)
                if len(data) > 64 * 2**20:
                    return
            row["bytes"] = len(data)
            if data.startswith(b"%PDF"):
                from pypdf import PdfReader

                doc = PdfReader(io.BytesIO(data))
                info["pages"] = len(doc.pages)
                print(len(doc.pages), [len(page.extract_text()) for page in doc.pages])
    except requests.RequestException as error:
        row["error"] = type(error).__name__
    finally:
        save(r.LOG, r.log)
        save(D / "attachment.json", info)
        clean("attachment")


if __name__ == "__main__":
    attachment()
