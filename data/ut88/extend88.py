"""Run the #612 neighbour and operating-control checks on fresh anchors."""

from next88 import *
import ring85, screen85, lots85, native85, edge85


def extended():
    for mod in (ring85, lots85, screen85, native85, edge85):
        mod.W = W
        mod.inventory = inventory88
    ring85.prior = previous
    if not (W / "extras").exists():
        ring85.ring()
        if not (W / "extras").exists():
            write(W / "extras", {})
    # Do not retry the two previously walled assessors.
    with patch.object(
        dd,
        "SOURCES",
        {k: v for k, v in dd.SOURCES.items() if k not in ("Morgan", "Summit")},
    ):
        screen85.screen()


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guarded):
        extended()
