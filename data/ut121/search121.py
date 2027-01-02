import forest120 as f, inventory120 as inv, group120 as gr, dem120 as dem
from lane121 import m, meter, counties, read
from unittest.mock import patch
from contextlib import contextmanager
import sys


@contextmanager
def live():
    with meter.metered(), patch.object(f.edges, "get", f.fetch), patch.object(
        f.b, "fetch", f.fetch
    ), patch.object(f, "m", m), patch.object(dem, "m", m), patch.object(
        inv, "m", m
    ), patch.object(
        inv, "COUNTIES", counties
    ):
        yield


def backlog():
    a = read("data/ut94/review.json")["lots"]
    a = {k: v for k, v in a.items() if k.split("|")[1] in counties}
    old = {
        k: r["observations"]
        for k, r in read("data/ut110/population.json").items()
        if k.split("|")[1] in counties and r["bands"]
    }
    assert len(old) == 4 and all(
        any(o["return_m"] == 149.181396484375 for o in obs) for obs in old.values()
    )
    m.save(
        "backlog",
        dict(
            iron=old,
            contacts=sum(len(r["neighbours"]) for r in a.values()),
            prior={
                k: dict(
                    n=r["fit"]["n"],
                    status=(
                        "not a lead: resort or club land"
                        if "Beaver" in k
                        else "ownership_unverified"
                    ),
                    reason=(
                        "ut94 operating lift and runs"
                        if "Beaver" in k
                        else "ut94 weak fit at intake · see prior-ring and prior-blocks for updated comparison"
                    ),
                )
                for k, r in a.items()
            },
            checks="Iron cached native pairs and both trio extensions unchanged. Iron grouping unresolved. Sevier comparison follows in prior-ring.",
        ),
    )
    m.cleanup("backlog")


if __name__ == "__main__":
    with live():
        if "collect" in sys.argv:
            backlog()
            for c in counties:
                try:
                    f.collect(c)
                except Exception as ex:
                    print(c, type(ex).__name__, flush=True)
                    m.save(
                        c + "-gap",
                        dict(
                            status="missing_geometry",
                            error=type(ex).__name__,
                            **m.stamp()
                        ),
                    )
        if "backup" in sys.argv:
            m.save("Garfield-timeout", m.load("Garfield-extents"))
            batches = f.edges.batches
            with patch.object(
                f.edges, "batches", lambda lines, size: batches(lines, 450)
            ):
                f.collect("Garfield")
