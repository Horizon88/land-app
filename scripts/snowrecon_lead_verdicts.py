"""Read-only evidence join. Pin source trees so open PRs do not silently change the report."""

from pathlib import Path
import json, subprocess, functools, gzip


ROOT = Path(__file__).resolve().parents[1]
US = "docs/snowrecon_us/"
DD = "data/snowrecon_us_due_diligence/"
OUT = "data/snowrecon_us_lead_verdicts.json"
TABLE = US + "lead-verdicts.md"
LINES = US + "lead-verdicts.json"
PINS = {
    "618": "ae8255c7c1edb63793dfa7e777aaa91d908ccc51",
    "main": "598ba6f1acdb79988f886c215ed2ec29a244a656",
    "388": "c43bc7219c2b63dc06277d79f087307b984401b8",
    "381": "53c75ef7b353ccd9518dff01fc3632dc216357f6",
    "380": "99b066eceba225beee431a2b75d7c0d18dff0f21",
    "377": "12c9486ceb73882a9af42c3108c528b93ae1411b",
    "390": "375f6dcd2a08198fce94b4ff2e6c9e57c7774da6",
    "391": "2d21b0c4ee398d6a3fb083ccdd82c413d9847e97",
    "393": "6e05a4120cd8718be2e61475f46c9c5184662c70",
}
TOP = """FSE-291-ID-49468D04D3066FF9 FSE-359-ID-F3218DECFD50891F FSE-359-ID-5670D8949325050E
FSE-34-MT-26204E9DEC3F3986 FSE-41-MT-8D1F445629539F15 FSE-MonteCristo-UT-17B604A7DF525E36
FSE-12-MT-E0EBF246D0D6F66C FSE-6-MT-13EA6937E34E8E9D FSE-28-MT-BC5A753D7453A623
FSE-32-MT-4143A39BE946148E NV-ELKO-7070007-7080091 FSE-309-WA-180C68A6D254C193 FSE-289-WA-A5A35121B8C52BC3""".split()
RULES = {
    "reject": "Failed lidar without a passing improved block, a withdrawn R0 floor, or published whole-layout prohibition without a passing alternative.",
    "fully_evidenced_lead": "Confirmed lidar (both routes clear for steep review), verified R0, public access throughout or recorded ROW, known winter verdict, zero easement overlap or permission, checked listing and title, and travel.",
    "lead_with_open_items": "Every unresolved case, including pending WA lidar. Missing evidence never grants permission.",
}
LEGAL = {"public_road_all_the_way", "public_plus_recorded_row"}


def decide(s):
    pending = s.get("lidar") == "pending_lidar" and s.get("state") == "WA"
    if not pending:
        if s.get("lidar") == "fails_on_lidar" and not s.get("passing_improvement"):
            return "reject", "failed lidar", []
        if s.get("floor_withdrawn"):
            return "reject", "R0 floor withdrawn", []
        if (
            s.get("terms") == "published_prohibition"
            and s.get("easement_pct") == 100
            and s.get("unencumbered_pass") is False
        ):
            return "reject", "published prohibition across 100% of layout", []
    ok = s.get("lidar") == "confirmed" or (
        s.get("lidar") == "confirmed_with_steep_review" and s.get("both_clear") is True
    )
    missing = [
        k
        for k, v in [
            ("lidar_unavailable" if pending else "lidar", ok),
            ("R0 floor", s.get("floor_verified") is True),
            ("access", s.get("legal") in LEGAL),
            ("winter", s.get("winter") not in (None, "", "unknown", "not_checked")),
            ("easement", s.get("easement_pct") == 0 or s.get("terms") == "permitted"),
            ("listing", s.get("listing_checked")),
            ("title", s.get("title_checked")),
            ("travel", s.get("travel_km")),
        ]
        if not v
    ]
    if s.get("shadow_only"):
        missing.append("R2 shadow only")
    if missing:
        return "lead_with_open_items", missing[0], missing
    return "fully_evidenced_lead", "all checks documented", []


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


@functools.lru_cache(None)
def files(ref):
    return set(git("ls-tree", "--name-only", "-r", PINS[ref]).decode().splitlines())


@functools.lru_cache(None)
def load(path, ref="main"):
    raw = git("show", PINS[ref] + ":" + path)
    return json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)


def values(rows):
    return rows.values() if isinstance(rows, dict) else rows


def by_id(packet):
    return {r["snowrecon_id"]: r for r in values(packet["rows"]) if isinstance(r, dict)}


def measurements():
    result = {}
    for dataset in (
        "lidar_audit_mtwy",
        "lidar_west",
        "lidar_id_north",
        "lidar_blocks_wywaut",
        "lidar_id_south_nv",
    ):
        path = "data/snowrecon_us_" + dataset + ".json"
        a = load(path)
        for v in values(a.get("rows", a.get("sites"))):
            key = v.get("measured_id") or v.get("id")
            if (
                key
                and (key not in result or v.get("metrics"))
                and v.get("source_id", key) == key
                and v.get("lidar_check", {}).get("status", "").startswith("confirmed")
            ):
                result[key] = (path, v.get("metrics") or v["lidar_check"], v["lidar_check"]["status"])
    return result


def fits():
    out = {}

    def scan(v, path):
        if isinstance(v, dict):
            if v.get("floor_m") and "r2" in v and "n" in v:
                out[v["floor_m"]] = (path, v)
            else:
                for a in v.values():
                    scan(a, path)
        elif isinstance(v, list):
            for a in v:
                scan(a, path)

    for path in sorted(files("main")):
        if path.startswith(US) and path.endswith("fits.json"):
            scan(load(path), path)
    for path in ["data/snowrecon_us_awdb_manual.json", "data/snowrecon_us_awdb_impact.json"]:
        scan(load(path), path)
    for path in sorted(files("main")):
        if path.startswith("data/snowrecon_us_r2_dossiers/") and path.endswith(".json"):
            scan(load(path).get("snow", {}).get("fits", {}).get("R0", {}), path)
    return out


def travel(data, key):
    row = data["plots"].get(key)
    if not row:
        return None
    return {
        name: row[i * 2 + 1] / 10
        for i, name in [
            (0, "strip"),
            (1, "public"),
            (3, "airline"),
            (5, "major"),
            (6, "town"),
            (9, "city50k"),
            (10, "city100k"),
        ]
    }


def build():
    catalog = "data/snowrecon_us_sale_title/sites.json"
    market = load(catalog, "393")
    measurements_by_id = measurements()
    grid = fits()
    targets = {
        k: v["source"]
        for k, v in market.items()
        if v["status"].startswith("confirmed") or v["status"] == "measured_1m"
    }
    targets.update(
        {
            k: US + "owner-blocks/west/wa/layouts.json"
            for k in load(US + "access-rights.json")
            if k.startswith("OBW-WA") and load(DD + k + ".json").get("lidar", "").startswith("confirmed")
        }
    )
    for k in TOP:
        if k not in targets:
            targets[k] = (
                US
                + "fs-edge/"
                + (
                    {"291": "id-counties", "289": "wa-south", "309": "wa-north"}.get(
                        k.split("-")[1], "mt"
                    )
                )
                + ".json"
            )
    targets["MT-4794AFC2C63919B1"] = US + "owner-blocks/layouts.json"
    for k, v in market.items():
        if v["status"] == "holds":
            targets[k] = v["source"]
    sites = []
    for k, path in sorted(targets.items()):
        refs = {}

        def cite(path, ref="main"):
            refs[path] = PINS[ref]
            return load(path, ref)

        ref = (
            "380"
            if "wa-north" in path
            else "381" if "wa-south" in path else "388" if "id-counties" in path else "main"
        )
        r = by_id(cite(path, ref))[k]
        if k in market:
            refs[catalog] = PINS["393"]
        county = r["area"].split(" · ")[-1].split(",")[0]
        state = r["area"][-2:]
        lots = [v.strip() for v in r["parcel"].split("+")] if r.get("parcel") else r["parcels"]
        if isinstance(lots[0], dict):
            lots = [v["id"] for v in lots]
        floor = r.get("floor_m")
        m = r
        status = r.get("lidar_class")
        if k in measurements_by_id:
            src, m, status = measurements_by_id[k]
            refs[src] = PINS["main"]
        if k.startswith("FSE-") and status == "no_lidar":
            src = "data/snowrecon_us_fs_edge_mt_lidar.json"
            status = by_id(cite(src))[k]["status"]
        if market.get(k, {}).get("status") == "measured_1m":
            assert r["tier"] in ("pass", "steep terrain review"), k
            status = "confirmed" if r["tier"] == "pass" else "confirmed_with_steep_review"
        if k.startswith("R2-"):
            status = "shadow_only"
        if not status:
            status = "unknown"
        measured = status.startswith("confirmed") or status in ("weakened", "fails_on_lidar")
        clear = (m.get("cat_clear") is True and m.get("return_clear") is True) or (
            m.get("cat_hits", m.get("cat_steep_cells")) == 0
            and m.get("return_hits", m.get("return_steep_cells")) == 0
        )
        fit = {}
        if k.startswith("R2-"):
            fit = cite(r["dossier"])["snow"]["fits"]["R0"]
            floor = fit["floor_m"]
        elif floor in grid:
            src, fit = grid[floor]
            refs[src] = PINS["main"]
        impact = "data/snowrecon_us_awdb_impact.json"
        changes = cite(impact)["other_r0_grids"]
        changed = next(
            (x for x in changes if floor is not None and x["before"]["floor_m"] == floor), None
        )
        if changed:
            fit = changed["after"]
        above = m.get("vert_above_floor_m", m.get("vertical_m", r.get("vert_above_snowline_m")))
        if k.startswith("R2-"):
            above = cite(r["dossier"])["snow"].get("r0_vertical_m")
            if k in measurements_by_id:
                evidence = next(x for x in cite(measurements_by_id[k][0])["rows"] if x["id"] == k)
                if evidence["floor_m"] == floor:
                    above = evidence["lidar_check"].get("vertical_m")
        ret = m.get("return_m") if measured else None
        snow = dict(
            floor_m=fit.get("floor_m", floor),
            n=fit.get("n", r.get("floor_stations")),
            r2=fit.get("r2"),
            se_m=fit.get("se_m", r.get("se_m")),
            vertical_m=above,
            vertical_basis="lidar" if measured else "published screen",
        )
        record = dict(
            id=k,
            county=county,
            state=state,
            lots=lots,
            snow=snow,
            floor_verified=snow["floor_m"] is not None and not k.startswith("R2-"),
            floor_withdrawn=bool(changed and fit["floor_m"] is None),
            shadow_only=k.startswith("R2-"),
            lidar=status,
            return_m=ret,
            return_margin_m=None if ret is None else ret - 150,
            steep_run_m=m.get("steep_max_run_m") if measured else None,
            both_clear=clear if measured else None,
            travel_km=travel(cite("docs/snowrecon_access.json", ref), k),
        )
        if record["shadow_only"]:
            snow.update(vertical_basis="R0 only", se_m=fit.get("se_m"))
        record["rule3"] = (
            "both clear"
            if status == "confirmed_with_steep_review" and clear
            else (
                "unverified"
                if not measured or status == "confirmed_with_steep_review"
                else "not invoked"
            )
        )
        diligence(record, cite, refs)
        if k == "FSE-19-MT-5C0A3CA49977601A":
            # Only the exact four-lot footprint was revised. Alternatives stand alone.
            report = cite(US + "review84/review.json", "618")
            revision = report["attention"]["+".join(sorted(lots))]
            fit = report["fits"][str(revision["own"])]
            assert revision["labels"] == [k] and revision["after"] == "fail"
            assert revision["vertical_m"] < 150 and not record.get("passing_improvement")
            record["revised_floor"] = revision
            snow.update(floor_m=fit["floor_m"], n=fit["n"], r2=fit["r2"], se_m=None,
                        vertical_m=revision["vertical_m"], vertical_basis="lidar at own footprint floor (#618)")
            record["lidar"] = "fails_on_lidar"
        record["verdict"], record["reason"], record["open_items"] = decide(record)
        if "revised_floor" in record:
            row = record["revised_floor"]
            record["reason"] = (
                f"failed supported vertical (#618) · floor {row['old']} → {row['own']} m · "
                f"vertical {row['old_vertical_m']} → {row['vertical_m']} m · "
                f"{-row['margin_m']} m short of 150 m"
            )
        if record["verdict"] == "lead_with_open_items":
            if record["owner_type"] == "unknown":
                record["open_items"].append("owner type")
            if record["neighbours"] == "not recorded":
                record["open_items"].append("neighbour evidence")
        record["sale_status"] = "unknown"
        record["sources"] = refs
        sites.append(record)
    return sorted(
        sites,
        key=lambda r: (
            ["fully_evidenced_lead", "lead_with_open_items", "reject"].index(r["verdict"]),
            len(r["open_items"]),
            r["id"],
        ),
    )


DRAFTS = {
    "Benewah": ["IDID105932189", "benewah_roads"],
    "Boundary": ["boundary_grants", "boundary_roads"],
    "Missoula": ["missoula_roads"],
    "Meagher": ["meagher_roads"],
    "Rich": ["rich_roads"],
}
TYPES = {
    "company_or_llc",
    "timber_or_resource_company",
    "ranch_entity",
    "individual",
    "trust",
    "private",
    "corporation",
    "individual_or_family",
    "company",
    "nonprofit",
    "partnership",
    "public",
    "private_entity",
}


def diligence(s, cite, refs):
    k = s["id"]
    path = DD + k + ".json"
    if path not in files("390"):
        path = DD + k + ".access.json"
    dd = cite(path, "390") if path in files("390") else {}
    kind = dd.get("owner_type", dd.get("owner", {}))
    owner = kind.get("value", kind.get("result"))
    easement = dd.get("easements", {}).get("easement_pct")
    title_path = DD + k + ".title.json"
    data = cite(title_path, "393") if title_path in files("393") else {}
    listing = data.get("listing_match", {}).get("result", "unknown")
    title = data.get("title_history", {})
    lots = title.get("lots", [])
    if lots:
        assert sorted(x["lot"] for x in lots) == sorted(s["lots"]), k
    checked = bool(lots) and all(
        x.get("deeds", {}).get("status") == "checked" and x.get("patents", {}).get("status") == "checked"
        for x in lots
    )
    layers = {}
    if title.get("easement_pct") is not None:
        layers["title_overlay"] = title["easement_pct"]
    if k in TOP[:3]:
        source = cite("data/snowrecon_us_id_counties_follow.json", "388")["diligence"][k]
        if k in TOP[1:3]:
            source = cite("data/snowrecon_us_benewah_dd.json", "377")["sites"][k]
        owner = source["owner_type"]["value"]
        easement = source["easement"].get("easement_pct")
        if listing == "unknown" and source["sale"]["status"] == "checked":
            listing = source["sale"]["value"]
    if k.startswith("FSE-") and s["state"] == "MT":
        mt = cite(US + "fs-edge/mt/diligence.json")["sites"].get(k)
        if mt:
            owner = mt["type"]
            layers["pad_4_0"] = mt["easements"]["pad_4_0"]["pad"]["percent"]
    if easement is not None:
        layers["diligence"] = easement
    pct = max(layers.values(), default=None)
    neighbour = "not recorded"
    alternatives = []
    if k in TOP[1:3]:
        neighbour = cite("data/snowrecon_us_neighbour_lidar_boundary.json", "388")["sites"][k]["outcome"]
    elif k in TOP[3:5]:
        a = cite("data/snowrecon_us_neighbour_lidar_msla_meagher.json", "391")["sites"][k]
        neighbour = a["status"]
        for x in a["layouts"]:
            if x["improvements"]:
                alternatives.append(
                    dict(
                        lots=x["lots"],
                        proposal=x["proposed_tier"],
                        reasons=x["improvements"],
                        return_m=x["metrics"]["return_m"],
                        road_m=x["road_m"],
                        plowed_m=x["nearest_published_plowed_m"],
                        easement_pct=x["easement_pct"],
                    )
                )
    elif isinstance(dd.get("neighbors"), dict):
        neighbour = dd["neighbors"].get(
            "direct_neighbors",
            (
                len(dd["neighbors"].get("adjacent", []))
                if "adjacent" in dd["neighbors"]
                else "not recorded"
            ),
        )
    elif isinstance(dd.get("adjoining"), int):
        neighbour = dd["adjoining"]
    drafts = []
    for name in DRAFTS.get(s["county"], []) if k in TOP[:6] else []:
        doc = "docs/snowrecon_records_requests/" + name + ".md"
        assert doc in files("390")
        drafts.append(doc)
        refs[doc] = PINS["390"]
    if k.startswith("FSE-"):
        name = {
            "ID": "id-counties/ledger",
            "MT": "mt.ledger",
            "UT": "ut.ledger",
            "WA": "wa-north.ledger" if k == TOP[-2] else "wa-south.ledger",
        }[s["state"]]
        ref = {"ID": "388", "WA": "380" if k == TOP[-2] else "381"}.get(s["state"], "main")
        p = US + "fs-edge/" + name + ".json.gz"
        if p in files(ref):
            for cell in cite(p, ref):
                for block in cell["blocks"]:
                    if any(
                        x.get("snowrecon_id") == k and x.get("block_id") == block.get("block_id")
                        for x in cell["layouts"]
                    ):
                        s["adjacent_lots"] = {
                            pid: v["neighbors"]
                            for pid, v in block["lots"].items()
                            if "neighbors" in v and pid.split(":")[-1] in s["lots"]
                        }
                        if neighbour == "not recorded" and s["adjacent_lots"]:
                            neighbour = "adjoining ledger"
                        break
    if k == TOP[-1]:
        retry = cite("data/snowrecon_us_lewis_lidar.json", "381")
        s["pending_layouts"] = [
            dict(lots=x["lots"], reason=x["reason"], coarse=x["coarse"]) for x in retry["layouts"]
        ]
    if k == TOP[-2]:
        wa = cite("data/snowrecon_us_wa_north_follow.json", "380")
        s["coarse_subsets"] = len(wa["subsets_10m"])
        neighbour = "contiguity only, individual neighbours not recorded"
    s.update(
        legal=dd.get("legal_access", {}).get("status", "unknown"),
        winter=dd.get("winter_road_evidence", {}).get("status", "unknown"),
        owner_type=owner if owner in TYPES else "unknown",
        easement_pct=pct,
        easement_layers=layers,
        terms="unknown",
        listing=listing,
        listing_checked=listing not in ("unknown", "not_checked"),
        title_checked=checked,
        title="checked" if checked else "incomplete" if lots else "unknown",
        neighbours=neighbour,
        alternatives=alternatives,
        passing_improvement=any(x["proposal"] == "pass" for x in alternatives),
        drafts=drafts,
        pending=["UsaC easement and WA lidar (PR pending)"] if k in TOP[6:8] + TOP[-2:] else [],
    )


def line(s):
    result = s["verdict"].replace("_", " ")
    text = (", ".join(s["open_items"]) or s["reason"]).replace("lidar_unavailable", "lidar unavailable")
    if s["lidar"] == "weakened":
        text += f" · return {s['return_m']} m, {-s['return_margin_m']} m short, discretion only"
    return f"Evidence review · {result} · {text}"


def table(sites):
    lines = [
        "# US lead decisions",
        "",
        "The first table covers the requested sites. Lidar margins use the 150 m return minimum. A dash means no measurement. Percentages use the largest recorded overlay for the exact layout. A mapped overlap alone cannot establish a prohibition. A listing search without a match leaves sale status unknown. No decision changes a published tier. The appendix counts layouts and shadow comparisons separately, including overlapping parcels. Unknown fit statistics remain null.",
        "",
    ]
    for name, rule in RULES.items():
        lines.append(f"- **{name.replace('_',' ')}** — {rule}")
    lines += [
        "",
        "[Exact measurements and source revisions](../../data/snowrecon_us_lead_verdicts.json)",
        "",
    ]
    for top in [True, False]:
        if not top:
            lines += ["<details><summary>Other reviewed layouts and shadow comparisons</summary>", ""]
        lines += [
            "| Site | County | Lots | Return margin (m) | Steep review | Access | Winter | Easement % | Listing | Verdict | Open items |",
            "|---|---|---|---:|---|---|---|---:|---|---|---|",
        ]
        for s in sites:
            if (s["id"] in TOP) != top:
                continue
            short = lambda v: "—" if v is None else str(v)
            status = s["lidar"]
            steep = s["rule3"] if status == "confirmed_with_steep_review" else status.replace("_", " ")
            listing = (
                s["listing"].replace("no_listing_found_in_repo_sources", "no match").replace("_", " ")
            )
            requests = " ".join(
                f"[draft {i+1}](https://github.com/Horizon88/land-app/blob/{s['sources'][p]}/{p})"
                for i, p in enumerate(s["drafts"])
            )
            lines.append(
                "| "
                + " | ".join(
                    [
                        s["id"],
                        s["county"] + ", " + s["state"],
                        " + ".join(s["lots"]),
                        short(s["return_margin_m"]),
                        steep,
                        s["legal"],
                        s["winter"],
                        short(s["easement_pct"]),
                        listing,
                        s["verdict"],
                        (", ".join(s["open_items"]) or s["reason"]) + " " + requests,
                    ]
                )
                + " |"
            )
        lines += [""]
        if not top:
            lines += ["</details>", ""]
    return "\n".join(lines)


def render(sites):
    def encode(obj):
        return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2) + "\n"

    return {
        OUT: encode(dict(rules=RULES, inputs=PINS, sites=sites)),
        LINES: encode({s["id"]: line(s) for s in sites}),
        TABLE: table(sites),
    }


if __name__ == "__main__":
    # A caller can refresh only the revised source lanes. Record full SHAs in the output.
    import sys

    for arg in sys.argv[1:]:
        lane, ref = arg.split("=", 1)
        if lane not in PINS:
            raise ValueError(lane)
        PINS[lane] = git("rev-parse", "--verify", ref + "^{commit}").decode().strip()
    for p, text in render(build()).items():
        (ROOT / p).write_text(text)
