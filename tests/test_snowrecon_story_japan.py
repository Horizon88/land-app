import json
from pathlib import Path
import re
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_story_japan as jp


def test_japan_regenerates_without_previous_japan_outputs():
    jp.generate(check=True)
    manifest = json.loads(jp.MANIFEST.read_bytes())
    base = {k: v for k, v in manifest["sources"].items() if not k.startswith("jp_")}
    notes = json.loads(jp.NOTES.read_bytes())
    rebuilt, facts = jp.build(notes, {"sources": base})
    assert rebuilt["sources"] == manifest["sources"]
    assert facts == json.loads(jp.FACTS.read_bytes())
    assert len(facts["plots"]) == 365
    assert len(rebuilt["sources"]) - len(base) == 660
    assert len(notes["histories"]) == 148
    assert len(notes["wikidata"]["rows"]) == 384
    assert len(notes["documents"]) == 55
    for pid, status in (("HON-013", "suspended"), ("HON-018", "closed")):
        use = facts["plots"][pid]["current_use"]
        assert use["value"] == status and use["sources"][0]["kind"] in ("operator", "municipal")


def test_history_drops_worker_but_detects_content_change():
    notes = json.loads(jp.NOTES.read_bytes())
    way = next(iter(notes["histories"]))
    element = dict(type="way", id=int(way), version=1, tags={"aerialway": "disused"})
    response = dict(generator="worker-a", elements=[element])
    first = jp.history(json.dumps(response), way)
    response["generator"] = "worker-b"
    element["visible"] = True
    assert first == jp.history(json.dumps(response), way)
    element["tags"].clear()
    assert first != jp.history(json.dumps(response), way)
    response["elements"].append(element)
    with pytest.raises(ValueError):
        jp.history(json.dumps(response), way)


def test_snapshots_match_published_counts_and_cannot_support_claims():
    notes = json.loads(jp.NOTES.read_bytes())
    log = (jp.ROOT / "docs/evidence/site_story_jp/README.md").read_text()
    expected = {}
    for url, count, hits in re.findall(r"\[news\]\(([^)]+)\) (\d+) / (\d+)", log):
        expected[url] = dict(items=int(count), term_hits=int(hits))
    for url, count in re.findall(r"\[ja\]\(([^)]+)\) (\d+)", log):
        expected[url] = dict(features=int(count))
    assert len(expected) == 454
    for key in ("jp_bit", "jp_ksi"):
        expected[notes["searches"][key][0]] = dict(town_text_hits=0)
    sources = {k: v for k, v in json.loads(jp.MANIFEST.read_bytes())["sources"].items() if k.startswith("jp_")}
    assert {s["url"]: s["snapshot"] for s in sources.values() if "snapshot" in s} == expected
    for s in sources.values():
        if "snapshot" in s:
            assert "sha256" not in s
            assert s["snapshot_sha256"] == jp.digest([s["url"], s["retrieved"], s["snapshot"]])
    notes["reviews"]["HON-010"]["resort"]["refs"] = [["jp_ksi", "state"]]
    with pytest.raises(ValueError, match="Search cannot substantiate"):
        jp.build(notes, {"sources": sources})


def test_revision_hash_ignores_page_chrome():
    page = b'<div id="mw-content-text"><div class="mw-parser-output">article</div></div>'
    url = json.loads(jp.NOTES.read_bytes())["documents"]["jp_rev105050245"][0]
    assert jp.document(page, url) == jp.document(page + b"<footer>new</footer>", url)
    assert jp.document(page, url) != jp.document(page.replace(b"article", b"changed"), url)


def test_naeba_sidebar_is_not_article_evidence():
    url = json.loads(jp.NOTES.read_bytes())["documents"]["jp_naeba"][0]
    article = b'<div class="td-post-content">article</div>'
    assert jp.document(article, url) == jp.document(article + b"<aside>new</aside>", url)
    with pytest.raises(ValueError):
        jp.document(b"<aside>article removed</aside>", url)
