"""Compare normalized identities without accepting partial or missing fields."""


def match(a, refs):
    return dict(
        entity=bool(a[0] and any(a[0] == v[0] for v in refs)),
        full_tuple=bool(a[1] and any(a[1] == v[1] for v in refs)),
    )
