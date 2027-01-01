"""Render the checked result and route geometry as a static phone page."""

import re, html
from snowrecon_result95 import c, OUT, read, US, sh


def map_svg():
    plots = {k: c.PLOTS[k] for k in ("base", "north", "west", "east")}
    x, y, X, Y = sh.union_all(list(plots.values())).bounds
    s = 540 / (X - x)
    h = (Y - y) * s + 58

    def pt(a, b):
        return 22 + (a - x) * s, 26 + (Y - b) * s

    def points(g):
        return " ".join("%.2f,%.2f" % pt(a, b) for a, b in g.coords)

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 584 {h}" font-family="system-ui,sans-serif" font-size="18" fill="#183c37"><rect width="584" height="{h}" rx="14" fill="#ebece3"/>'
    ]
    for k, g in plots.items():
        fill = "#f8f6eb" if k == "east" else "#cee0ce"
        for p in sh.get_parts(g):
            svg.append(
                f'<polygon points="{points(p.exterior)}" fill="{fill}" stroke="#557666" stroke-width="2"/>'
            )
    row = read(c.OUT)["layouts"]["base-north-west"]
    for key, color, width in [
        ("cat_loop", "#b2561e", 6),
        ("return_line", "#176aa2", 3.5),
    ]:
        g = c.sg.projected(sh.LineString(row[key]["polyline"]).__geo_interface__)
        svg.append(
            f'<polyline points="{points(g)}" fill="none" stroke="{color}" stroke-width="{width}"/>'
        )
    g = c.sg.projected(
        read(US / "sweetgrass-rule10/review.json")["layouts"][c.ID]["layers"]["pad"][
            "geometry"
        ]
    )
    a, b = pt(g.centroid.x, g.centroid.y)
    svg.append(
        f'<polygon points="{points(g.exterior)}" fill="#92264e"/><circle cx="{a}" cy="{b}" r="9" stroke="#92264e" fill="none" stroke-width="2"/>'
    )
    for k, g in plots.items():
        a, b = pt(g.centroid.x, g.centroid.y)
        svg.append(
            f'<text x="{a}" y="{b+24}" text-anchor="middle" font-weight="650">{k.title()}</text>'
        )
    svg.append(
        '<text x="26" y="44">↑ N</text><text x="412" y="58" fill="#176aa2">Return</text><text x="412" y="94" fill="#a64a16">Cat route</text><text x="412" y="130" fill="#92264e">Easement</text></svg>'
    )
    (OUT / "map.svg").write_text("\n".join(svg))


def render():
    out = [
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sweet Grass · Winter site review</title><style>
*{box-sizing:border-box}body{background:#f4f2eb;color:#183c37;font:17px/1.55 system-ui;margin:0}main{max-width:780px;margin:auto;padding:28px clamp(16px,4vw,38px);overflow-wrap:anywhere}h1,h2{font:clamp(35px,6vw,57px)/1.04 Georgia;margin:18px 0}h2{font-size:32px;margin-top:34px}a{color:#11645c}small{letter-spacing:.12em;font-weight:700}img{display:block;width:100%;max-width:580px;margin:auto}table{width:100%;font-size:clamp(13px,2vw,16px);border-collapse:collapse;font-variant-numeric:tabular-nums;background:#fff}td,th{padding:9px 6px;border-bottom:1px solid #d5ded4;text-align:right}th{background:#204940;color:white}td:first-child,th:first-child{text-align:left}p:last-child,main>p:first-of-type{background:#f8e7cc;padding:18px;border-left:4px solid #ac5b25}details td:nth-child(2),details th:first-child{white-space:nowrap}details{margin:12px 0}summary{cursor:pointer;font-weight:600}li{margin-bottom:8px}</style><main><small>MONTANA　/　01 JAN 2027</small>"""
    ]

    def inline(x):
        x = html.escape(x)
        x = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", x)
        x = re.sub(r"!\[(.*?)\]\((.*?)\)", r'<img alt="\1" src="\2">', x)
        return re.sub(r"\[(.*?)\]\((.*?)\)", r'<a href="\2">\1</a>', x)

    table = listing = fold = False
    for line in (OUT / "index.md").read_text().splitlines() + [""]:
        if table and not line.startswith("|"):
            out.append("</table>" + ("</details>" if fold else ""))
            table = fold = False
        if listing and not re.match(r"^\d+\. ", line):
            out.append("</ol>")
            listing = False
        if not line:
            continue
        if line.startswith("|"):
            if line.startswith("|-"):
                continue
            tag = "td" if table else "th"
            if not table:
                fold = "Interval" in line
                if fold:
                    out.append(
                        "<details><summary>See the 18 winter intervals</summary>"
                    )
                out.append("<table>")
                table = True
            out.append(
                "<tr>"
                + "".join(
                    f"<{tag}>{inline(x.strip())}</{tag}>"
                    for x in line.strip("|").split("|")
                )
                + "</tr>"
            )
        elif line.startswith("#"):
            h, txt = line.split(" ", 1)
            out.append(f"<h{len(h)}>{inline(txt)}</h{len(h)}>")
        elif re.match(r"^\d+\. ", line):
            if not listing:
                out.append("<ol>")
                listing = True
            out.append("<li>" + inline(line.split(" ", 1)[1]) + "</li>")
        elif line.startswith("!"):
            out.append(inline(line))
        else:
            out.append("<p>" + inline(line) + "</p>")
    (OUT / "index.html").write_text("\n".join(out + ["</main></html>"]))
    from snowrecon_dossiers import install
    install(OUT / "index.html")



if __name__ == "__main__":
    map_svg()
    render()
