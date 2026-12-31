"""Join exact footprints only. No promotion from this audit."""

from geometry81 import *
from check_snowrecon_story import safe


def audit(k):
    return read(D / (k + ".json"))["data"]


def terrain(r):
    return dict(
        return_m=r["inputs"]["return_15_25_m"],
        vertical_m=r["gates"]["floor"]["value"],
        safe=r["safe"],
        steep_pct=r["steep_pct"],
        longest_m=r["longest_m"],
        exposure=r["exposure"]["avalanche_exposure"],
    )


def rows(fits):
    davis = read("data/gate74d/reported.json")["rows"]
    iron = read("docs/snowrecon_us/weber-capacity/UT-IRON-D-0316-0319-0000.json")[
        "layouts"
    ]
    replay = audit("replay")
    bounds = audit("boundary")
    results = {}
    for k, records in queue().items():
        c, key = k.split("|")
        ids = key.split("+")
        misses = [r["shortfall_m"] for r in records]
        info = fits.get(k)
        if c == "Davis":
            r = davis[k]
            assert not r["native_missing"]
            info = dict(fit=r["fit"], travel=r["getting_there_km"])
            data = terrain(r)
            ok = all(max(v.values()) <= 5 for a in r["lots"] for v in a.values())
        else:
            ok = all(bounds[c + "|" + i]["boundary_ok"] for i in ids)
            if c == "Iron":
                r = iron[key]
                assert not r["missing_cells"]
                data = dict(
                    return_m=r["return_m"],
                    vertical_m=r["vertical_m"],
                    safe={"cat": r["cat_clear"], "return": r["return_clear"]},
                    steep_pct=r["pct_35p"],
                    longest_m=r["steep_max_run_m"],
                    exposure=r["exposure"],
                )
            else:
                data = terrain(replay[k])
                flags = audit("weber")
                assert "230070012" not in flags["230070009"]["same"]
                assert not any(
                    flags[i]["record_match"] or flags[i]["unit_match"] for i in ids
                )
        assert 150 - data["return_m"] in misses
        basis = "multi_owner_assemblage" if c == "Weber" else "ownership_unverified"
        reason = (
            "Different records for 009 and 012. PAD-US width 1597.014448159588 m on 009. Mailing comparison incomplete."
            if c == "Weber"
            else "Assessor HTTP 403. Manual identity and affiliation review required."
        )
        results[k] = dict(
            **info,
            **data,
            records=records,
            range_m=[min(misses), max(misses)],
            source="USGS native 1 m",
            boundary_ok=ok,
            basis=basis,
            reason=reason,
            rule10="unresolved",
            rule7="Hold for ownership, title, easement, winter rights and sale verification",
            additions="No verified same-owner extension possible with this base",
            status="discretion with steep review"
        )
    return results


def publish():
    fits = read(W / "fits")
    prior = read("data/nv78/report.json")
    a = prior["cards"]["UT|Cache|" + ROOT]
    block = prior["cache_review"]
    f = fits["Cache|" + ROOT]
    assert a["fit"]["floor_m"] == f["fit"]["floor_m"]
    assert a["boundary_ok"] and all(
        t["matches"] for t in audit("affiliation")["lots"].values()
    )
    ce = ut63.label(read(W / "ce"), True)
    roads = read(W / "roads/16-014-0002.path")
    diligence = dict(
        record=audit("class"),
        title=read(W / "title"),
        patents=read(W / "patents"),
        deeds="not_available_public",
        recorder="https://www.cachecounty.gov/recorder/",
        estate_share=read(W / "minerals")["estate"]["share"],
        easements={
            k: v
            for k, v in ce.items()
            if k in ["easement_label", "percentage", "terms_verified"]
        },
        layers={
            k: dict(pct=v["pct"], url=v["url"]) for k, v in ce["checked_layers"].items()
        },
        chain=read(W / "access"),
        udot_m=sum(v["length_m"] for v in roads["segments"] if v["source"] == "UDOT"),
        county_plow_hits=[len(v["features"]) for v in read(W / "plow")],
        sales=read(W / "sale"),
        availability="unknown",
    )
    cache = dict(
        **f,
        **terrain(a["lidar"]),
        id=ROOT,
        source="USGS native 1 m",
        rule7=diligence,
        rule10="unresolved",
        reason="Exact entity and mailing match on two other parcels crossed by operating Powder Mountain runs. Verify affiliation and permit boundary.",
        status="Terrain clears · Rule 10 unresolved",
        ski_gap_m=a["ski_gap_m"],
        flags=audit("flags")[ROOT],
        groups={k: "pending terrain · Rule 10 hold" for k in block["groups"]}
    )
    report = dict(
        pin=prior["pin"],
        sha256=hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest(),
        meter=meter(W),
        discretion_candidates=[],
        raw_pass_candidates=[],
        others=rows(fits),
        east=audit("east"),
        cache=cache,
        excluded={
            "Powder Mountain neighbours": block["excluded"],
            "Weber #481/#496": [
                "230440010",
                "230120211",
                "230120138",
                "231280034",
                "231530001",
            ],
        },
    )
    safe(report)
    save("review", report)


if __name__ == "__main__":
    publish()
