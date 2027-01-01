"""Additional checks for eligible county groups, retaining no identifying text."""

from snowrecon_remainder104 import (
    Counter,
    D,
    ThreadPoolExecutor,
    W,
    a,
    c,
    defaultdict,
    query,
    re,
    read,
    save,
    stage,
)
from snowrecon_west104 import WA, counties, source
from snowrecon_strip104 import load
from snowrecon_dd_west import classify


def classes():
    stage("classification")
    blocks = read(D / "west-blocks.json")
    ids = defaultdict(set)
    for v in blocks:
        if v["reason"] in ("eligible", "government class"):
            ids[v["corner"][:5]].update(v["members"])
    for file in (W / "cascade").glob("[45]*"):
        ids[file.name[:5]].update(load(file)[1])
    out = {}

    def one(pair):
        code, nums = pair
        url, pid, key, _ = source(code)
        meta = query("classification fields", url)
        oid = next(x["name"] for x in meta["fields"] if x["type"] == "esriFieldTypeOID")
        fields = {x["name"].upper(): x["name"] for x in meta["fields"]}
        key = fields[key.upper()]
        imp, total = (
            WA[counties()[code][0]][4:2:-1]
            if code.startswith("53")
            else {
                "41019": ("IMPRV_VALUE", "MARKET_VALUE"),
                "41039": ("total_real_market_value_impr", "total_real_market_value"),
                "41047": ("RMVIMP", "RMVTOTAL"),
                "41027": ("IMPROVE_VALUE", "TOTAL_RMV"),
                "41029": ("IMPRMV", None),
            }.get(code, (None, None))
        )
        imp, total = [fields.get((k or "").upper()) for k in (imp, total)]
        for chunk in a.chunks(sorted(nums), 300):
            v = query(
                "class comparison",
                url + "/query",
                "POST",
                objectIds=",".join(i.split("-")[1] for i in chunk),
                outFields=",".join(filter(None, [oid, key, imp, total])),
                returnGeometry="false",
            )
            for z in v["features"]:
                x = z["attributes"]
                label = x.get(key) or ""
                i = code + "-" + str(x[oid])
                kind = classify(label)
                if re.search(
                    r"\b(USA|U S A|UNITED STATES|USDA|NATIONAL FOREST|FOREST SERVICE|USFS|DEPT OF NATURAL|DEPARTMENT OF NATURAL|WASHINGTON STATE|STATE OF|STATE FORESTRY|COUNTY OF|CITY OF|PUBLIC UTILITY DISTRICT|WATER DISTRICT|BUREAU OF LAND|U S GOVERNMENT|US GOVERNMENT|BLM)\b",
                    c.comparable(label) or "",
                    re.I,
                ):
                    kind = "government"
                op = bool(
                    re.search(
                        r"\b(SKI|RESORT|COUNTRY CLUB|SKIING|SNOWBOARD)\b", label, re.I
                    )
                )
                value = float(x.get(imp) or 0)
                out[i] = dict(
                    recorded_class=kind,
                    operating_signal=op,
                    built=value > 0 if imp else None,
                    high_value=(
                        True
                        if value >= 500000 or float(x.get(total) or 0) >= 1000000
                        else False if total else None
                    ),
                )
            assert set(chunk) <= out.keys()

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, ids.items()))
    save(D / "west-classes.json", out)
    print(Counter(x["recorded_class"] for x in out.values()))
    print([(v["rank"], out[v["corner"]]) for v in blocks if "rank" in v])


if __name__ == "__main__":
    classes()
