"""Read-only helpers shared by R2 scenario dossiers. Never write to a live deck."""

import json
import snowrecon_us_gates as us
from snowrecon_ladder_validation import leave_out

BADGE = "R2 shadow — not adopted — not a pass"
UNITS = dict(
    lat="degrees north",
    lon="degrees east",
    polyline="WGS84 longitude, latitude",
    acres="ac",
    suffix_m="metres",
    km="kilometres",
    round_trip_m_per_km="vertical metres per round trip km",
    pct_35p="percent of terrain samples",
    grade_pct="percent net descent",
    years="winter end years",
    n="stations",
    r2="coefficient of determination",
    interval="days",
    view_rays="clear rays out of 16",
    laps_per_day="laps per day",
    days_without_refill="days",
    road_classes="TIGER MTFCC",
)


def shadow_numbers(value):
    """Attach scope to every nested record, including station and route records."""
    if isinstance(value, dict):
        return dict({k: shadow_numbers(v) for k, v in value.items()}, shadow_only=True)
    if isinstance(value, (list, tuple)):
        return [shadow_numbers(v) for v in value]
    return value


def snow(lat, lon, state, crest, expected):
    ladder = us.station_ladder(lat, lon, state, crest)
    for name, f in ladder.items():
        if any(f[k] != expected[name][k] for k in ("floor_m", "se_m", "r2", "n")):
            raise ValueError("station fit differs from source " + name)
    f = ladder["R0"]
    reasons = []
    if f["n"] < 6:
        reasons.append("fewer than 6 stations")
    if f["r2"] is None or f["r2"] < 0.4:
        reasons.append("r² below 0.4 or unavailable")
    if (us.sl.fit(f["stations"])["slope"] or 0) <= 0:
        reasons.append("no positive slope")
    stations = []
    for s in ladder["R2"]["stations"]:
        years = s["years"]
        stations.append(
            dict(
                id=s["id"],
                coop=not s["id"].endswith(":SNTL"),
                years=years,
                complete_seasons=len(years),
                period=[min(years), max(years)],
                elev_m=s["elev_m"],
            )
        )
    nearest = min(
        f["stations"], key=lambda s: us.sl.distance((lat, lon), us.inventory()[s["id"]][2]), default=None
    )
    storm = us.storm(nearest["id"]) if nearest else None
    return dict(
        fits=expected,
        r0_status="unverified" if reasons else "qualified",
        r0_reasons=reasons,
        stations=stations,
        leave_one_out=leave_out(ladder["R2"]["stations"]),
        nearest_r0_station=nearest["id"] if nearest else None,
        snwd_interval_days=storm["snwd"]["interval"] if storm and storm["snwd"] else None,
        wteq_diagnostic_interval_days=storm["wteq"]["interval"] if storm and storm["wteq"] else None,
    )


def dossier(
    state,
    n,
    *,
    parcels,
    snow,
    terrain,
    access,
    land,
    sources,
    verdict,
    binding_gate=None,
    profile="full",
    **extra,
):
    if verdict not in ("yes", "discretion", "no") or not parcels or not sources:
        raise ValueError("dossier schema")
    if verdict != "yes" and not binding_gate:
        raise ValueError("missing binding gate")
    return shadow_numbers(
        dict(
            id=f"{state}-{n}",
            state=state,
            profile=profile,
            diagnostic=True,
            badge=BADGE,
            parcels=parcels,
            snow=snow,
            terrain=terrain,
            access=access,
            land=land,
            sources=sources,
            units=UNITS,
            would_pass_if_R2=verdict,
            binding_gate=binding_gate,
            **extra,
        )
    )


def summarize(folder):
    """Count each installed state shard without changing another builder's rows."""
    result = {}
    for state in ("MT", "ID", "WA", "OR", "NV"):
        path = folder / (state.lower() + ".json")
        if not path.exists():
            continue
        counts = dict(yes=0, discretion=0, no=0)
        for row in json.loads(path.read_bytes())["rows"]:
            if row.get("superseded_by_r0"):
                continue
            if row.get("shadow_only") is not True or row["state"] != state:
                raise ValueError("shadow shard")
            counts[row["would_pass_if_R2"]] += 1
        result[state] = counts
    return result
