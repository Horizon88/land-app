"""Build Japan citations and reviewed facts offline, or verify primary sources online."""

import argparse
import hashlib
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

from snowrecon_story import ROOT, validate

NOTES = ROOT / "scripts/snowrecon_story_japan.json"
MANIFEST = ROOT / "scripts/snowrecon_story_sources.json"
FACTS = ROOT / "data/snowrecon_story_facts_jp.json"
WAY = "https://api.openstreetmap.org/api/0.6/way/{}/history.json"


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def history(raw, way):
    """Keep version identity and content, excluding worker, editor and changeset metadata."""
    versions = []
    for e in json.loads(raw)["elements"]:
        if e["type"] != "way" or e["id"] != int(way):
            raise ValueError("Unexpected OSM element")
        versions.append(
            dict(
                id=e["id"],
                version=e["version"],
                visible=e.get("visible", True),
                content=digest([e.get("nodes", []), e.get("tags", {})]),
            )
        )
    if not versions or len({v["version"] for v in versions}) != len(versions):
        raise ValueError("Missing or duplicate way versions")
    return sorted(versions, key=lambda x: x["version"])


def document(raw, url):
    if url.endswith(".pdf") or urlsplit(url).hostname == "raw.githubusercontent.com":
        return hashlib.sha256(raw).hexdigest(), {}
    from bs4 import BeautifulSoup

    page = BeautifulSoup(raw.decode("utf-8"), "html.parser")
    # Exclude trending lists, navigation and other unrelated page chrome.
    selector = {
        "ja.wikipedia.org": "#mw-content-text .mw-parser-output",
        "web.archive.org": "article .text",
        "tabiris.com": ".td-post-content",
        "prtimes.com": "#press-release-body",
        "lfb.mof.go.jp": "#contents",
    }.get(urlsplit(url).hostname)
    if selector:
        page = page.select_one(selector)
        if not page:
            raise ValueError(url)
    text = " ".join(page.get_text(" ", strip=True).split())
    if not text:
        raise ValueError(url)
    return digest(text), {"canonical": "article-text-v1"}


def wikidata(raw):
    rows = json.loads(raw)["results"]["bindings"]
    return sorted(
        [
            [
                r["item"]["value"].split("/")[-1],
                r["coord"]["value"],
                r.get("start", {}).get("value", ""),
                r.get("end", {}).get("value", ""),
            ]
            for r in rows
        ]
    )


def verify(notes, cache=None):
    """Recompute every document and history pin. Never refresh a dated search in place."""

    def response(url, key):
        if cache:
            return (cache / key).read_bytes()
        request = Request(
            url, headers={"User-Agent": "SnowRecon/1.0 (https://github.com/Horizon88/land-app)"}
        )
        for attempt, delay in enumerate((0.25, 2, 8)):
            time.sleep(delay)
            try:
                with urlopen(request, timeout=60) as r:
                    if r.status != 200:
                        raise ValueError(url)
                    return r.read()
            except OSError as exc:
                if attempt == 2 or (isinstance(exc, HTTPError) and exc.code < 500):
                    raise RuntimeError(f"Could not verify {url}") from exc

    for name, (url, _, expected, mode) in notes["documents"].items():
        if document(response(url, expected), url) != (expected, mode):
            raise ValueError("Document changed: " + name)
    if wikidata(response(notes["wikidata"]["url"], "wd")) != notes["wikidata"]["rows"]:
        raise ValueError("Wikidata projection changed")
    for way, versions in notes["histories"].items():
        actual = history(response(WAY.format(way), "jp_way" + way), way)
        if actual != versions:
            raise ValueError("Way history changed: " + way)


def build(notes, manifest):
    day = notes["day"]
    sources = {k: v for k, v in manifest["sources"].items() if not k.startswith("jp_")}

    def put(key, url, title, **fields):
        if key in sources or not key.startswith("jp_"):
            raise ValueError(key)
        sources[key] = dict(url=url, status=200, retrieved=day, title=title, **fields)

    for key, (url, title, sha, mode) in notes["documents"].items():
        put(key, url, title, sha256=sha, **mode)
    wd = notes["wikidata"]
    put("jp_wd", wd["url"], wd["title"], canonical="wikidata-v1", sha256=digest(wd["rows"]))
    for way, versions in notes["histories"].items():
        put(
            "jp_way" + way,
            WAY.format(way),
            "OSM • mapped feature history",
            canonical="osm-way-v1",
            sha256=digest(versions),
        )
    for key, (url, title, counts) in notes["searches"].items():
        if not counts or any(type(n) is not int or n < 0 for n in counts.values()):
            raise ValueError(key)
        put(key, url, title, snapshot=counts, snapshot_sha256=digest([url, day, counts]))

    plots = {}
    for pid, review in notes["reviews"].items():
        facts = {}
        for field, entry in review.items():
            if set(entry) == {"search"}:
                keys = notes["groups"][entry["search"]]
                facts[field] = dict(
                    unknown=True,
                    searched=[sources["jp_geo" + pid if k == "$geo" else k]["url"] for k in keys],
                )
                continue
            fact = {k: v for k, v in entry.items() if k != "refs"}
            citations = []
            for key, kind in entry["refs"]:
                src = sources[key]
                if "snapshot" in src:
                    raise ValueError("Search cannot substantiate a fact: " + pid)
                citations.append(
                    dict(url=src["url"], title=src["title"], retrieved=src["retrieved"], kind=kind)
                )
            facts[field] = dict(fact, sources=citations)
            for date_key in ("opened", "closed"):
                if date_key in fact:
                    facts[field][date_key] = facts[field].pop(date_key)
        validate(facts, sources)
        plots[pid] = facts
    return dict(manifest, sources=sources), dict(_schema=1, plots=plots)


def generate(check=False, live=False, cache=None):
    notes = json.loads(NOTES.read_bytes())
    if live or cache:
        verify(notes, cache)
    manifest, facts = build(notes, json.loads(MANIFEST.read_bytes()))
    for path, data in ((MANIFEST, manifest), (FACTS, facts)):
        raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
        if check:
            if path.read_bytes() != raw:
                raise ValueError("Regenerate " + path.name)
        else:
            path.write_bytes(raw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-live", action="store_true")
    mode.add_argument("--verify-cache", type=Path)
    args = parser.parse_args()
    generate(args.check, args.verify_live, args.verify_cache)
