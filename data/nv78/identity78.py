from checks import *
from records import retrieve


def norm(v):
    return re.sub("[^A-Z0-9]", "", v.upper())


def elko(i):
    try:
        apn = i.zfill(9)
        s = BeautifulSoup(
            edges.get("https://elko-search.gsacorp.io/parcel/" + apn).content,
            "html.parser",
        )
        assert "-".join((apn[:3], apn[3:6], apn[6:])) in s.get_text()
        (div,) = s.select("div.ownership > div")
        mailing = div.select_one("p")
        addr = norm(mailing.get_text(" ")) if mailing else ""
        if mailing:
            mailing.decompose()
        name = norm(div.get_text(" "))
        assert name and name not in ("UNKNOWN", "WITHHELD", "REDACTED", "PRIVATE")
        flags = dict(
            source="checked",
            public_indicator=any(
                x in name
                for x in (
                    "UNITEDSTATES",
                    "USFOREST",
                    "STATEOFNEVADA",
                    "USDEPT",
                    "BUREAUOFLAND",
                )
            ),
            operator_signal=any(
                x in name
                for x in (
                    "SKIRESORT",
                    "SKICLUB",
                    "SNOBOWL",
                    "RUBYMOUNTAINHELI",
                    "VAILRESORT",
                    "BOYNE",
                    "ALTERRAMOUNTAIN",
                    "YELLOWSTONECLUB",
                    "POWDERMOUNTAIN",
                )
            ),
            plat_signal=(
                bool(
                    re.search(
                        "RESORT|SKI CLUB|SKI AREA",
                        s.select_one("section.legal").get_text(" ").upper(),
                    )
                )
                if s.select_one("section.legal")
                else None
            ),
        )
        for tr in s.select("table.grid-transposed tbody tr"):
            field = tr.select_one("th").get_text(strip=True)
            v = (
                tr.select("td")[1]
                .get_text(strip=True)
                .replace("$", "")
                .replace(",", "")
            )
            if re.fullmatch("[0-9.]+", v):
                if field == "Total Building Value":
                    flags["built"] = float(v) > 0
                if field == "Net Assessed Value":
                    flags["high_assessed"] = float(v) >= 1000000
        return name, addr, flags
    except Exception as e:
        return "", "", dict(source=status(e))


def run():
    d, g = inventory("NV")
    ids = set()
    for k in g:
        if not k.startswith("NV|Elko|"):
            continue
        ids.add(k.split("|")[-1])
        for r in read(lots.stem("NV", k[3:]))["neighbours"]:
            if r["county"] == "Elko" and r["parcel"] and r["parcel"].isdigit():
                ids.add(r["parcel"])
    print(len(ids), flush=True)
    with ThreadPoolExecutor(4) as pool:
        values = dict(zip(sorted(ids), pool.map(elko, sorted(ids))))
    names = us72.operating()
    operators = {norm(a) for a in names}
    irs = list(
        csv.DictReader(
            io.StringIO(
                edges.get("https://www.irs.gov/pub/irs-soi/eo_nv.csv").content.decode(
                    "latin1"
                )
            )
        )
    )
    result = {}
    for i, (name, addr, v) in values.items():
        if name:
            v["same"] = [j for j, (a, b, _) in values.items() if a == name and i != j]
            v["irs"] = sorted(
                {
                    us72.category(r, names)
                    for r in irs
                    if norm(r["NAME"]) == name
                    or (
                        addr
                        and addr
                        == norm(
                            "".join(r[k] for k in ["STREET", "CITY", "STATE", "ZIP"])
                        )
                    )
                }
            )
            v["operator_signal"] |= name in operators
        result[i] = v
    print(Counter(r["source"] for r in result.values()))
    write(W / "identity", result)


if __name__ == "__main__":
    run()
