"""Build the phone note and exact ledgers from frozen measurements."""

from html import escape
import re, shutil, sys
from snowrecon_ravalli_blocks112 import D, W, read, save, patch, prior, chain_ids
from snowrecon_publish_mt111 import route, release, base


def clean():
    assert W == base.meter.ROOT / ".west/ravalli112" and not W.is_symlink()
    with patch.object(release, "D", D):
        release.logs()
    logs = read(D / "requests.json")
    total = sum(x["reserved"] for x in logs.values()) + sum(
        int(v.read_text()) for v in W.rglob("bytes")
    )
    assert total < 2**30
    before = shutil.disk_usage(W).free
    shutil.rmtree(W)
    save(
        D / "disk.json",
        dict(
            metered=total,
            before=before,
            after=shutil.disk_usage(D).free,
            removed=not W.exists(),
        ),
    )


def table(headers, rows):
    def line(values):
        return "|" + "|".join(map(str, values)) + "|"

    return "\n".join([line(headers), line(["---"] * len(headers)), *map(line, rows)])


def layouts(indices):
    rows = []
    for i in indices:
        path = D / f"stop-{i}.json"
        v = read(path)
        v["status"] = "joint_limits_met" if v["within"] else "no_joint_drop_and_road"
        save(path, v)
        t = v["terrain"]
        lots = " + ".join(v["lots"])
        rows.append(
            [
                f"[{i}](ravalli/stop-{i}.json) · {lots}",
                f"{t['return_m']} / {t['road_m']}",
                f"{t['vertical_m']} / {t['days']}",
            ]
        )
    return table(["Layout and lots", "Return / gap (m)", "Vertical (m) / days"], rows)


def render(block):
    def inline(s):
        return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', escape(s))

    if block.startswith("|"):
        lines = block.splitlines()

        def row(line, tag):
            return (
                "<tr>"
                + "".join(f"<{tag}>{inline(v)}</{tag}>" for v in line[1:-1].split("|"))
                + "</tr>"
            )

        return (
            "<table><thead>"
            + row(lines[0], "th")
            + "</thead><tbody>"
            + "".join(row(line, "td") for line in lines[2:])
            + "</tbody></table>"
        )
    tag = "h2" if block.startswith("##") else "h1" if block.startswith("#") else "p"
    return f"<{tag}>" + inline(block.lstrip("# ")) + f"</{tag}>"


def build():
    note = D.parent / "ravalli-163.md"
    # Refine the initial unknowns using the expanded Montana holder categories.
    summary = read(D / "easement.json")
    for row in summary["features"]:
        matches = [
            x
            for x in read(D / "extended.json")
            if abs(x["site_m2"] - row["area_m2"]) < 1e-5
        ]
        if len(matches) == 1:
            row["holder_class"] = matches[0]["holder_class"]
    save(D / "easement.json", summary)
    marker = "## Neighbour ledger"
    intro = note.read_text().split(marker)[0].strip()
    edges = read(D / "edges.json")
    table_rows = [
        [
            x["subject"],
            x["parcel"],
            str(x["shared_m"]) + " · " + x.get("block", x["status"]),
        ]
        for x in edges
        if x["shared_m"] > 0
    ]
    pieces = [
        intro,
        marker,
        "The [35 directed checks](ravalli/edges.json) include 27 positive edges. Eight contacts without a shared edge cannot connect. Internal edges appear in both directions. Two external neighbours differ on the full record. All other positive edges match Q6. The [original boundary](../mtqueue111/original.json) also shows contacts removed by trimming.",
        table(["Subject", "Neighbour", "Shared m · block"], table_rows),
        "The [per-source audit](ravalli/basin/upper-boundary.json) keeps overlaps within 5 m on both dimensions and trims larger portions only. On 29 the PAD-US width is 10.7351879589427 m and depth is 10.718752540052323 m. The SMA and state slivers meet both limits. Easements remain in each footprint.",
        "## Return and capacity ledger",
        "51 is the four-lot reference. Rows 101–108 add one adjoining lot each. Row 100 is the smaller loop. Rows 201–213 add each remaining Q6 lot to that loop, using 31 as a bridge where needed. Every path reaching 150 m still intersects the easement. No eligible endpoint improves on 359.27110475571095 m of mapped gap.",
        "Every row links to its own [footprint fit](ravalli/basin/fits.json), travel, steep share and exact stops on the [verified grid](ravalli/basin/native.json). Rows 104, 201 and 204–208 include station 735, lowering the floor to 1524.8918374133364 m without improving the return. The six-station result stands independently.",
        layouts([51, *range(101, 109), 100, *range(201, 214)]),
        "## Seven deferred chain layouts",
        "The [1 m grid](ravalli/chain/native.json) reproduced the exact centre-sampled hash from #701. The historical composite hash remains unresolved. Each return falls 4.7432861328125 m short. Each start at 1864.1573486328125 m is below its 1907.3879356581638 m floor. All except 85 also lack supported vertical. No discretion applied.",
        layouts(chain_ids),
    ]
    note.write_text("\n\n".join(pieces) + "\n")
    blocks = list(map(render, note.read_text().strip().split("\n\n")))
    template = (D.parent / "mt96-template.html.in").read_text()
    template = (
        re.sub("<figure>.*?</figure>", "", template)
        .replace(
            "Gallatin 96 · Short return and access",
            "Ravalli · Two-lot return and access",
        )
        .replace("MT96 &nbsp; · &nbsp; 04 + 09", "RAVALLI &nbsp; · &nbsp; Q6")
        .replace("mt96:04+09", "ravalli:163")
        .replace(
            "</style>",
            "table{table-layout:fixed}tr:nth-child(even){background:#eef2ec}td{font-variant-numeric:tabular-nums}h2{scroll-margin-top:1em}</style>",
        )
    )
    html = template.replace("<!--intro-->", "\n".join(blocks[:4])).replace(
        "<!--body-->", route() + "\n" + "\n".join(blocks[4:])
    )
    note.with_suffix(".html").write_text(html)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
