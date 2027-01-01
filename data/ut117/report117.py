"""Publish the freeze separately so the reviewed #733 snapshot stays reproducible."""

from live117 import *
import report116 as report
from html import escape
import shutil
from summary76 import meter

BASE = report.BASE + "-freeze"


def freeze():
    return [
        dict(
            item=item,
            status="free_sources_exhausted",
            resolution="unresolved",
            reopen_if=triggers,
        )
        for item, triggers in [
            (
                "Rule 10",
                [
                    "Complete parcel references or new parent filings",
                    "Local operating-permit boundaries become available",
                ],
            ),
            (
                "Title and restrictions",
                [
                    "Public patent image or county recorder index opens",
                    "Recorded easement or exchange terms become available",
                ],
            ),
            (
                "Passage",
                [
                    "Mapped public right or recorded crossing rights through all three intervening lots"
                ],
            ),
            (
                "Winter service",
                ["Published maintenance designations cover the connector"],
            ),
            ("Sale", ["A verifiable listing identifies a parcel"]),
            (
                "Avalanche exposure",
                ["A site-specific path or runout map becomes available"],
            ),
        ]
    ]


def current(k):
    if k == "layouts":
        new = {tuple(v["lots"]): v for v in get117(k)}
        return [new.get(tuple(v["lots"]), v) for v in load116(k)]
    if k == "travel":
        return {**load116(k), **get117(k)}
    if k in ["references", "screen"]:
        return get117(k)
    return load116(k)


def build():
    with patch.object(report, "load116", current):
        pages = report.build()
    if report.verdict(current("references")).startswith("not a lead"):
        return pages
    records = Counter(r["outcome"] for r in current("references"))
    notes = [
        "Free public checks frozen · free_sources_exhausted",
        f"Of 41 previously unresolved observations, {records['match']} matched, {records['no_match']} differed and {records['unresolved']} remain unresolved. The paced Weber audit logged {sum(v['status']==429 for v in get117('pace'))} HTTP 429 responses. Repeated observations without a parcel key may refer to the same land.",
        "BLM title history · FLPMA sale class 271000. A patent reference is present. The disposition date is blank. Sale and patent dates are unknown. Current deed limits remain unknown.",
        *[
            r["item"]
            + " remains unresolved. Reopen if the following evidence becomes available — "
            + " or ".join(r["reopen_if"])
            + "."
            for r in freeze()
        ],
    ]
    for ext, text in pages.items():
        text = text.replace(report.BASE + ".md", BASE + ".md")
        for old, new in [
            (
                "Eight new ties add steep land. Three new maxima start below the floor. The control used one of twelve replays, leaving three combinations pending.",
                "Eight ties add steep land. All three remaining combinations returned 163.136962890625 m with starts 134.17776362629957 m below the floor. Six maxima in the combined table start below the floor. No combinations remain pending.",
            ),
            (
                "The supplemental Weber serial check left 24 unresolved. A later SGID request returned 429. The table retains the first complete run.",
                "The table shows the paced follow-up after the previous rate limit.",
            ),
        ]:
            assert old in text
            text = text.replace(old, new)
        for k in [
            "counts.json",
            "screen.json",
            "title.json",
            "layouts.json",
            "travel.json",
            "README.md",
        ]:
            text = text.replace(report.LINK + k, "../../../data/ut117/" + k)
        heading = "Rule 10 · unresolved"
        marker = "<h2>" + heading if ext == "html" else "## " + heading
        intro = (
            (
                "<h2>"
                + notes[0]
                + "</h2>"
                + "".join("<p>" + escape(n) + "</p>" for n in notes[1:])
                + '<p><a href="../../../data/ut117/pace.json">Request log</a> · <a href="../../../data/ut117/forest.md">Utah forest corners</a></p>'
            )
            if ext == "html"
            else "## "
            + "\n\n".join(notes)
            + "\n\n[Request log](../../../data/ut117/pace.json) · [Utah forest corners](../../../data/ut117/forest.md)\n\n"
        )
        pages[ext] = text.replace(marker, intro + marker)
    from snowrecon_dossiers import navigation
    pages["html"] = navigation(report.DOC / (BASE + ".html"), pages["html"])
    return pages


def finish():
    logs = {k: (W / k).read_text().split() for k in ("before", "root", "df")}
    m = meter(W)
    m["blocked_before_request"] = len(logs["root"]) - len(logs["before"])
    assert m["blocked_before_request"] == sum(
        float(v.removesuffix("Gi")) < 6 for v in logs["root"]
    )
    assert (
        len(logs["root"]) == m["checks"]
        and min(map(int, logs["before"])) >= 6 * 2**20
        and m["acquired_bytes"] <= 2**29
    )
    assert (
        (W / "ut117-scratch").is_file()
        and not W.is_symlink()
        and W.resolve().parent == Path.cwd() / ".west"
    )
    save117("disk", dict(**logs, **m))
    print(m)
    shutil.rmtree(W)
