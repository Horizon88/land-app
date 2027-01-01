"""Map coordinates and audit closure for the rank 96 follow-up."""

import shutil, sys
from snowrecon_reach109 import prior, D, W, site, save, read, f, base, patch
import snowrecon_release104 as release


def build():
    x, _, _, y = site["native"]["bounds"]
    project = f.n.w.projector(-111)[0]

    def line(coords):
        return [
            [round(e - x, 2), round(y - n, 2)] for e, n in (project(*p) for p in coords)
        ]

    m = read(prior / "map.json")
    short = read(D / "short.json")
    m["short"] = {k: line(row["polyline"]) for k, row in short.items()}
    m["alternatives"] = {
        k: line(row["polyline"]) for k, row in read(D / "variants.json").items()
    }
    m["south"] = line(read(D / "south.json")["segments"][0]["line"])
    m["stops"] = [
        line([r["bottom"]])[0] for r in read(D / "stops.json") if r["eligible"]
    ]
    save(D / "map.json", m)
    save(
        D / "status.json",
        dict(
            result="steep terrain review",
            claim=False,
            promote=False,
            private_connection="unresolved",
            avalanche="unresolved",
            ten="unresolved",
            manual=["MT SOS indirect control and development affiliates"],
            recorded_class="unknown",
            access_rights="unresolved",
            winter="unresolved",
            sale="unknown",
            deed_limits="unresolved",
            easement_terms="unresolved",
        ),
    )


def clean():
    assert W == base.meter.ROOT / ".west/reach109" and not W.is_symlink()
    with patch.object(release, "D", D):
        release.logs()
    budget = sum(v["reserved"] for v in read(D / "requests.json").values())
    # Include the legacy TNM discovery reservation when present. Future runs
    # use the saved catalogue directly with matching job and window labels.
    extra = int((W / "native" / "bytes").read_text())
    assert budget + extra < 2**30
    before = shutil.disk_usage(W).free
    shutil.rmtree(W)
    save(
        D / "disk.json",
        dict(
            before=before,
            after=shutil.disk_usage(D).free,
            removed=not W.exists(),
            metered=budget,
            additional_metadata_reserved=extra,
        ),
    )


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
