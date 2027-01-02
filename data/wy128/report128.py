"""Present the residual survey independently of frozen reports."""

from lane128 import m, read, load
from snowrecon_dossiers import navigation, US, OUT, SOURCES, location_for, records
import hashlib, json

page = US / "wy128/index.html"


def targets():
    source = SOURCES["wy128"]
    for k, x in records("wy128", source):
        uid = hashlib.sha256((source + ":" + k).encode()).hexdigest()[:16]
        yield k, dict(id=uid, label=x["id"], geometry=location_for("wy128", x, None))


def introduce():
    from layout128 import sh, transform, edge

    rows = load("sites")
    selected = load("products")
    parts = read(m.W / "qualified")
    lookup = load("lookup")
    travel = load("travel")
    for j, k in enumerate(selected, 1):
        tag = "N" + str(j).zfill(2)
        lookup[tag] = k
        travel[tag] = travel[k]
        g = transform(edge.ll, sh.from_wkb(parts[k]))
        rows[tag] = dict(
            id=tag + " · Survey window · WY|" + k.split("#")[0],
            outline=sh.geometry.mapping(g),
        )
    m.save("sites", rows)
    m.save("lookup", lookup)
    m.save("travel", travel)


def card(k):
    if k == "A":
        c = load("carbon")
        chain = "".join(
            f"<li>{x['part']} · {x['length_m']:.3f} m · road rights and winter service unknown</li>"
            for x in c["segments"]
        )
        return (
            "Carbon A · access review",
            f"""<p>Report ready with stated unknowns. The 213.840 m link reaches a mapped track. The county road line is 4,986.569 m away directly. The track itself runs 6,617.415 m and leaves a 1.545 m gap.</p>
<p>WYDOT category “ML” and county “County Road” linework do not establish a right across the track. The 312.752 m state-board overlap belongs to an earlier route. Easement terms remain unknown.</p><details><summary>Approach segments</summary><ol>{chain}</ol></details>""",
        )
    key = load("lookup")[k]
    if k.startswith("N"):
        v = load("native")[key]
        fit = load("layouts")[key]["pre"]
        detail = f"<p>Own floor {fit['floor_m']:.2f} m · {fit['n']} stations · r² {fit['r2']:.3f}</p>"
        if v["status"] == "measured":
            a = v["stops"]
            end = a["longest"]
            if a["above_within"] or any(z["margin_m"] >= 0 for z in a["near"]):
                raise ValueError("Review terrain before publication")
            detail += "<p>No qualifying return or discretion stop within road reach at or above this floor.</p>"
            if a["near"]:
                near = a["near"]
                if all("margin_m" in z for z in near):
                    detail += f"<p>{len(near)} stops within 5 m of the return threshold and within road reach. Highest start relative to floor {max(z['margin_m'] for z in near):+.3f} m.</p>"
            detail += f"""<p>Longest return {end['return_m']:.3f} m · start {end['start_m']-fit['floor_m']:+.3f} m relative to floor · mapped road {end['road_m']:.2f} m.</p>
<p>{a['above_within']} stops meet return, road and start thresholds. Return shortfall {max(0,end["short_m"]):.3f} m. Vertical {v['vertical_m']:.2f} m · {v['days']:.3f} days.</p>
<details><summary>Steep terrain</summary>Above 35° · {v['steep_pct']:.2f}% · longest {v['longest_m']:.2f} m · potential exposure {v['exposure']['avalanche_exposure']['area_m2']} m² · cat clear {v['clear']['cat']} · descent clear {v['clear']['return']}. Avalanche safety unknown.</details>"""
        else:
            detail += f"<p>{v['status']} · no native verdict.</p>"
        return k + " · 1 m review", detail
    if k.startswith("FC"):
        v = next(x for x in load("batch") if x["root"] == key)
        title = "Forest corner " + k[2:]
        ids = [key]
        detail = f"<p>Archived high cell {v['corner']['elevation_m']:.2f} m · forest {v['corner']['nf_m']:.2f} m away.</p>"
    else:
        v = load("ends")[key]
        title = v["region"] + " · rank " + str(v["rank"])
        ids = v["lots"]
        detail = f"<p>Calibrated 10 m estimate {v['median_m']:.3f} m · {v['status']}. Individual lot checks remain separate.</p>"
    checks = []
    for name, r in load("layouts").items():
        if not set(ids).intersection(r["roots"]):
            continue
        status = r["status"]
        if name in load("coarse"):
            x = load("coarse")[name]
            status = load("selection").get(name, {}).get("status", x["status"])
            if status == "native":
                status = "see " + next(
                    t
                    for t, value in load("lookup").items()
                    if t.startswith("N") and value == name
                )
            if x.get("drop_m") is not None:
                status += f" · coarse {x['drop_m']:.3f} m"
        checks.append(f"<li>{name} · {status}</li>")
    if checks:
        detail += (
            "<details><summary>Layout checks</summary><ul>"
            + "".join(checks)
            + "</ul></details>"
        )
    return title, detail


def build():
    cards = []
    for k, t in targets():
        uid = t["id"]
        title, detail = card(k)
        trips = " · ".join(f"{name} {dist}" for name, dist in load("travel")[k].items())
        flags = load("flags")
        notes = []
        lots = set(t["label"].split("|")[-1].split("+"))
        if k.startswith("FC"):
            lots.update(next(x["lots"] for x in load("batch") if x["root"] in lots))
        if k != "A" and not k.startswith("N"):
            lots.update(
                {
                    i
                    for r in load("layouts").values()
                    if lots.intersection(r["roots"])
                    for i in r["lots"]
                }
            )
        for lot in sorted(lots):
            v = flags.get(lot, {})
            built = "mapped" if v.get("building") else "unknown"
            high = {True: "yes", False: "no", None: "unknown"}[v.get("high_value")]
            notes.append(f"{lot} · building {built} · high value {high}")
        if k == "N01":
            cards.append(
                '<h2 id="native" style="grid-column:1/-1">Native lidar checks</h2>'
            )
        cards.append(
            f"""<article id="{uid}"><small>{t['label'].split('|')[-1]}</small><h2>{title}</h2>
<a class="plot-open" href="../../index.html?plot=D-us-wy128-{uid}#snowrecon-dossier-us-wy128">Open on map</a>
{detail}<p>{"<br>".join(notes)}</p><p>Rule 10 unresolved · no new lead</p><details><summary>Travel distances in km</summary>{trips}</details></article>"""
        )
    return navigation(
        page,
        (m.D / "page.html").read_text().replace("<!-- cards -->", "\n".join(cards)),
    )


if __name__ == "__main__":
    (OUT / "us-wy128.json").write_text(
        json.dumps(list(dict(targets()).values()), separators=(",", ":")) + "\n"
    )
    page.parent.mkdir(exist_ok=True)
    page.write_text(build())
