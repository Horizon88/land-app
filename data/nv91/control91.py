"""Compare with the screened operating-map contact in memory. No clearance inferred."""

from lots91 import *


def run():
    keys = sorted(
        {k for x in read(W / "chosen") for k in read(W / "layouts")[x]["parts"]}
    )
    refs = [k for k, g in read(W / "skigaps").items() if g == 0]
    assert refs

    def record(k):
        return identity78.elko(k.split("|")[-1])[:2]

    controls = list(map(record, refs))
    out = {}
    for k in keys:
        name, mail = record(k)
        assert name and mail and all(all(x) for x in controls)
        kind = (
            "entity"
            if re.search(
                "LLC|INCORPORATED|CORPORATION|ASSOCIATION|FOUNDATION|PARTNERSHIP|COMPANY|TRUST|INC$",
                name,
            )
            else "unknown"
        )
        out[k] = dict(
            kind=kind,
            reference_lots=refs,
            entity_match=any(name == n for n, _ in controls),
            mail_match=any(mail == m for _, m in controls),
        )
    write(W / "nvcontrol", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
