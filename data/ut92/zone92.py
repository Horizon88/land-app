from ruby92 import *
from bs4 import BeautifulSoup
from snowrecon_lot_flags import valuation


def run():
    s = BeautifulSoup(
        edges.get(
            "https://elko-search.gsacorp.io/parcel/" + key.split("|")[-1].zfill(9)
        ).content,
        "html.parser",
    )
    zones = []
    for th in s.select("th"):
        if th.get_text(strip=True) == "Zone":
            table = th.find_parent("table")
            col = th.parent.find_all("th").index(th)
            for tr in table.select("tbody tr"):
                values = tr.find_all("td")
                if len(values) > col:
                    code = values[col].get_text(strip=True)
                    if re.fullmatch("[A-Z0-9 .()/\u002d]{1,25}", code):
                        zones.append(code)

    def amt(label):
        for tr in s.select("table.grid-transposed tbody tr"):
            if tr.select_one("th").get_text(strip=True) == label:
                v = (
                    tr.select("td")[1]
                    .get_text(strip=True)
                    .replace(",", "")
                    .replace("$", "")
                )
                if re.fullmatch("[0-9.]+", v):
                    return float(v)

    flags = valuation(
        amt("Net Assessed Value"),
        lot["area_m2"] / 4046.8564224,
        None,
        amt("Total Building Value"),
    )
    fields = {}
    for c in ["Cache", "Weber"]:
        data = edges.get(SOURCE.format(c + "_LIR"), params={"f": "json"}).json()
        fields[c] = any(re.search("MAIL|OWN|ADDR", x["name"]) for x in data["fields"])
    write(
        W / "zone",
        dict(
            zones=sorted(set(zones)),
            triggers=flags["triggers"],
            density="unknown",
            lir_contact_fields=fields,
        ),
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
