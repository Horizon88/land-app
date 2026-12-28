"""Gate-away rotation across fresh refresh checkouts, without network access."""
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

from scripts import italy_homes as it

TURIN = "properties/piedmont/turin"
NEXT = "properties/piedmont/cuneo"
CURSOR = it.CURSOR.resolve().relative_to(Path(it.ROOT).resolve())


def listing(town):
    ref = {"alpha": 1, "beta": 2, "gamma": 3}[town.split("/")[-1]]
    return dict(cf="Italy", rb=it.SRC, u=f"{it.BASE}/{town}/id/{ref}", lat=45 + ref / 100, lon=7,
                lp="100000", t="chalet", living_m2=120, plot_m2=1500, beds=3)


def inventory(root, town):
    docs = root / "docs"
    docs.mkdir(parents=True)
    store = it.shards.Store(docs)
    store.save([listing(town)])
    return store


def crawl(root, slugs, expire=None, **limits):
    visited = []
    towns = [f"{TURIN}/{slug}" for slug in slugs]

    def scrape(town, *args):
        visited.append(town)
        if town == expire:
            raise it.BudgetExpired
        return [listing(town)], it.Coverage.COMPLETE, 1

    with patch.multiple(it, PATH=str(root / "docs/listings.json"), SEARCHES=[TURIN, NEXT],
                        scrape_town=scrape), patch.object(it, "province_towns", return_value=towns) as lookup, \
            patch.object(it.subprocess, "run"):  # skip distance enrichment
        it.main(cursor=root / CURSOR, **limits)
    assert [call.args[0] for call in lookup.call_args_list] == [TURIN]
    return visited


def test_shard_refresh_resumes_in_fresh_checkout(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    alpha, beta, gamma = [f"{TURIN}/{s}" for s in ("alpha", "beta", "gamma")]
    store = inventory(first, beta)
    assert crawl(first, ["alpha", "beta", "gamma"], expire=beta, budget_minutes=5) == [alpha, beta]
    assert json.loads((first / CURSOR).read_text()) == {"province": TURIN, "town": "beta"}
    assert store.load() == [listing(beta), listing(alpha)]

    # Export only the paths staged by an inventory refresh, with no local caches.
    subprocess.run(["git", "init", "-q"], cwd=first, check=True)
    subprocess.run(["git", "add", "-A", "--", "docs/shards"], cwd=first, check=True)
    subprocess.run(["git", "checkout-index", "--all", f"--prefix={second}/"], cwd=first, check=True)
    # A newly inserted earlier town must not move the checkpoint back.
    assert crawl(second, ["a", "alpha", "beta", "gamma"], max_searches=1) == [beta, gamma]
    assert json.loads((second / CURSOR).read_text()) == {"province": NEXT}
    assert it.shards.Store(second / "docs").load() == [listing(alpha), listing(beta), listing(gamma)]


def test_refresh_stages_cursor_without_interrupted_write(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_bytes((Path(it.ROOT) / ".gitignore").read_bytes())
    cursor = tmp_path / CURSOR
    it.write_cursor(cursor, 0)
    leftover = cursor.parent / ".cursor-interrupted" / "pending"
    leftover.parent.mkdir()
    leftover.write_text("partial")
    subprocess.run(["git", "add", "docs/"], cwd=tmp_path, check=True)
    staged = subprocess.check_output(["git", "ls-files"], cwd=tmp_path, text=True)
    assert staged.splitlines() == [CURSOR.as_posix()]


def test_oversized_town_does_not_pin_rotation_or_drop_rows(tmp_path):
    beta, gamma = f"{TURIN}/beta", f"{TURIN}/gamma"
    store = inventory(tmp_path, beta)
    for _ in range(2):
        assert crawl(tmp_path, ["beta", "gamma"], expire=beta, max_searches=1) == [beta]
        assert store.load() == [listing(beta)]
    assert crawl(tmp_path, ["beta", "gamma"], max_searches=1) == [gamma]
    assert listing(beta) in store.load()


def test_province_lookup_timeout_keeps_saved_town(tmp_path):
    store = inventory(tmp_path, f"{TURIN}/beta")
    cursor = tmp_path / CURSOR
    cursor.parent.mkdir()
    saved = {"province": TURIN, "town": "beta"}
    cursor.write_text(json.dumps(saved))
    with patch.multiple(it, PATH=str(store.legacy), SEARCHES=[TURIN, NEXT]), \
            patch.object(it, "province_towns", side_effect=it.BudgetExpired):
        it.main(cursor=cursor, budget_minutes=5)
    assert json.loads(cursor.read_text()) == saved


def test_disappeared_checkpoint_uses_next_slug(tmp_path):
    inventory(tmp_path, f"{TURIN}/alpha")
    cursor = tmp_path / CURSOR
    cursor.parent.mkdir()
    cursor.write_text(json.dumps({"province": TURIN, "town": "beta"}))
    assert crawl(tmp_path, ["alpha", "gamma"], max_searches=1) == [f"{TURIN}/gamma"]


def test_read_cursor_missing_legacy_and_invalid(tmp_path):
    cursor = tmp_path / "cursor"
    assert it.read_cursor(cursor) == (0, None)
    cursor.write_text("45")
    assert it.read_cursor(cursor) == (45, None)
    for bad in ("{", "[]", '{"province":"removed"}', '{"province":"properties/piedmont/turin","town":"?q"}'):
        cursor.write_text(bad)
        assert it.read_cursor(cursor) == (0, None)
