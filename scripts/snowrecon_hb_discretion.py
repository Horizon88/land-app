"""Edmund's single-cutoff exception. Never change the underlying gate verdict."""
from decimal import Decimal
import json

if __package__:
    from . import snowrecon_inputs as inputs
else:
    import snowrecon_inputs as inputs

CONFIG = "scripts/snowrecon_us_gates.json"
MARGIN = json.loads((inputs.ROOT / CONFIG).read_bytes())["discretion_margin_m"]


def review(metrics, *, floor, other_gates):
    """Use the recorded decimals directly, without tolerance or display rounding.

    metrics contains only applicable vertical, relief and return gates. None
    means missing evidence. A normal pass is outside this additional tier.
    """
    misses = []
    incomplete = False
    for label, (value, cutoff) in metrics.items():
        if value is None:
            incomplete = True
            continue
        measured, minimum = Decimal(str(value)), Decimal(str(cutoff))
        if not measured.is_finite() or not minimum.is_finite():
            raise ValueError("invalid measurement")
        if measured < minimum:
            misses.append(dict(metric=label, measured_m=str(measured), cutoff_m=str(minimum),
                               shortfall_m=str(minimum-measured)))
    if not misses:
        return None
    if len(misses) != 1 or Decimal(misses[0]["shortfall_m"]) > MARGIN or other_gates is False or floor == "fail":
        tier = "fail"
    elif incomplete or other_gates is not True or floor != "pass":
        tier = "unverified"
    else:
        tier = "discretion"
    return dict(tier=tier, misses=misses)


def terrain(row):
    metrics = {"Relief": (row.get("relief_1a"), inputs.RETURN_MIN)}
    if row.get("return_mode") == "graded":
        for step in (3, 5):
            metrics[f"Graded return ({step} m)"] = (row.get(f"graded_{step}m"), inputs.RETURN_MIN)
    else:
        stats = row.get("return_msr") or row
        metrics["Return median"] = (stats.get("median"), inputs.RETURN_MIN)
        metrics["Return p25"] = (stats.get("p25"), inputs.RETURN_P25_MIN)
    return metrics


def hokkaido(report):
    """Review whole assemblies. Parent corridors and coarse screen summaries
    are not audited HB sites. Retain reserved-ID exclusions for transparency.
    """
    batch = inputs.cached_payload(inputs.BATCH)
    audit = inputs.load_audit()
    snow = inputs.snow_labels()
    rows = []

    def add(pid, name, metrics, floor, gates, stop):
        result = review(metrics, floor=floor, other_gates=gates)
        if result and any(Decimal(m["shortfall_m"]) <= MARGIN for m in result["misses"]):
            rows.append(dict(id=pid, municipality=name, floor=floor or "unverified",
                             stop=None if result["tier"] == "discretion" else stop, **result))

    for pid, r in batch["plots"].items():
        # Require independent clearance of every non-terrain gate, including
        # audit and both live and current snow. Do not waive a lane restriction.
        msr = r.get("steep_msr") or {}
        clear = (r.get("terrain_basis") == "dem1a" and r.get("coverage_ratio") == 1
                 and msr.get("median", inputs.STEEP_LIMIT) < inputs.STEEP_LIMIT
                 and r.get("lane") is None and r.get("handoff_lane") is None
                 and r.get("base_clear", True) is True and r.get("floor") == "pass"
                 and r.get("cat") is True and r.get("tbar") is True and r.get("road_m", 1001) <= 1000
                 and r.get("land_use") in ("none", "notice") and r.get("permit") in ("standard", "light")
                 and audit.get(pid, {}).get("status") in inputs.PASSING)
        metrics = terrain(r)
        metrics["Vertical"] = (r.get("vertical_m"), inputs.RETURN_MIN)
        add(pid, r["municipality"], metrics, snow.get(pid, {}).get("verdict"), clear,
            "Multiple cutoffs" if sum(v is not None and v < t for v,t in metrics.values()) > 1
            else "Other gates not cleared")

    for r in batch["near_misses"]:
        if not r.get("reserved_id"):
            continue
        # Registry exclusions have no audited current base. A historic snow
        # pass or a passing search mesh cannot certify their actual base cell.
        metrics = {f"Return ({step} m grid)": (r.get(f"lidar_return_{step}m"), inputs.RETURN_MIN)
                   for step in (5, 10)}
        add(r["reserved_id"], r["municipality"], metrics, None,
            False if r["failed"] == "active_resort" else None,
            "Active resort overlap" if r["failed"] == "active_resort" else "Registry check unresolved")

    for group in report["groups"].values():
        for name, town in group["towns"].items():
            for r in town["trials"]:
                if r["stage"] == "component" or "dem1a_sha256" not in r:
                    continue
                # Gate-stop records lack a completed audit. Never promote a
                # truncated pipeline, a shared lot, or a preview switch.
                add(r["outline"], name, terrain(r), r.get("floor_v1"), None, r["gate"])
    return dict(discretion_margin_m=MARGIN, rows=rows)
