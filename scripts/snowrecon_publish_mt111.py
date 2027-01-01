"""Render a self-contained route map and the complete split from local evidence."""

import re, sys, shutil
from html import escape
import snowrecon_release104 as release
from snowrecon_mtqueue111 import (
    D,
    W,
    US,
    read,
    save,
    base,
    patch,
    Q,
    order,
    group,
    sh,
    transform,
    edge,
    shapes,
)


def clean():
    assert W == base.meter.ROOT / ".west/mtqueue111" and not W.is_symlink()
    if (D / "disk.json").exists():
        save(D / "replays-disk.json", read(D / "disk.json"))
    archive = read(D / "requests.json") if (D / "requests.json").exists() else {}
    with patch.object(release, "D", D):
        release.logs()
    new = read(D / "requests.json")
    assert not set(new).intersection(archive)
    save(D / "requests.json", dict(archive, **new))
    reserved = sum(x["reserved"] for x in read(D / "requests.json").values())
    total = reserved + sum(int(p.read_text()) for p in W.rglob("bytes"))
    assert total < 2**30
    before = shutil.disk_usage(W).free
    shutil.rmtree(W)
    save(
        D / "disk.json",
        dict(
            before=before,
            after=shutil.disk_usage(D).free,
            removed=not W.exists(),
            metered=total,
        ),
    )


def stop(i):
    return read(D / f"stop-{i}.json")


def route():
    lines = read(D / "route-105.json")["paths"]
    site = read(D / "site.json")

    def geo(points):
        return transform(edge.xy, sh.LineString(points))

    cat, down, gap = (
        geo(lines["cat"]["polyline"]),
        geo(lines["descent"]["polyline"]),
        geo(site["connector"]),
    )
    frame = sh.union_all([cat, down, gap]).envelope.buffer(75).envelope
    x, y, X, Y = frame.bounds

    def path(line):
        return "M" + " ".join(f"{a-x:.2f},{Y-b:.2f}" for a, b in line.coords)

    def fill(p, color):
        return "".join(
            f'<path fill="{color}" stroke="#91ab99" stroke-width="2" fill-rule="evenodd" d="'
            + "".join(path(r) + "Z" for r in [g.exterior, *g.interiors])
            + '"/>'
            for g in sh.get_parts(p.intersection(frame))
            if g.geom_type == "Polygon" and not g.is_empty
        )

    svg = f'<figure><svg role="img" aria-label="Upper easement, ascent, return and connector" viewBox="0 0 {X-x} {Y-y}" style="width:100%;max-height:440px;background:#e2ebdf">'
    lots = shapes("extra")
    for k in stop(105)["lots"]:
        svg += fill(lots[k], "#f6faf2")
    svg += fill(
        transform(edge.xy, sh.geometry.shape(read(D / "title.json")["MT"]["geometry"])),
        "#f7ce84",
    )
    for line, col, width, dash in [
        (gap, "#444", 5, "11 9"),
        (down, "#006758", 10, "none"),
        (cat, "#b43521", 4, "6 4"),
    ]:
        svg += f'<path d="{path(line)}" stroke="{col}" stroke-width="{width}" stroke-dasharray="{dash}" fill="none"/>'
    for name, (a, b) in [
        ("Start", down.coords[0]),
        ("Base", gap.coords[0]),
        ("Road", gap.coords[-1]),
    ]:
        svg += f'<g transform="translate({a-x},{Y-b})"><circle r="8"/><text x="-6" y="-14" text-anchor="middle" font-size="25" font-weight="600">{name}</text></g>'
    return (
        svg
        + "</svg><figcaption>Loop detail · Gold shows the mapped easement. Green follows the descent, red the cat climb and grey the straight connector. The two routes overlap in places. Projected in NAD83 Albers.</figcaption></figure>"
    )


def summary(i):
    v = stop(i)
    t = v["terrain"]
    issues = []
    for k, label in [
        ("return_m", "return"),
        ("vertical_m", "vertical"),
        ("relief_m", "relief"),
    ]:
        if t[k] < 150:
            issues.append(f"{label} {150-t[k]} m short")
    if t["road_m"] > 1000:
        issues.append(f"road excess {t['road_m']-1000} m")
    if t["days"] < 3:
        issues.append(f"{3-t['days']} days short")
    if not t["peak_reachable"]:
        issues.append("peak disconnected")
    if v["longest"]["start_m"] < v["fit"]["floor_m"]:
        issues.append("start below floor")
    if t["trigger"]:
        issues.append("five-lot limit" if len(v["lots"]) == 5 else "expanded below")
    if i == 3:
        issues.append("49025818301010000 built on")
    return " · ".join(issues) or "terrain gates met · restrictions unresolved"


def record(i):
    v = stop(i)
    t = v["terrain"]
    lon, lat = v["longest"]["bottom"]
    return f"""<p><b>{t['return_m']} m return</b> · {t['road_m']} m mapped gap<br>{t['vertical_m']} m vertical · {t['relief_m']} m relief · {t['days']} days<br>Floor {v['fit']['floor_m']} m · {v['endpoints']:,} stops</p>
    <p>{summary(i)}</p><a href="stop-{i}.json">Measurements and travel</a> · <a href="https://www.google.com/maps?q={lat},{lon}">Base pin</a>"""


def inventory():
    rows = []
    for i in order:
        row = dict(Q[i], priority=order.index(i) + 1)
        if (D / f"stop-{i}.json").exists():
            v = stop(i)
            v["status"] = (
                "drop_and_road_met" if v["within"] else "no_joint_drop_and_road"
            )
            save(D / f"stop-{i}.json", v)
            row.update(
                status="measured",
                reason=summary(i),
                result=f"stop-{i}.json",
                block=read(D / group(i) / "fits.json")[str(i)]["block"],
            )
        elif i == 1:
            row.update(
                status="no_R0_floor", reason="9 stations · r² 0.32230639507303777"
            )
        rows.append(row)
    save(D / "queue.json", rows)
    additions = []
    for k, x in read(D / "extra/fits.json").items():
        i = int(x["status"].split()[-1]) if x["status"].startswith("reuse") else int(k)
        v = stop(i)
        assert x["lots"] == v["lots"] and x["fit"] == v["fit"]
        v["status"] = "drop_and_road_met" if v["within"] else "no_joint_drop_and_road"
        save(D / f"stop-{i}.json", v)
        additions.append(
            dict(
                x,
                measurement=i,
                before=stop(51)["terrain"],
                after=v["terrain"],
                reason=summary(i),
            )
        )
    save(D / "additions.json", additions)
    return rows, additions


def queue_page():
    rows, adds = inventory()
    body = """<h2 id="queue">Montana · ranks 1–90</h2>
    <p>24 queue replays + 6 additional footprints = 30 native checks. One layout lacked a qualified floor. 65 remain queued. <a href="queue.json">Full inventory with prior figures</a> · <a href="requests.json">Sources</a></p>
    <p>Ranks follow the frozen #696 pending list. Within this split we prioritized the smallest absolute gap to 150 m. We reserved slots for rank 51 and its extensions, deferring seven tied rows at 4.7432861328125 m. The original measurements remain available.</p>
    <p>Ranks 2 and 3 are 1.363525390625 m short. The <a href="route-2.json">two-lot route</a> avoids sustained steep terrain but has 8,837 m² of potential avalanche source. Rank 3 adds a built parcel. Ranks 27 and 28 miss capacity as well as return.</p>
    <p>For ranks 76–82 all three archived window hashes reproduced separately. The combined hash differed. <a href="chain/native.json">Exact centre sampling</a> changed 147,498 cells versus the reconstructed mosaic. All seven maximum drops stayed at 145.2567138671875 m. The historical relief field includes implausible values, so the new figures use the private maximum minus minimum.</p>
    <h2>Rank 51 · eight alternatives</h2>
    <p>One extra lot at a time, all in Q6. The original and each addition stand separately. The <a href="additions.json">before and after ledger</a> reuses ranks 49 and 52. <a href="route-103.json">Addition 103</a> finishes 2.0390625 m short and starts at 1563.4564208984375 m below the floor. Addition 104 brings in station 735 and lowers the floor without improving the return.</p>"""
    for i, label in [(51, "Original")] + [
        (x["measurement"], "Add " + x["added"]) for x in adds
    ]:
        body += f"<section><b>{label} · {i}</b>" + record(i) + "</section>"
    body += '<h2>MT96 · access recheck</h2><p><a href="../report-ready/mt96-157.html">04 + 09</a> reproduced 157.9189453125 m at 784.0867941459047 m. Private same-owner reach ends at the public boundary. Passage and winter service remain unknown.</p>'
    for v in read(D / "walk.json")["crossings"]:
        body += f"<p>{v['parcel']} · {v['kind']} · {v['length_m']} m · {v.get('block','USFS fee')} · no_record_found</p>"
    body += '<p>PAD-US covers 625.0554477706091 m of the exempt parcel after a 0.10592210702625948 m offset. The grant establishes no public right. <a href="walk.json">Crossings</a> · <a href="loop.json">Replay</a></p><details><summary>10 unavailable services · one retry each</summary>'
    for k, v in read(D / "services.json").items():
        body += f"<p>{k} · {v['at']} · {v['status']} · {' → '.join(map(str,v['responses']))}</p>"
    body += '</details><h2>Rank ledger</h2><p>Open each row for its lots and prior gap. <a href="flags.json">Property flags</a> · <a href="southring.json">Southern neighbours</a></p>'
    for row in sorted(rows, key=lambda x: x["rank"]):
        i = row["rank"]
        body += f"""<details class="rank"><summary>{i} · {row['status']}</summary><p>{' + '.join(row['lots'])}</p><p>Priority {row['priority']} · prior gap {row['gap']} m</p>"""
        body += (
            record(i)
            if row["status"] == "measured"
            else row.get("reason", "Deferred within the native replay cap.")
        )
        body += "</details>"
    return body


def build():
    note = US / "report-ready/ravalli-163.md"

    def render(s):
        tag = "h2" if s.startswith("##") else "h1" if s.startswith("#") else "p"
        text = re.sub(
            r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', escape(s.lstrip("# "))
        )
        return f"<{tag}>{text}</{tag}>"

    parts = list(map(render, note.read_text().strip().split("\n\n")))
    template = (note.parent / "mt96-template.html.in").read_text()
    template = (
        re.sub("<figure>.*?</figure>", "", template)
        .replace("Gallatin 96 · Short return and access", "Ravalli · Return and access")
        .replace("MT96 &nbsp; · &nbsp; 04 + 09", "RAVALLI &nbsp; · &nbsp; Q6")
        .replace("mt96:04+09", "ravalli:163")
        .replace(
            "</style>",
            "section,details{border-bottom:1px solid #bdccc5;padding:14px 0}summary{cursor:pointer;font-weight:600}section{background:white;padding:16px;margin:12px 0;border-radius:12px}</style>",
        )
    )
    page = template.replace("<!--intro-->", "\n".join(parts[:4])).replace(
        "<!--body-->", route() + "\n" + "\n".join(parts[4:])
    )
    note.with_suffix(".html").write_text(page)
    (D / "index.html").write_text(
        page.replace('href="mt96/', 'href="../report-ready/mt96/').replace(
            "</main>", queue_page() + "</main>"
        )
    )

    from snowrecon_dossiers import install
    install(note.with_suffix(".html"))
    install(D / "index.html")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
