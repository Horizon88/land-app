"""Produce the scoped evidence packet without parcel identities from the control set."""

from refs101 import *
from summary76 import meter
import shutil


def table(rows):
    lines = [
        "# Summit · remaining reference observations",
        "",
        "Ordinals refer to observations within each area. No serials are exported. Complete requires both entity and full mailing comparison.",
        "",
        "Area | Observation | Date | Hosts | Entity check | Mailing | Result",
        "---|---:|---|---|---|---|---",
    ]
    for a in rows:
        entity = (
            "match" if a["entity"] else "no match" if a["available"] else "unavailable"
        )
        lines.append(
            " | ".join(
                map(
                    str,
                    [
                        a["area"],
                        a["observation"],
                        a["date"],
                        ", ".join(a["hosts"]),
                        entity,
                        "unavailable",
                        a["status"] + " · " + a["reason"],
                    ],
                )
            )
        )
    return "\n".join(lines) + "\n"


def publish():
    rows = read(D / "comparisons.json")
    ctrl = read(D / "control.json")
    supplement = read(D / "supplement.json")
    prior = read("data/ut100/review.json")
    pair = prior["options"]["UT|Summit|CD-728+CD-729"]
    status = outcome(
        rows + supplement,
        direct=ctrl["signal"] or any(v["built_out"] for v in ctrl["lots"].values()),
    )
    assert status == "unresolved"
    out = dict(
        checked=date.today().isoformat(),
        status=status,
        candidate=False,
        claims=[],
        pages=read(W / "pages"),
        minutes=read(W / "minutes"),
        excluded=prior["excluded"],
        prior="6e11ee31858b6ad75c585cb4ab2eb5ee82991133",
        pair=pair,
        flags={k: prior["lots"][k]["flags"] for k in pair["parts"]},
    )
    safe(out)
    write(D / "review.json", out)
    (D / "comparisons.md").write_text(table(rows))
    logs = {k: (W / k).read_text().split() for k in ("root", "before", "df")}
    stats = meter(W)
    assert (
        all(len(a) == stats["checks"] for a in logs.values())
        and min(map(int, logs["before"])) >= 6 * 2**20
        and stats["acquired_bytes"] < 2**30
    )
    write(D / "disk.json", dict(**logs, **stats))
    print(stats)
    if (
        not (W / "ut101-scratch").is_file()
        or W.is_symlink()
        or W.resolve().parent != Path.cwd() / ".west"
    ):
        raise RuntimeError("Wrong scratch")
    shutil.rmtree(W)


if __name__ == "__main__":
    publish()
