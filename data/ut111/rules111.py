def reach(parts, base=()):
    return (
        bool(parts)
        and any(p["status"] == "same_block" for p in parts)
        and all(
            p["status"] == "public"
            or (p["status"] == "same_block" and p.get("block") == "B1")
            for p in parts
        )
        and len(set(base) | {p["lot"] for p in parts if p["status"] == "same_block"})
        <= 5
    )


def classify(t, v):
    if not v or not v[0] or not t[0]:
        return "unknown"
    if t[0] != v[0]:
        return "other_owner"
    return "same_block" if all(t) and t == v else "unknown"


def verdict(target, ref):
    if not all(target) or not all(ref):
        return "unresolved"
    if target == ref:
        return "match"
    if target[0] == ref[0] or target[1] == ref[1]:
        return "unresolved"
    return "no_match"
