from lane127 import *
from bs4 import BeautifulSoup
import re

base = "https://www.wasatchcounty.gov"


def discover(path):
    with run.live():
        r = requests.get(base + path)
        print(r.status_code, r.headers.get("Location"))
        html = BeautifulSoup(r.content, "html.parser")
        print(html.title.get_text()[:65] if html.title else "")
        print(
            set(
                a.get("href")
                for a in html.select("a")
                if re.search(
                    "assessor|recorder|parcel|property search|terms|disclaimer|tax search",
                    a.get_text(),
                    re.I,
                )
            )
        )


def outcome():
    home, page = load("disk")["requests"][:2]
    assert home["status"] == 200 and page["status"] == 522
    return dict(
        anchor="00-0009-9692",
        checked=page["utc"],
        source=base + "/281",
        http=page["status"],
        parcel_requests=0,
        join="not attempted",
        reason="County link unavailable. No anonymous per-parcel endpoint with confirmed terms found. Two external LIR geometry matches remain.",
        status="ownership_unverified",
        sources_exhausted=True,
        reopen_if="County viewer reachable or unambiguous LIR key",
        rule10="unresolved",
        label=None,
        lead=False,
    )


if __name__ == "__main__":
    m.save("wasatch", outcome())
