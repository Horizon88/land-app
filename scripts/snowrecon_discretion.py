"""One observed terrain miss, never a pass. Keep every underlying gate intact."""

from decimal import Decimal


def decide(row, cfg):
    gates = row["gates"]
    failed = {key for key, ok in gates.items() if ok is False}
    unknown = {key for key, ok in gates.items() if ok is None}
    if unknown and unknown != {"floor", "capacity"}:
        return "fail", sorted(unknown)[0], None
    if not failed:
        return ("unverified", "floor", None) if unknown else ("pass", None, None)
    if (
        failed == {"capacity"}
        and not unknown
        and row["active_capacity_days"] >= cfg["capacity_target_days"] * cfg["near_capacity_ratio"]
    ):
        return "near", "capacity", None
    limits = {
        "intermediate": ("return", "return_15_25_m", "minimum_return_m"),
        "vertical": ("relief", "drop", "minimum_vertical_m"),
    }
    for key, (label, field, cutoff) in limits.items():
        if key not in failed:
            continue
        value = row[field]
        threshold = cfg[cutoff]
        if len(failed) == 1 and value is not None and 0 < threshold - value <= cfg["discretion_margin_m"]:
            shortfall = str(Decimal(str(threshold)) - Decimal(str(value)))
            evidence = dict(measured_m=value, threshold_m=threshold, shortfall_m=shortfall)
            if unknown:
                return "unverified", label, evidence
            if gates["floor"] is True and gates["capacity"] is True:
                return "discretion", label, evidence
        return "fail", label, None
    return "fail", sorted(failed)[0], None
