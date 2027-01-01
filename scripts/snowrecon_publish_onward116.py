"""Offline publication of the 12 native replays and the separate road-record check."""

import shutil
from snowrecon_onward116 import B, D, P, W, read, save, patch, base, sys
from snowrecon_publish_block115 import release, table, classify
from snowrecon_replay116 import verify, remaining


def close():
    assert W == base.meter.ROOT / ".west/o19_116" and not W.is_symlink()
    assert all((D / f"high-{n}.json").exists() for n in range(13, 25))
    with patch.object(release, "D", D):
        release.logs()
    total = sum(x["reserved"] for x in read(D / "requests.json").values()) + sum(
        int(p.read_text()) for p in W.rglob("bytes")
    )
    before = shutil.disk_usage(W).free
    assert total <= 2**29 and before >= 6 * 2**30
    shutil.rmtree(W)
    save(
        D / "disk.json",
        dict(
            metered=total,
            limit=2**29,
            before=before,
            after=shutil.disk_usage(D).free,
            removed=not W.exists(),
        ),
    )


def measured():
    verify()
    grid = read(D / "basin/native.json")[0]
    rows = []
    for i, v in enumerate(remaining()[:12], 13):
        stop = read(D / f"stop-{i}.json")
        route = read(D / f"route-{i}.json")
        high = read(D / f"high-{i}.json")
        assert stop["lots"] == v["lots"] and stop["fit"] == v["fit"]
        margin = stop["best"]["start_m"] - stop["fit"]["floor_m"]
        assert margin >= 0 and stop["best"] == stop["longest"]
        label = classify(grid, stop, route, high)
        rows.append(
            dict(
                replay=i,
                lots=v["lots"],
                estimate=dict(days=v["screen_days"], vertical_m=v["vertical_m"]),
                native=stop["terrain"],
                floor_m=stop["fit"]["floor_m"],
                margin_m=margin,
                exposure_m2=route["exposure"]["area_m2"],
                label=label,
                travel=stop["travel"],
            )
        )
    return rows


def chain():
    county = read(D / "county.json")
    federal = read(D / "federal.json")
    assert not federal["usfs"]["available"] and not federal["mvum"]["available"]
    walk = read(B / "walk.json")
    road = read(P / "approach/roads.json")["segments"]
    answer = []
    for i, seg in enumerate(road, 1):
        parts = walk[i]["parts"]
        classes = {
            k: sum(x["length_m"] for x in parts if x["status"] == k)
            for k in sorted(set(x["status"] for x in parts))
        }
        layers = {
            key: {k: v[i] for k, v in item["coverage"].items() if v[i] > 0}
            for key, item in county.items()
        }
        assert abs(sum(classes.values()) - seg["length_m"]) < 1e-6
        # No verified dedication or designated forest route. Negative search on
        # exclusively other ownership does not establish that passage is barred.
        outcome = (
            "private_no_record_found" if set(classes) == {"other_owner"} else "unknown"
        )
        answer.append(
            dict(
                segment=i,
                mtfcc=seg["class"],
                length_m=seg["length_m"],
                cadastral_m=classes,
                public_map_m=layers["public"],
                inventory_within_15m=layers["inventory"],
                maintenance_within_15m=layers["maintenance"],
                mlrs_m=federal["row"]["intersection_m"][i],
                forest_designation="unknown",
                road_record=outcome,
                winter=seg["winter"],
            )
        )
    return answer


def publish():
    rows = measured()
    segments = chain()
    save(D / "measured.json", rows)
    save(D / "segments.json", segments)

    def values(x):
        return " · ".join(f"{k} {v}" for k, v in x.items()) or "none"

    links = "o19/block/onward/"
    return [
        "## Can a vehicle reach the return?",
        "Public passage is unknown. On X2 and X3 the [Montana public-land layer](o19/block/onward/county.json) maps 177.4670637777222 m of Forest Service land along the 177.47948354008807 m public part. The remaining 0.01241976236588016 m is a boundary discrepancy. Neither parcel has a verified designation for this crossing.",
        "On National Forest System land, [36 CFR 212.51](https://www.law.cornell.edu/cfr/text/36/212.51) and [261.13](https://www.law.cornell.edu/cfr/text/36/261.13) govern motor routes. For a snowcat, [212.81](https://www.law.cornell.edu/cfr/text/36/212.81) covers over-snow designation by area, vehicle class and season where appropriate. Under [261.14](https://www.law.cornell.edu/cfr/text/36/261.14), once designations appear on an over-snow vehicle use map, use must follow them unless exempt. No applicable exemption, local over-snow designation or separate authorization was verified.",
        "## Road records beyond the connector",
        "The [seven segments](o19/block/onward/segments.json) follow the actual endpoint. Owner classes are from the [100 crossing intervals](o19/block/walk.json). County inventory and maintenance lengths measure proximity within 15 m. They overlap at junctions and cannot be added. The private_no_record_found label means other ownership throughout with no verified public record in the checked sources. It does not prove a closure.",
        table(
            [
                "TIGER segment / m",
                "Cadastral m",
                "County inventory m",
                "Road record / winter",
            ],
            [
                [
                    f"{s['segment']} · {s['mtfcc']} · {s['length_m']}",
                    values(s["cadastral_m"]),
                    values(s["inventory_within_15m"]),
                    s["road_record"] + " / " + s["winter"],
                ]
                for s in segments
            ],
        ),
        "The [county layers](o19/block/onward/county.json) show county road and maintenance proximity along 9401.373131014558 m of segment 6. The segment also approaches non-county roads. Segment 7 lies near a state highway and has published winter service for 14.329422773943365 m. The [MDT road log](o19/block/onward/route-log.json) shows state-maintained secondary routes nearby, with 0 m of exact centreline overlap. The precise road of record remains unknown. Neither service nor passage extends back through the chain.",
        "The [MDT map pages](o19/block/onward/sources.json) and [county directory checks](o19/block/onward/inventory.json) produced no usable county system PDF. The [map catalogue](o19/block/onward/atlas.json) identified GIS layers but no county road PDF or local over-snow map. [Federal checks](o19/block/onward/federal.json) on 1 January 2027 timed out for EDW at 14:00:26 and 14:00:46 UTC and MVUM at 14:01:06 and 14:01:26 UTC. Forest road and motor use status remain unknown throughout. MLRS right-of-way intersection was 0 m on each segment. Denied map indexes were left closed.",
        "## Twelve additional native layouts",
        "We ranked the previous 58 estimates by capacity, then vertical, then fewer lots and lot code for ties. The [native grid](o19/block/onward/basin/native.json) matches the earlier grid in four centre checks. Each [independent fit](o19/block/onward/basin/fits.json) gives a floor of 1907.3879356581638 m and a start margin of +90.30957410746123 m. No discretion was used. The [46 queued layouts](o19/block/onward/queue.json) at that point included ties at the cutoff. Seven subsequently received native checks in the final round.",
        table(
            [
                "Lots",
                "Screen days / vertical m",
                "Measured days / vertical m",
                "Return / road m",
                "Above 35° % / longest m",
            ],
            [
                [
                    f"[{' + '.join(x['lots'])}]({links}stop-{x['replay']}.json)",
                    f"{x['estimate']['days']} / {x['estimate']['vertical_m']}",
                    f"[{x['native']['days']} / {x['native']['vertical_m']}]({links}high-{x['replay']}.json)",
                    f"[{x['native']['return_m']} / {x['native']['road_m']}]({links}route-{x['replay']}.json)",
                    f"{x['native']['steep_pct']} / {x['native']['sustained_m']}",
                ]
                for x in rows
            ],
        ),
        "The [twelve measurements and travel distances](o19/block/onward/measured.json) retain the same return, mapped gap and 184 m² exposure. All require steep review. The summit and return tracks avoid sustained slopes above 35°. These are terrain comparisons only. The five-lot legal and resort checks cannot clear added parcels.",
        "## Remaining checks · 1 January 2027",
        "The [Stevensville and Florence recheck](o19/block/onward/rules.json) returned two readable pages with no exact parcel tokens or visible price markers. Sale status remains unknown. [Patent evidence](o19/block/patents.json) does not establish deed limits. The [permit data](o19/block/permit.json) do not cover this location, so local boundary distance and indirect resort control remain unknown. The [184 m² avalanche screen](o19/block/hazard.json) leaves stability and runout unresolved.",
        "[Methods](o19/block/onward/README.md) · [Source log](o19/block/onward/requests.json) · [Disk and meter](o19/block/onward/disk.json)",
    ]
