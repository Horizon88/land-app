import snowrecon_us34_follow as f
from meter import WORK, guarded
import meter, requests, json, sys
from pathlib import Path

D = Path(__file__).parent
W = WORK / "or"


def get(url, params):
    r = guarded(url, params=params, timeout=45)
    r.raise_for_status()
    return r.content


def candidates():
    path = W / "OR.pbf"
    if not path.exists():
        import subprocess

        assert (
            int(
                subprocess.check_output(["df", "-k", "."], text=True)
                .splitlines()[-1]
                .split()[3]
            )
            > 7 * 2**20
        )
        with requests.get(f.base.pbf_url("OR"), stream=True, timeout=60) as r:
            print(r.status_code, r.headers.get("Content-Length"), flush=True)
            r.raise_for_status()
            with path.open("xb") as file:
                for chunk in r.iter_content(1024**2):
                    if (
                        file.tell()
                        + len(chunk)
                        + sum(int(p.read_text()) for p in WORK.rglob("bytes"))
                        >= 2**31
                    ):
                        raise RuntimeError("budget")
                    file.write(chunk)
        (W / "bytes").write_text(str(path.stat().st_size))
    rows = f.base.query(
        "OR", "TAXLOT", "TAXLOT IN (" + ",".join(map(repr, f.IDS["OR"])) + ")"
    )
    assert len(rows) == 5
    f.save(W / "OR.lots", {a["TAXLOT"]: f.sh.geometry.mapping(g) for a, g in rows})
    return f.references("OR")


URL = "https://data.oregon.gov/resource/tckn-sxa6.json"


def registry(names):
    terms = []
    for name in set(names):
        tokens = f.norm(name).split()
        if tokens:
            terms.append("upper(business_name) like '" + "%".join(tokens) + "%'")
    if not terms:
        return []
    rows = []
    while True:
        r = guarded(
            URL,
            params={
                "$select": "business_name,registry_number,entity_type,entity_of_record_name,entity_of_record_reg_number,associated_name_type,address,address_continued,city,state,zip",
                "$where": " OR ".join(terms),
                "$limit": 10000,
                "$offset": len(rows),
                "$order": ":id",
            },
            timeout=60,
        )
        if not r.ok:
            raise RuntimeError(r.status_code)
        batch = r.json()
        rows.extend(batch)
        if len(batch) < 10000:
            break
    return rows


def profiles(rows, names):
    result = {}
    wanted = {f.norm(n) for n in names}
    for row in rows:
        n = f.norm(row["business_name"])
        if n not in wanted:
            continue
        d = result.setdefault(
            row["registry_number"], dict(entity=n, parents=set(), addresses=set())
        )
        role = row["associated_name_type"]
        if role == "REGISTERED AGENT":
            continue
        if row.get("entity_of_record_name"):
            d["parents"].add(f.norm(row["entity_of_record_name"]))
        if role in ("MAILING ADDRESS", "PRINCIPAL PLACE OF BUSINESS") and all(
            row.get(k) for k in ("address", "city", "state", "zip")
        ):
            text = " ".join(
                [
                    row["address"],
                    row.get("address_continued") or "",
                    row["city"],
                    row["state"],
                    row["zip"][:5],
                ]
            )
            d["addresses"].add(f.postal(text.replace("#", " UNIT ")))
    return list(result.values())


def decide(owners, refs, expected):
    for a in owners:
        for b in refs:
            if a["entity"] == b["entity"]:
                return "match (entity)"
            if a["entity"] in b["parents"] or b["entity"] in a["parents"]:
                return "match (entity of record)"
            if a["addresses"] & b["addresses"]:
                return "match (address)"
    if not expected or {o["entity"] for o in owners} != set(expected):
        return "not_in_open_data"
    if not refs:
        return "not_checked (no candidate registrations)"
    return f"no_match (candidates {len(refs)})"


def main():
    W.mkdir(exist_ok=True)
    meter.WORK = f.base.W = f.W = W
    f.get = f.base.get = get
    names = f.references("OR") if (W / "OR.lots").exists() else candidates()
    rows = registry(names)
    refs = profiles(rows, names)
    print("candidates", len(names), len(refs), flush=True)
    file = D / "oregon.json"
    prior = (
        json.loads(file.read_text()) if file.exists() and "--resume" in sys.argv else {}
    )
    lots = prior["lots"] if prior.get("date") == "2026-12-31" else {}
    for lot in f.IDS["OR"]:
        if lot in lots and not lots[lot].startswith("not_checked"):
            continue
        try:
            owner = [f.norm(x) for x in f.holders("OR", lot)]
            if not owner or (lot == "1610000001011" and len(owner) != 2):
                raise ValueError()
            lots[lot] = decide(profiles(registry(owner), owner), refs, owner)
        except Exception as err:
            print(
                lot,
                type(err).__name__,
                getattr(getattr(err, "response", None), "status_code", None),
                flush=True,
            )
            lots[lot] = (
                "not_checked (dial.deschutes.org)"
                if isinstance(err, requests.HTTPError)
                else "not_checked (data.oregon.gov or DIAL)"
            )
    print(lots)
    (D / "oregon.json").write_text(
        json.dumps(dict(dataset="tckn-sxa6", date="2026-12-31", lots=lots), indent=2)
        + "\n"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as err:
        print(
            type(err).__name__,
            (
                err.args[0]
                if isinstance(err, RuntimeError) and isinstance(err.args[0], int)
                else "incomplete"
            ),
        )
        sys.exit(1)
