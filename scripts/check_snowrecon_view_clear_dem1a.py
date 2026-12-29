"""Reconcile Run 110 against Run 104, the five Run 100 windows and local pins."""

import re
from collections import Counter

import snowrecon_view_clear_dem1a as run
from check_snowrecon_cache_complete import view_check
from snowrecon_view_clear_dem1a import inputs, require, sh


def sha(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value)


def validate(d):
    prior = inputs.cached_payload(inputs.VIEW_FIRST)
    ash = inputs.cached_payload(inputs.ASHIBETSU)
    cohort = run.cohort(prior)
    source = {r["fingerprint"]: r for r in cohort}
    controls, windows = run.probes(cohort, ash)
    manifest = d["manifest"]
    probe = d["preflight"]
    require(
        probe["controls"] == controls and probe["windows"] == windows,
        "control selection",
    )
    require(
        len(manifest) <= d["limit"] <= 3500
        and not set(manifest).intersection(prior["native"]),
        "tile cap",
    )
    for key, h in manifest.items():
        require(run.KEY.fullmatch(key) and (sha(h) or h == "404"), "tile pin")
        path = run.view.native_path(key)
        if h != "404" and path.is_file() and path.stat().st_size:
            alt = run.CACHE / (h + ".png")
            require(
                run.view.digest(path) == h
                or (alt.is_file() and run.view.digest(alt) == h),
                "tile drift",
            )
    probes = set(controls + list(windows.values()))
    require(
        probes <= manifest.keys()
        and probe["codes"] == {k: 404 if manifest[k] == "404" else 200 for k in probes},
        "HTTP evidence",
    )
    require(all(probe["codes"][k] == 200 for k in controls), "controls")
    require(
        probe["ashibetsu"]
        == (
            "dem1a_available"
            if any(probe["codes"][k] == 200 for k in windows.values())
            else "no_dem1a_coverage"
        ),
        "Ashibetsu",
    )
    require(
        all(
            re.fullmatch(r"1[45]-[0-9]+-[0-9]+\.png", k) and (sha(v) or v == "missing")
            for k, v in d["coarse"].items()
        ),
        "ray manifest",
    )
    require(
        0 <= d["peak_bytes"] <= run.SCRATCH_LIMIT
        and 0 < d["cache_bytes"] <= len(manifest) * 1_000_000,
        "disk",
    )
    require(
        d["run109"] == dict(commit=run.RUN109, excluded=run.EXCLUDED)
        and len(set(run.EXCLUDED)) == 7,
        "Run 109 exclusions",
    )
    require(
        len(d["rows"]) == 10 and {r["fingerprint"] for r in d["rows"]} == source.keys(),
        "cohort",
    )
    footprints = {
        r["fingerprint"]: set(r["keys"]) - prior["native"].keys() - set(controls)
        for r in d["rows"]
    }
    require(
        run.schedule(cohort, footprints, d["limit"] - len(probes)) == d["order"],
        "priority",
    )
    charged = set(probes)
    normal = bounds = 0
    for r, step in zip(d["rows"], d["order"]):
        key = r["fingerprint"]
        orig = source[key]
        require(
            key == step["code"] and r["town"] == orig["town"] and sha(r["window_hash"]),
            "identity",
        )
        require(
            0 <= r["clipped_share"] <= 1 and set(r["keys"]) <= set(orig["keys"]), "halo"
        )
        if orig["ha"] <= 200:
            require(
                r["keys"] == orig["keys"]
                and r["clipped_share"] == 0
                and r["window_hash"] == key,
                "unexpected clipping",
            )
        require(
            sh.geometry.shape(r["outline"]).is_valid and not r["trims"], "survey only"
        )
        if len(charged | footprints[key]) <= d["limit"]:
            charged.update(footprints[key])
        missing = sorted(footprints[key] - charged)
        void = sorted(k for k in footprints[key] if manifest.get(k) == "404")
        require(missing == r["missing"] and void == r["no_data"], "missing keys")
        if missing or void:
            require(
                r["gate"] == ("no_dem1a_coverage" if void else "dem1a_pending"),
                "pending",
            )
            continue
        normal += 1
        require(sha(r["dem1a_sha256"]) and 0 < r["coverage_ratio"] <= 1, "surface")
        view_check(r["view"], set(prior["targets"]))
        if r["view"]["samples"]:
            require(
                sh.geometry.shape(r["outline"])
                .buffer(0.00003)
                .covers(sh.Point(r["view"]["point"][:2])),
                "observer",
            )
        if r["gate"] == "coverage":
            bounds += 1
            require(
                r["coverage_ratio"] < 1
                and r["bounds"]["patches"]
                and all(p["area_m2"] > 0 for p in r["bounds"]["patches"]),
                "void diagnostics",
            )
        else:
            require(
                r["gate"] == "return"
                and r["coverage_ratio"] == 1
                and not inputs.natural_pass(r)
                and min(r["graded_3m"] or 0, r["graded_5m"] or 0) < inputs.RETURN_MIN
                and r["median"]
                < inputs.RETURN_MIN - run.fringe.resume.discretion.MARGIN,
                "return gate",
            )
    require(
        normal == d["slots"] and bounds == d["bounds_slots"] and normal + bounds <= 80,
        "slots",
    )
    require(charged == manifest.keys(), "tile scope")
    require(
        not d["sites"]
        and (inputs.ROOT / inputs.VIEW_CLEAR_PACKET).read_text()
        == run.complete.packet([]),
        "no lookup rows",
    )
    print(
        "Run 110",
        len(d["rows"]),
        Counter(r["gate"] for r in d["rows"]),
        len(manifest),
        "keys",
        normal + bounds,
        "MSR slots",
        probe["ashibetsu"],
    )


if __name__ == "__main__":
    validate(inputs.cached_payload(inputs.VIEW_CLEAR))
