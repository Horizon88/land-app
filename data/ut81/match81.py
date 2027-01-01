"""Compare normalized identities without accepting partial or missing fields."""


def match(a, refs):
    return dict(
        entity=bool(a[0] and any(a[0] == v[0] for v in refs)),
        full_tuple=bool(a[1] and any(a[1] == v[1] for v in refs)),
    )


BLOCKED = "not a lead: resort or club land"
REASON = "Entity and full mailing tuple match two other parcels crossed by mapped operating Powder Mountain runs."


def ruling(same_identity, overlaps):
    # overlap81 clips runs only after both identity fields match the same parcel.
    if same_identity and any(
        not r["block_member"] and r["runs"]["length_m"] > 0 for r in overlaps
    ):
        return BLOCKED
    return "unresolved"


def apply_ruling(cache, affiliation, overlaps):
    lots = {}
    for key, row in affiliation["lots"].items():
        hit = row["matches"].get("Powder Mountain Ski Resort", {})
        lots[key] = ruling(hit.get("entity") and hit.get("full_tuple"), overlaps)
    assert lots and set(lots.values()) == {BLOCKED}
    assert all(set(k.split("+")) <= lots.keys() for k in cache["groups"])
    cache.update(
        rule10=lots[cache["id"]],
        status=BLOCKED,
        reason=REASON,
        lots=lots,
        groups=dict.fromkeys(cache["groups"], BLOCKED),
    )
