"""Move docs/listings.json to per-country shards without changing a single row.

Usage: python3 scripts/migrate_to_shards.py [--delete] [--no-git]

Verify the inventory before staging the shards, preview and monolith removal.
Retries check the original committed monolith or the pre-write digest saved
locally for an uncommitted source. --delete removes the local copy only when it
matches the published shards row for row. Nothing is committed by this script.
"""
import argparse
import hashlib
import json
import subprocess
import sys

if __package__:
    from . import shards, rank_listings
else:
    import shards, rank_listings


def fingerprint(rows):
    """Order-independent multiset digest, including duplicates and every field."""
    hashes = sorted(hashlib.sha256(shards.row_line(r).encode()).digest() for r in rows)
    return hashlib.sha256(b"".join(hashes)).hexdigest()


def verify(store, rows):
    """Compare against an independent input, never an automatically refreshed mirror."""
    manifest, _ = verified_snapshot(store, fingerprint(rows))
    return manifest


def verified_snapshot(store, expected):
    m = store.manifest()
    if m is None:
        raise SystemExit("migrate: shards were not written")
    published = store.read_parts(m)
    if fingerprint(published) != expected:
        raise SystemExit("migrate: shards differ from the original listings.json")
    for e in m["shards"]:
        if e["rows"] > store.max_rows or e["bytes"] > store.max_bytes:
            raise SystemExit(f"migrate: {e['path']} exceeds shard limits")
    return m, published


def git(root, *args):
    result = subprocess.run(["git", *args], cwd=root, capture_output=True)
    if result.returncode:
        raise SystemExit(f"migrate: git {args[0]} failed: {result.stderr.decode().strip()}")
    return result.stdout


def original_blob(root, rel):
    # HEAD is still available after git rm --cached. An unborn repo may have
    # only an index, e.g. a scratch clone built for an offline migration.
    if git(root, "rev-list", "--all", "--max-count=1").strip():
        if git(root, "ls-tree", "HEAD", "--", rel):
            return git(root, "show", "HEAD:" + rel)
    if git(root, "ls-files", "--", rel):
        return git(root, "show", ":" + rel)
    return None


def stage(root, rel, m):
    # Never stage a deletion before every replacement is in the index.
    git(root, "add", "--", "docs/shards", "docs/top_picks.json")
    paths = ["docs/shards/manifest.json", "docs/top_picks.json"]
    paths.extend("docs/" + e["path"] for e in m["shards"])
    git(root, "ls-files", "--error-unmatch", "--", *paths)
    git(root, "diff", "--quiet", "--", "docs/shards", "docs/top_picks.json")
    if git(root, "ls-files", "--", rel):
        git(root, "rm", "--cached", "-q", "--", rel)


def main(argv=None, store=None, use_git=True):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--delete", action="store_true", help="also delete the local docs/listings.json copy")
    ap.add_argument("--no-git", action="store_true", help="verify locally without using git")
    args = ap.parse_args(argv)
    store = store or shards.STORE
    use_git = use_git and not args.no_git
    root = store.docs.parent
    rel = store.legacy.relative_to(root).as_posix()
    receipt = store.docs / ".listings_migration.sha256"
    with store.locked():
        blob = original_blob(root, rel) if use_git else None
        first = store.manifest() is None
        if first:
            if not store.legacy.exists():
                raise SystemExit("migrate: missing source listings.json")
            rows = json.loads(store.legacy.read_bytes())
            if not isinstance(rows, list) or not rows:
                raise SystemExit("migrate: expected a non-empty listings array")
            expected = fingerprint(rows)
            if blob is not None and fingerprint(json.loads(blob)) != expected:
                raise SystemExit("migrate: local inventory differs from git, refusing migration")
            # Preserve a pre-write identity even when no Git history is available.
            shards._atomic_write(receipt, expected.encode())
            store.save(rows, refresh_mirror=False)  # leave the source intact through staging
        elif blob is not None:
            expected = fingerprint(json.loads(blob))
        elif receipt.exists():
            expected = receipt.read_text().strip()
        else:
            raise SystemExit("migrate: no independent source for verification")
        # Always rank the disposable readback in manifest order. On retries with
        # only a digest, the original cross-country ordering is unavailable.
        m, published = verified_snapshot(store, expected)
        if args.delete and store.legacy.exists():
            # The local copy may carry edits made after the shards were written
            # (load() then prefers it). Only delete an exact copy of the shards.
            try:
                local = fingerprint(json.loads(store.legacy.read_bytes()))
            except ValueError:
                local = None
            if local != fingerprint(published):
                raise SystemExit(f"migrate: {store.legacy} differs from the published shards, kept it for "
                                 "reconciliation (fold it in with scripts/shards.py sync, then retry)")
        preview = store.docs / "top_picks.json"
        feed = rank_listings.prepare_feeds(published)
        shards._atomic_write(preview, shards.row_line(feed).encode())
        if use_git:
            stage(root, rel, m)
        if args.delete:
            store.legacy.unlink(missing_ok=True)
            store.state_path.unlink(missing_ok=True)
        largest = max(e["bytes"] for e in m["shards"])
        print(f"migrate: verified {m['total']:,} rows in {len(m['shards'])} shards "
              f"(largest {largest / 2**20:.1f} MiB)", file=sys.stderr)
        return m


if __name__ == "__main__":
    main()
