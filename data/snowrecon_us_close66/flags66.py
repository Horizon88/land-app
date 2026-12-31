"""Building and value warnings. Discard subdivisions, personal fields and values."""

from collect66 import *
from statistics import median
import snowrecon_lot_flags as lf


def flags(r):
    mt = r in MT
    url, key, _, cls, val, ac, extra = lf.sources("MT" if mt else "UT", UT.get(r))
    ids = list(read(WORK / f"{r}.blocks"))
    attrs = [key, cls, val, ac] + extra + ([] if mt else ["HOUSE_CNT", "SUBDIV_NAME"])
    data = request(
        url,
        f="json",
        where=key + " IN (" + ",".join(map(repr, ids)) + ")",
        outFields=",".join(attrs),
        returnGeometry="false",
    )
    rows = defaultdict(list)
    for f in data["features"]:
        v = f["attributes"]
        rows[v[key]].append(v)
    cohort = [lf.per_ha(v[val], v[ac]) for group in rows.values() for v in group]
    positive = [x for x in cohort if x and x > 0]
    baseline = median(positive) if len(positive) >= 3 else None
    result = {}
    for i in ids:
        group = rows[i]
        if len(group) != 1:
            result[i] = dict(status="unknown", records=len(group))
            continue
        v = group[0]
        subdivision = (v.get("SUBDIV_NAME") or "").upper()
        value = lf.valuation(v[val], v[ac], baseline, v.get("TotalBuildingValue"))
        result[i] = dict(
            status="checked",
            built_flag=any(
                float(v.get(k) or 0) > 0
                for k in ["TotalBuildingValue", "HOUSE_CNT", "BLDG_SQFT"]
            )
            or v[cls] == "Improved Property",
            high_value=value["high_assessed_value"],
            triggers=value["triggers"],
            density_ratio=value["ratio"],
            subdivision=bool(subdivision) if not mt else None,
            subdivision_flag=bool(
                re.search(
                    "SKI|RESORT|CLUB|DEER VALLEY|MAYFLOWER|SUNDANCE|PARK CITY|WASATCH PEAKS",
                    subdivision,
                )
            ),
        )
    return result


if __name__ == "__main__":
    out = {}
    for r in MT + list(UT):
        try:
            result = flags(r)
            print(
                r,
                [i for i, v in result.items() if v.get("subdivision_flag")],
                flush=True,
            )
            out[str(r)] = result
        except Exception as ex:
            raise RuntimeError(
                f"rank {r} flags pending_retry ({type(ex).__name__})"
            ) from None
    save(D / "flags.json", out)
