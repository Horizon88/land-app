"""Retain counts only from the Nevada card and field availability from Idaho."""

import re
from bs4 import BeautifulSoup
from scope62 import D, guarded, read, t


def check():
    sources = read(D.parent / "snowrecon_us_club60/checks.json")
    url = sources["sources"]["ID"]
    r = guarded(url, params={"f": "json"}, timeout=40)
    r.raise_for_status()
    fields = {f["name"].lower() for f in r.json()["fields"]}
    assert {"owner1", "owner2", "lgladdr"} <= fields
    assert not any(
        re.search("mail|street|city|state|zip|addr", k) for k in fields - {"lgladdr"}
    )
    card = sources["county_mail"]["NV"] + "7080091"
    r = guarded(card, timeout=45)
    r.raise_for_status()
    lines = list(
        BeautifulSoup(r.content, "html.parser")
        .select_one(".ownership div")
        .stripped_strings
    )
    interests = sum("%" in line for line in lines)
    cities = sum(
        bool(re.fullmatch(r"(.+?),\s*([A-Z]{2})\s+(\d{5}(?:-\d{4})?)", line))
        for line in lines
    )
    assert interests > cities > 0
    gaps = {
        "7080091": dict(
            source=card,
            interests=interests,
            locality_rows=cities,
            missing="Separate mailing street including unit, city, state and ZIP5 for each interest",
        ),
        "RP57N03W030001A": dict(
            source=url,
            missing="Mailing street including unit, city, state and ZIP5 absent from public layer. Legal description excluded.",
        ),
    }
    assert all(sources["lots"][k]["irs_eo"] == "owner_fields_missing" for k in gaps)
    t.save(D / "fields.json", gaps)


if __name__ == "__main__":
    check()
