"""Keep land and building evidence independent of the terrain outcome."""

EXCLUDED = "not a lead: resort or club land"


def classify(records, *, principal=False, agent=False, address=False):
    if any(v.get("entity") or v.get("mail") for v in records):
        return EXCLUDED
    if principal or (agent and address):
        return "indirect control review"
    return "unresolved"


def record(land, building, terrain):
    row = dict(land=land, building=building, candidate=False)
    if land == EXCLUDED:
        return row
    row["terrain"] = terrain()
    return row


def building(row):
    county = bool(row["county_value"] or row["county_sqft"] or row["county_count"])
    lir = bool(int(row["houses"] or 0) or row["lir_sqft"])
    ms = row.get("ms_m2")
    if county != lir or ms is None or bool(ms) != lir:
        return "conflicting"
    return "present" if lir else "none"


def block(entities):
    if not entities or not all(entities):
        return "ownership_unverified"
    return "same_owner" if len(set(entities)) == 1 else "multi_owner_assemblage"
