"""Replay the Montana portion of the approved club screen."""

from scope62 import D, IDS, SWEET, PICKS, DAY, t, read
from screen60 import eo, parcel, match
from maps import fetch, index, measure, BUFFER_M


def run():
    fetch()
    stats, names, features = index()
    meta = {}
    ref = eo("MT", names, meta)
    prior = read(D.parent / "snowrecon_us_club60/checks.json")
    assert (
        meta["MT"]["selected"] == 218
        and meta["MT"]["sha256"] == prior["extracts"]["MT"]["sha256"]
    )
    out = dict(date=DAY, maps=stats, extract=meta["MT"], buffer_m=BUFFER_M, lots={})
    for batch in (SWEET, IDS[len(SWEET) :] + PICKS):
        shapes, owners = parcel("MT", batch)
        for k, m in measure(shapes, features).items():
            r = dict(state="MT", irs_eo=match(owners[k], ref), openskimap=m)
            assert r == prior["lots"][k], k
            out["lots"][k] = r
    t.save(D / "ranked.json", out)


if __name__ == "__main__":
    run()
