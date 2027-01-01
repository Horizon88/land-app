"""Freeze the public evidence and render the single-source field note offline."""

from snowrecon_report110 import W, D, base, patch, read, save, prior, pair, sweep
import snowrecon_release104 as release
import shutil, sys, re
from html import escape


def clean():
    assert W == base.meter.ROOT / ".west/report110" and not W.is_symlink()
    for sub in (D, D / "regional"):
        with patch.object(release, "D", sub):
            release.logs()
    budget = sum(
        x["reserved"]
        for sub in (D, D / "regional")
        for x in read(sub / "requests.json").values()
    ) + sum(int(p.read_text()) for p in W.rglob("bytes"))
    assert budget < 2**30
    before = shutil.disk_usage(W).free
    shutil.rmtree(W)
    save(
        D / "disk.json",
        dict(
            before=before,
            after=shutil.disk_usage(D).free,
            removed=not W.exists(),
            metered=budget,
        ),
    )


def build():
    for name, keys in [("madison", "pending89/review.json"), ("meagher", None)]:
        source = (
            read(prior.parent / keys)["grid"]
            if keys
            else read(base.meter.ROOT / "data/snowrecon_us_rank_mt65/294.json")["grid"]
        )
        grid = W / ("fse" if keys else name) / "grid.info"
        if grid.exists():
            info = read(grid)
            assert info["sha256"] == source["sha256"]
            save(D / name / "grid.json", info)
    cap = read(prior / "capacity.json")[pair]
    assert (
        sweep.rt.us.capacity(cap["acres"], cap["vertical_m"])["private_tracked"][
            "days_without_refill"
        ]
        == cap["days"]
    )
    crossings = read(D / "crossings.json")
    for v in crossings:
        v.update(
            public_right="no_record_found",
            sources=[
                "rights.json",
                "grants.json",
                "pages.json",
                "archive.json",
                "static.json",
            ],
        )
    save(D / "crossings.json", crossings)
    save(
        D / "status.json",
        dict(
            legal_access="unknown",
            winter="unresolved",
            avalanche="unresolved",
            rule10="unresolved",
            manual=["Indirect control and development affiliates"],
            capacity=cap,
            claim=False,
            promote=False,
            comparison=dict(enabled=False, aligned="reportable_with_stated_unknowns"),
        ),
    )
    target = D.parent / "mt96-157.md"
    marker = "## All 15 replays"
    body = target.read_text().split(marker)[0].rstrip()
    table = [
        "| Layout | Stops | Maximum drop (m) | Best within 1 km (m) |",
        "|---|---:|---:|---:|",
    ]
    for region in ["madison", "meagher"]:
        for k, v in read(D / region / "stops.json").items():
            inside = v["inside"]["drop_m"] if v["inside"] else "No stop"
            label = " + ".join(v["lots"])
            table.append(
                f"| {label} | {v['endpoints']:,} | {v['longest']['drop_m']} | {inside} |"
            )
    target.write_text(
        body
        + "\n\n"
        + marker
        + "\n\nMaximum drops are upper bounds before the start-elevation test. Every row fails the combined return and proximity test.\n\n"
        + "\n".join(table)
        + "\n"
    )
    blocks = target.read_text().strip().split("\n\n")

    def inline(s):
        return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', escape(s))

    def render(block):
        if block.startswith("|"):
            rows = block.splitlines()

            def row(v, tag):
                return (
                    "<tr>"
                    + "".join(
                        "<" + tag + ">" + inline(cell.strip()) + "</" + tag + ">"
                        for cell in v[1:-1].split("|")
                    )
                    + "</tr>"
                )

            return (
                "<table><thead>"
                + row(rows[0], "th")
                + "</thead><tbody>"
                + "".join(row(v, "td") for v in rows[2:])
                + "</tbody></table>"
            )
        if block.startswith("## "):
            return "<h2>" + inline(block[3:]) + "</h2>"
        if block.startswith("# "):
            return "<h1>" + inline(block[2:]) + "</h1>"
        return "<p>" + inline(block) + "</p>"

    template = (D.parent / "mt96-template.html.in").read_text()
    target.with_suffix(".html").write_text(
        template.replace("<!--intro-->", "\n".join(map(render, blocks[:4]))).replace(
            "<!--body-->", "\n".join(map(render, blocks[4:]))
        )
    )

    from snowrecon_dossiers import install
    install(target.with_suffix(".html"))


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
