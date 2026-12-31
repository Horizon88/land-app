from joins72 import OUT, PAIRS, save, get
from snowrecon_lot_flags import valuation, cohort, sources
from unittest.mock import patch
import snowrecon_lot_flags as lf
from functools import lru_cache

cohort = lru_cache(None)(cohort)


def fetch(url, **kw):
    d = get(url, params=kw).json()
    assert "error" not in d
    return d


def run():
    out = {}
    with patch.object(lf, "get", fetch):
        for c, key in PAIRS.items():
            url, field, oid, cls, val, ac, extra = sources("UT", c)
            lots = key.split("|")[1].split("+")
            rows = lf.query(
                url,
                [field, cls, val, ac, *extra, "HOUSE_CNT"],
                field + " IN (" + ",".join(map(repr, lots)) + ")",
            )["features"]
            assert {r["attributes"][field] for r in rows} == set(lots)
            for f in rows:
                a = f["attributes"]
                print(c, a[cls], flush=True)
                benchmark = (
                    cohort("UT", c, a[cls], None)
                    if a[cls] and a[val] != None and a[val] < 1000000
                    else {}
                )
                r = valuation(a[val], a[ac], benchmark.get("median_per_ha"))
                out.setdefault(a[field], []).append(
                    dict(
                        tax_class=a[cls],
                        house_count=a["HOUSE_CNT"],
                        floor_area_positive=(a["BLDG_SQFT"] or 0) > 0,
                        high=r["high_assessed_value"],
                        triggers=r["triggers"],
                        ratio=r["ratio"],
                        comparable_count=benchmark.get("eligible"),
                    )
                )
                save(OUT / "value.json", out)


if __name__ == "__main__":
    run()
