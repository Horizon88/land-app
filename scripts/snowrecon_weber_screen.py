"""Weber County comparison. Keep county responses, names and full mailing units in RAM."""

import re
from concurrent.futures import ThreadPoolExecutor

from bs4 import BeautifulSoup
from snowrecon_ut_verify import OUT, W, dd, get, n, read, save

BASE = dd.SOURCES["Weber"]
PLOT = "UT-WEBER-230440009--230440010"
# Public ski area, club and development search terms. Never export the returned entities.
TERMS = (
    "Powder Mountain",
    "Powder Haven",
    "Summit Mountain",
    "Nordic Valley",
    "Snowbasin",
    "Snow Basin",
    "Wasatch Peaks",
)
LIR = n.w.URLS["UT-Weber"].replace("/FeatureServer", "_LIR/FeatureServer")


def page(section, **kw):
    return BeautifulSoup(
        get(BASE.replace("results", section), **kw).content, "html.parser"
    )


def controls(term):
    soup = page("results", type="name", name=term)
    assert [x.get_text(strip=True) for x in soup.select("table th")][:2] == [
        "Parcel #",
        "Owner",
    ]
    return {
        re.sub(r"\D", "", row.select("td")[0].get_text())
        for row in soup.select("table tr")
        if row.select("td")
    }


def field(soup, label):
    el = soup.find("strong", string=re.compile("^" + label + "$", re.IGNORECASE))
    if el:
        v = el.parent.find_next_sibling("div")
        return v.get_text(" ", strip=True) if v else ""


def identity(pid):
    soup = page("ownership-info", id=pid)
    return tuple(n.ob.normalize(field(soup, x)) for x in ("Owner", "Mailing"))


def value(pid):
    el = page("current-taxes", id=pid).find(
        "strong", string=re.compile("^Market$", re.IGNORECASE)
    )
    if el:
        amount = re.search(r"\$([\d,]+\.\d+)", el.parent.get_text())
        if amount:
            return float(amount[1].replace(",", ""))
    return None


def screen():
    ids = read(OUT / (PLOT + ".json"))["best"].split("+")
    with ThreadPoolExecutor(4) as pool:
        sets = list(pool.map(controls, TERMS))
        controls_all = sorted(set.union(*sets))
        assert all(re.fullmatch(r"\d{9}", i) for i in controls_all)
        ref = dict(zip(controls_all, pool.map(identity, controls_all)))
        rows = dict(zip(ids, pool.map(identity, ids)))
        values = dict(zip(ids, pool.map(value, ids)))
    assert len({v[0] for v in rows.values()}) == 3 and all(
        all(v) for v in rows.values()
    )

    def attributes(where, fields):
        data = get(
            LIR + "/query",
            where=where,
            outFields=fields,
            returnGeometry="false",
            f="json",
        ).json()
        assert not data.get("exceededTransferLimit")
        return [f["attributes"] for f in data["features"]]

    plats = {
        n.ob.normalize(v["SUBDIV_NAME"])
        for v in attributes(
            " OR ".join(
                "UPPER(SUBDIV_NAME) LIKE '%" + term.upper() + "%'" for term in TERMS
            ),
            "SUBDIV_NAME",
        )
    }
    target = attributes(
        "PARCEL_ID IN ('" + "','".join(ids) + "')",
        "PARCEL_ID,SUBDIV_NAME,HOUSE_CNT,BLDG_SQFT,TOTAL_MKT_VALUE",
    )
    checks = {}
    for pid, (name, mail) in rows.items():
        parts = [f for f in target if f["PARCEL_ID"] == pid]
        assert parts
        amount = values[pid]
        if amount is None:
            amount = next(
                (
                    v["TOTAL_MKT_VALUE"]
                    for v in parts
                    if v["TOTAL_MKT_VALUE"] is not None
                ),
                None,
            )
        checks[pid] = {
            "matched_searches": [
                j
                for j, group in enumerate(sets)
                if any(ref[i][1] == mail for i in group)
            ],
            "record_match": any(name == x for x, y in ref.values()),
            "mail_unit_match": any(mail == y for x, y in ref.values()),
            "resort_plat_match": any(
                n.ob.normalize(v["SUBDIV_NAME"]) in plats - {None} for v in parts
            ),
            "house_count": max(int(v["HOUSE_CNT"] or 0) for v in parts),
            "building_area_known": any(v["BLDG_SQFT"] is not None for v in parts),
            "market_usd": amount,
            "high_value": amount >= 1000000 if amount is not None else None,
        }
    return {
        "status": "unresolved",
        "lead": False,
        "proximity_m": 162,
        "proximity_source": "OpenStreetMap Powder Mountain ski area polygon vs UGRC three-lot union in EPSG:26912, independent review of #481 at 30a6e13a (rounded)",
        "county": BASE,
        "subdivisions": LIR,
        "reference_parcels": len(ref),
        "complete_references": sum(all(v) for v in ref.values()),
        "reference_plats": len(plats - {None}),
        "lots": checks,
        "limits": "County name-index search across Powder Mountain, Nordic Valley, Snowbasin, development and private club records. Full mailing strings include units. Unlisted affiliates, parent control and recorded plat restrictions need independent verification.",
    }


def apply_review():
    """Refresh only the Weber evidence after the geometry run."""
    result = read(W / "screen")
    site = read(OUT / (PLOT + ".json"))
    cards = read(OUT / "cards.json")
    handoff = read(OUT / "handoff.json")
    assert result["lots"].keys() == site["records"].keys()
    assert any(v["mail_unit_match"] for v in result["lots"].values())
    result["status"] = "not a lead: resort or club land"
    result["reopen"] = "Only if verified as an unrelated shared agent or manager."
    site["rule10"] = result
    handoff[PLOT]["rule10"] = result
    lines = cards[PLOT]["lines"][:2]
    lines.extend(
        [
            "Weber County confirms three different company records. UGRC combines three geometry records for 230440012.",
            "Rule 10 · not a lead: resort or club land. 162 m from Powder Mountain (OpenStreetMap polygon, rounded in the independent #481 review). Reopen only if a verified check shows an unrelated shared agent or manager.",
            f"Checked {result['complete_references']} county records with mailing units and {result['reference_plats']} resort subdivision labels. Parent control and recorded plats still need verification.",
        ]
    )
    for pid, v in result["lots"].items():
        flag = (
            "Full county mailing address matches a Powder Mountain development record, including any unit. "
            if v["mail_unit_match"]
            else ""
        )
        if v["record_match"] or v["resort_plat_match"]:
            flag += "Record or subdivision match requires review. "
        money = (
            "Value unknown"
            if v["market_usd"] is None
            else ("High value " if v["high_value"] else "Market value ")
            + f"${v['market_usd']:,}"
        )
        lines.append(
            f"{pid} · {flag}Built-on flag from UGRC house count {v['house_count']}. {money}."
        )
    cards[PLOT]["lines"] = lines
    save(OUT / (PLOT + ".json"), site)
    save(OUT / "cards.json", cards)
    save(OUT / "handoff.json", handoff)
    save(
        OUT / "rule10-run.json",
        {
            "reserved_bytes": int((W / "bytes").read_text()),
            "free_bytes": n.guard(),
            "limit": n.LIMIT,
        },
    )


def refresh_deck():
    import json

    from check_utah import check_utah, classify, resort_match
    from snowrecon_inputs import stamped
    name = "docs/snowrecon_us/utah/index.json"
    path = n.ROOT / name
    data = read(path)
    for i, v in enumerate(sorted(data["rows"], key=resort_match), 1):
        v.update(classify(v), deck_rank=i)
    data["rows"].sort(key=resort_match)
    data.pop("_inputs", None)
    data = stamped(name, data)
    check_utah(data)
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    save(W / "screen", screen())
    apply_review()
    refresh_deck()
