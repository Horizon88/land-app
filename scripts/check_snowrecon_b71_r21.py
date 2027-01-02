"""Offline controls, privacy and completeness checks for the cached Honshu lane."""

import re, json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from snowrecon_b71_r21_page import P, render
from snowrecon_dossiers import SOURCES, OUT, honshu20
from check_snowrecon_privacy import check_dossiers


def load(p):
    return json.loads(Path(p).read_bytes())


def check():
    stamp = sha256()
    for p in [P.with_suffix(".html"), P]:
        raw = p.read_bytes()
        stamp.update(raw)
        assert not re.search(
            r"所有者|氏名|住所|登記名義|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|data:image",
            raw.decode(),
            re.I,
        )
    assert stamp.hexdigest() == "289ec0918cd078bda53000f22d354ce75f5b436d4a3ae5314082925c2926848d"
    z = load(P)
    html = P.with_suffix(".html").read_text()
    assert html == render(z)
    cards = load("docs/snowrecon_peaks_honshu.json")
    assert len(cards) == 11 and len(z["peaks"]["rows"]) == 4
    seen = set()
    last = 0
    for r in z["sources"]:
        assert r["free"] >= 6 * 2**30 and r["time"] - last >= 1
        last = r["time"]
        host = r["url"].split("/")[2]
        assert host not in seen
        if r.get("status") in (403, 429):
            seen.add(host)
    assert len(z["sources"]) <= 60
    assert z["scope"]["intersection"] == 0 and z["scope"]["remoteCount"] == 12
    assert z["scope"]["pin"] == "84f8717a2a3f7dd37767750c064e8aa6b43d1a20ab60c102f8d574750ad60cdd"
    old = load("docs/snowrecon_b71_r19.json")
    last = load("docs/snowrecon_b71_r20.json")
    for h, x in z["peaks"]["rows"].items():
        d = z["sites"][h]
        assert x["top"] == d["lift"]["line"][-1]
        assert d["town"] in ("02321", "06322", "15225")
        assert (
            dict(next(t for t in old["packet"][d["town"]]["drawings"] if t["id"] == h), town=d["town"])
            == d
        )
        if d["gap"]:
            assert d["gap"] == 0.8052340839412295 and d["base"]["cm"] >= d["base"]["required"]
            assert d["median"] >= 145 and d["p25"] >= 130
        card = cards["D-b71_r21-" + h]
        assert cards["D-b71_r19-" + h] == card
        if x["peak"]:
            peak = x["peak"]
            assert peak["end"] <= 10 or (peak["m"] <= 5000 and peak["delta"] <= 45)
            assert peak["node"] == card["peak"]["node"]
        if d["town"] == "02321":
            assert peak["natural"] == "volcano" and peak["node"] == 4382929357
            assert peak["name"] == "岩木山" and peak["published"] == "1624.62"
            assert abs(peak["m"] - 4762.19) < 0.01 and peak["delta"] <= 45
            assert any(t["name"] == "鳥海山" and t["delta"] <= 45 for t in x["candidates"])
            assert card["peak"] == peak and len(card["photos"]) == 2
            assert card["status"] == "verified"
            for t in card["photos"]:
                assert "Iwaki" in t["title"] and t["credit"]
                assert t["licence"] in ["CC BY-SA 3.0", "CC BY-SA 4.0"]
                assert any(r["url"] == t["url"] and r.get("sha256") == t["sha256"] for r in z["sources"])
        elif h.startswith("f226383c"):
            assert len(card["photos"]) == 3 and card["peak"]["name"] == "守門岳"
            for t in card["photos"]:
                assert t["credit"] and t["licence"] in ["CC BY-SA 3.0", "CC BY-SA 4.0"]
                assert "守門岳" in t["title"] and t["page"].startswith(
                    "https://commons.wikimedia.org/wiki/File:"
                )
                assert any(r["url"] == t["url"] and r["sha256"] == t["sha256"] for r in z["sources"])
        else:
            assert not card["photos"] and card["status"] == "unknown"
    for h, t in last["proofs"]["results"].items():
        d = z["sites"][h]
        assert (
            d["median"] == 192.43023929196528
            and d["gap"] == 0
            and d["verdict"] == "road review · no lead"
        )
        assert d["distance"] == t["distance"] > 1000 and d["penalty"] == d["distance"] - 1000
    c = z["corridor"]
    assert len(c["land"]) == 33 and len(c["missing"]) == 30 and len(c["road"]) == 45
    for r in c["land"].values():
        assert not r["inside"] and not r["buildings"][0]
        for x in r["land"]["clips"].values():
            assert x["accepted"] == (max(x["width_m"], x["depth_m"]) <= 5)
    assert len(c["groups"]) == 3671
    for lots, parts, reasons, outcome in c["groups"]:
        assert (
            1 <= len(lots) <= 5
            and parts
            and reasons
            and outcome in ("no start", "terrain miss", "unresolved corridor")
        )
    trials = [r["trial"] for r in c["shapes"].values() if "trial" in r]
    assert Counter(t["reason"] for t in trials) == dict(cross=1497, pitch=745, gain=3, length=2)
    assert {i for t in trials for i in t["starts"]} == set(range(4242))
    assert all(t[2] <= 1000 and t[-1] for t in c["reach"])
    assert min(t["proof"]["m"] for t in c["routes"]["rows"]) == 473.78633930745355
    assert len(c["routes"]["rows"]) == 55 and all(
        t["proof"]["exact"] and t["avoid"] and not t["avoid"]["hits"] and not t["avoid"]["parcels"]
        for t in c["routes"]["rows"]
    )
    assert set(i for i, t in z["sets"].items() if t["belt"] == "new") == {
        i for i, t in last["outcomes"].items() if t["verdict"] == "unresolved (void)"
    }
    assert not z["sets"].keys() & old["outcomes"]["unresolved (void)"].keys()
    assert Counter(t["belt"] for t in z["sets"].values()) == dict(new=139, Iwate=561, north=5302)
    assert all(
        not i.startswith("01") and t["verdict"] == "unresolved (no void-free route)"
        for i, t in z["sets"].items()
    )
    assert {h for t in z["sets"].values() for h in t["parts"]} == z["trials"].keys()
    for r in z["trials"].values():
        assert not r["town"].startswith("01") and 1 <= len(r["group"]) <= 5 and 0 <= r["share"] <= 1
        if "valid" in r:
            assert r["share"] == r["valid"] / r["pixels"]
    native = [t for r in z["trials"].values() for t in r["parts"] if "verdict" in t]
    assert Counter(t["verdict"] for t in native) == {"fail": 2261, "unresolved (void)": 1340}
    assert len(native) + len(trials) + len(z["frontier"]) < 40000
    assert len(z["frontier"]) == 20 and all(
        len(t["replay"]) == 64 and len(t["travel"]) == 7 for t in z["frontier"]
    )
    check_dossiers()
    name = "b71_r21"
    assert load(OUT / "reports.json")[name] == name
    targets = load(OUT / "targets.json")["targets"]
    records = load(OUT / (name + ".json"))
    assert len(records) == 27 and records == honshu20(SOURCES[name])
    for row in records:
        uid = "D-" + name + "-" + row["id"]
        assert (
            targets[uid] == "dossier-" + name
            and f"index.html?plot={uid}#snowrecon-dossier-{name}" in html
        )
    print("Honshu 21 · 4 peaks checked, 3671 sets, 6002 holds, 20 replays, 27 map links and privacy OK")


if __name__ == "__main__":
    check()
