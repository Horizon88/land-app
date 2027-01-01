EXCLUDED = "not a lead: resort or club land"


def built_out(plat, linked):
    return bool(plat and linked)


def verdict(d):
    for v in d["lots"].values():
        if v.get("signal") or v.get("irs") or built_out(v["plat"], v["plat_link"]):
            return EXCLUDED
    for a in d["references"].values():
        if any(any(x.values()) for x in a.get("hits", {}).values()) or any(
            x <= 5 for x in a.get("gap_m", {}).values()
        ):
            return EXCLUDED
    return "unresolved"


def same_entity(a, b):
    return bool(a[0] and a[0] == b[0])


def require_hold(refs):
    if verdict(refs) == EXCLUDED:
        raise ValueError(EXCLUDED)
    if not all(v["complete"] and v["same"] for v in refs["lots"].values()):
        raise ValueError("ownership_unverified")
