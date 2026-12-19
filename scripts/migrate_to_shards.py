"""One-time move from the monolithic docs/listings.json to docs/shards/.

  1. reads docs/listings.json (the committed file, before any shard exists)
  2. writes docs/shards/<country>.json (split into _01, _02... past
     shards.MAX_ROWS rows or shards.MAX_BYTES bytes) and docs/shards/manifest.json
  3. checks the shards hold exactly the same rows: same count, same rows per
     country and per src: tag, every row byte-identical
  4. rebuilds docs/top_picks.json (now committed) from the ranked rows
  5. untracks docs/listings.json (git rm --cached); the file stays on disk as
     the gitignored local copy scripts/shards.py keeps in step, unless --delete

Idempotent: once the shards exist it only re-checks them. Nothing is committed;
the caller commits docs/shards, docs/top_picks.json and the removal.

Usage: python3 scripts/migrate_to_shards.py [--delete] [--no-git]
"""
import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shards  # noqa: E402


def src(row):
    rb = row.get("rb") or ""
    return rb.split("+")[0] if isinstance(rb, str) and rb.startswith("src:") else ""


def fingerprint(rows):
    """Order-free identity of a row set: per-country and per-source counts, row bytes."""
    return (len(rows), Counter(r.get("cf") or None for r in rows), Counter(src(r) for r in rows),
            Counter(shards.row_line(r) for r in rows))


def verify(store, rows):
    got = store.load() if store.source() == "shards" else None
    if got is None:
        raise SystemExit("migrate: shards were not written")
    if fingerprint(got) != fingerprint(rows):
        a, b = fingerprint(rows), fingerprint(got)
        raise SystemExit(f"migrate: shards differ from listings.json ({a[0]} rows -> {b[0]}; "
                         f"countries {dict(a[1] - b[1]) or ''} {dict(b[1] - a[1]) or ''}; "
                         f"sources {dict(a[2] - b[2]) or ''} {dict(b[2] - a[2]) or ''})")
    m = store.manifest()
    for e in m["shards"]:
        size = (store.docs / e["path"]).stat().st_size
        if size != e["bytes"] or e["rows"] > store.max_rows or size > store.max_bytes:
            raise SystemExit(f"migrate: {e['path']} breaks the shard limits or the manifest ({e})")
    if m["total"] != len(rows):
        raise SystemExit(f"migrate: manifest total {m['total']} != {len(rows)}")
    return m


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def main(argv=None, store=None, use_git=True):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--delete", action="store_true", help="also delete the local docs/listings.json copy")
    ap.add_argument("--no-git", action="store_true", help="don't run git rm --cached")
    args = ap.parse_args(argv)
    store = store or shards.STORE
    use_git = use_git and not args.no_git

    if store.manifest() is None:
        if not store.legacy.exists():
            raise SystemExit(f"migrate: neither {store.legacy} nor {store.manifest_path} exists")
        with store.legacy.open(encoding="utf-8") as f:
            rows = json.load(f)
        if not isinstance(rows, list):
            raise SystemExit("migrate: listings.json is not a list of rows")
        print(f"migrate: {len(rows):,} rows from {store.legacy}", file=sys.stderr)
        # write_ranked ranks the rows (as clean_listings does), then writes the
        # shards and docs/top_picks.json; ranking only adds rank fields, so
        # verify against the rows it actually saved.
        from rank_listings import write_ranked
        if store is shards.STORE:
            write_ranked(rows, store.legacy)
        else:
            with store.locked():
                write_ranked_into(store, rows)
        rows_saved = rows
    else:
        print("migrate: shards already exist, re-checking them", file=sys.stderr)
        rows_saved = store.load()
    m = verify(store, rows_saved)
    print(f"migrate: {m['total']:,} rows in {len(m['shards'])} shards "
          f"({m['bytes'] / 2**20:.1f} MiB, largest {max(e['bytes'] for e in m['shards']) / 2**20:.1f} MiB)",
          file=sys.stderr)

    if use_git:
        root = store.docs.parent
        rel = str(store.legacy.relative_to(root))
        if git("ls-files", "--error-unmatch", rel, cwd=root).returncode == 0:
            r = git("rm", "--cached", "-q", "-f", rel, cwd=root)   # the file stays on disk
            if r.returncode:
                raise SystemExit(f"migrate: git rm --cached {rel} failed: {r.stderr.strip()}")
            print(f"migrate: untracked {rel} (kept on disk as the local copy)", file=sys.stderr)
        for path in ("docs/shards", "docs/top_picks.json"):
            if (root / path).exists():
                git("add", path, cwd=root)
    if args.delete:
        store.legacy.unlink(missing_ok=True)
        store.state_path.unlink(missing_ok=True)
        print(f"migrate: deleted {store.legacy}", file=sys.stderr)
    return m


def write_ranked_into(store, rows):
    """write_ranked for a Store outside the repo (tests): ranks, saves shards, writes the preview."""
    from rank_listings import prepare_feeds
    preview = prepare_feeds(rows)
    store.save(rows)
    (store.docs / "top_picks.json").write_text(
        json.dumps(preview, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
