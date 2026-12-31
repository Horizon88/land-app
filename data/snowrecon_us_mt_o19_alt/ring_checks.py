"""Rule 10 equality tests run in memory. Only match classes leave #483."""

import json
from ring import WORK, six, shapes, read, t, sh
from collect import flags, guarded, patch, requests
import affiliation as af
import snowrecon_broadwater5 as b
from functools import lru_cache


def main():
    g = shapes()
    t.save(WORK / "geo", {i: sh.geometry.mapping(p) for i, p in g.items()})
    with patch.object(b, "W", WORK), patch.object(
        b.mt, "metered", guarded
    ), patch.object(
        sh, "from_geojson", lambda raw: sh.force_2d(sh.geometry.shape(json.loads(raw)))
    ):
        b.land()
    print("land checked", flush=True)
    with patch.object(
        af, "sites", {af.TRIO: six[:3], "rest": six[3:], "control": af.PICKS}
    ), patch.object(af, "D", WORK):
        af.run()
    raw = read(WORK / "ring")
    ref = read(WORK / "match.json")
    cohort = lru_cache(None)(flags.cohort)
    for i in six:
        v = raw[i]
        footprint = flags.footprints(v["geometry"])
        bench = cohort("MT", "MT", v["kind"], v["county"])["median_per_ha"]
        result = ref["lots"][i]
        result.update(
            footprint_m2=footprint,
            built=bool(footprint or v["building"]),
            subdivision=v["subdivision"],
            survey=v["survey"],
            **flags.valuation(v["value"], v["acres"], bench, v["building"])
        )
    t.save(WORK / "checks", ref)


if __name__ == "__main__":
    with patch.object(requests, "get", guarded):
        main()
