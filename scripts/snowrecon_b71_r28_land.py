"""Reuse lane 24 Rule 10, permitted footprints and edges while road evidence accrues."""

from snowrecon_b71_r28_tiles import *
import snowrecon_b71_r24_land as prior


def screen():
    init()
    events = read(D / "requests")
    keys = {
        u: x["pin"]
        for u, x in events.items()
        if u.startswith("16/") and "pin" in x and n.road.features(u, 32654)
    }
    assert keys
    for k in reversed(TOWNS):
        if (D / ("land" + k)).exists():
            continue
        subprocess.run(["df", "-h", "."], check=True)
        f = D / ("whole" + k)
        if not f.exists():
            f.symlink_to(D24 / f.name)
        z = read(D24 / ("snow" + k))
        # Only topology is reused. Replace provisional distances with all witnesses at census.
        z["road"] = keys
        write(D / ("snow" + k), z)
        with patch.object(prior, "D24", D):
            prior.screen(k)


if __name__ == "__main__":
    screen()
