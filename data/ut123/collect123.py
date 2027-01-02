from lane123 import *
from rank121 import near
from forest117 import cached
import re


def services(c):
    items = requests.get(
        "https://www.arcgis.com/sharing/rest/search",
        params=dict(
            q=f'"{c}" AND (parcel OR parcels OR cadastral) AND type:"Feature Service" AND Utah',
            num=100,
            f="json",
        ),
    ).json()["results"]
    for a in items:
        u = a.get("url") or ""
        if "99lidPhWCzftIe9K" in u or not re.search(
            "parcel|cadastr", u + a["title"], re.I
        ):
            continue
        if c.lower().replace(" ", "") in (
            u + a["title"] + str(a.get("snippet"))
        ).lower().replace(" ", ""):
            print(c, u, flush=True)


if __name__ == "__main__":
    with live():
        for c in counties:
            try:
                services(c)
            except Exception as e:
                print(c, type(e).__name__)
        for c in counties:
            bank = cached(c)
            if bank:
                f.grid.dump(m.W / (c + ".gz"), {k: v.wkb_hex for k, v in bank.items()})
            else:
                f.collect(c)
        inv.inventory()
        a = m.load("inventory")
        for r in a:
            near(r)
        m.save("inventory", a)
        print(f.Counter((r["county"], r.get("fit_status")) for r in a))
