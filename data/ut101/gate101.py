"""An incomplete comparison or a map gap cannot clear affiliation."""


def outcome(rows, plat=False, linked=False, agent=False, direct=False):
    if direct or (plat and linked) or any(a["entity"] or a["mail"] for a in rows):
        return "not a lead: resort or club land"
    return "unresolved"
