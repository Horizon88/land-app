"""Per-country listing shards: the storage behind the old docs/listings.json.

One file per country keeps every committed file far below GitHub's 100 MiB
push limit as the catalogue grows:

  docs/shards/<country_slug>.<sha256>.json           a country under the limits below
  docs/shards/<country_slug>_01.<sha256>.json, ...   a country split into parts
  docs/shards/manifest.json                 every shard: path, cf, rows, bytes, tier, plus the total

A shard is a JSON array with one row per line (small git deltas). A country is
split when a part would pass MAX_ROWS rows or MAX_BYTES bytes; parts keep the
input row order, so a split never reorders rows.

Most scripts never call this module directly. They pass the old path to
read_json() / write_json(), which use the shards when the path is a store's
listings.json and plain JSON for any other file (staging files, test fixtures):

    rows = shards.read_json(PATH)        # PATH = docs/listings.json
    shards.write_json(PATH, rows)

Legacy mirror: docs/listings.json itself becomes a gitignored local copy of the
shards, rewritten on every save for scripts that still open the file directly.
If a script writes the file, the next
load notices (the copy no longer matches what we wrote and is newer than the
manifest) and uses it; the next save folds it back into the shards. Set
LAND_LISTINGS_MIRROR=0 to stop writing the copy.

CLI:
  python3 scripts/shards.py status        manifest summary
  python3 scripts/shards.py materialize   write the legacy copy from the shards
  python3 scripts/shards.py sync          fold a directly edited legacy copy back into the shards
"""
import fcntl
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import unicodedata
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SCHEMA = "listings_shards_v1"
MAX_ROWS = 25_000
MAX_BYTES = 25 * 1024 * 1024
TIER_DEFAULT = 2   # countries missing from tax_tiers.json, as in tax_tiers.js


def slug(cf):
    """'Saint Barthélemy' -> 'saint_barthelemy'; no country -> 'unknown'."""
    text = unicodedata.normalize("NFKD", str(cf or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "unknown"


def row_line(row):
    return json.dumps(row, ensure_ascii=False, separators=(",", ":"))


def split_rows(rows, max_rows=MAX_ROWS, max_bytes=MAX_BYTES):
    """Cut one country's rows into consecutive parts under both limits."""
    # encode_part: "[\n" + rows joined by ",\n" + "\n]\n" = 3 bytes plus each row and its 2-byte separator
    parts, part, size = [], [], 3
    for row in rows:
        line = row_line(row)
        n = len(line.encode()) + 2  # ",\n"
        if part and (len(part) >= max_rows or size + n > max_bytes):
            parts.append(part)
            part, size = [], 3
        part.append(line)
        size += n
    if part or not parts:
        parts.append(part)
    return parts


def encode_part(lines):
    return ("[\n" + ",\n".join(lines) + "\n]\n" if lines else "[]\n").encode()


_UMASK = os.umask(0)
os.umask(_UMASK)


def _atomic_write(path, data):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="." + path.name + ".")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o666 & ~_UMASK)   # mkstemp makes 0600; served and committed files are 0644
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _stat_key(path):
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return None
    return [st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_dev]


def mirror_enabled():
    return os.environ.get("LAND_LISTINGS_MIRROR", "1") not in ("0", "false", "no", "")


# One process lock across nested store calls: flock locks belong to the open
# file, so a second flock on a new descriptor would deadlock the same process.
_held = threading.local()


def _summary(entries):
    by_country = {}
    for e in entries:
        c = by_country.setdefault(e["cf"] or "", {"rows": 0, "bytes": 0, "tier": e["tier"], "shards": []})
        c["rows"] += e["rows"]
        c["bytes"] += e["bytes"]
        c["shards"].append(e["path"])
    return {
        "total": sum(e["rows"] for e in entries),
        "bytes": sum(e["bytes"] for e in entries),
        "tiers": {str(t): sum(e["rows"] for e in entries if e["tier"] == t) for t in (1, 2)},
        "countries": by_country,
    }


class Store:
    """The shards of one docs directory (the repo's, or a test's)."""

    def __init__(self, docs=DOCS, max_rows=MAX_ROWS, max_bytes=MAX_BYTES):
        self.docs = Path(docs)
        self.dir = self.docs / "shards"
        self.manifest_path = self.dir / "manifest.json"
        self.legacy = self.docs / "listings.json"
        self.state_path = self.docs / ".listings_mirror.json"
        self.max_rows, self.max_bytes = max_rows, max_bytes

    # ── locking ───────────────────────────────────────────────────────
    @contextmanager
    def locked(self, *, blocking=True):
        """Exclusive lock on the docs directory (the inode edit_listings always locked)."""
        key = str(self.docs.resolve())
        held = getattr(_held, "dirs", None)
        if held is None:
            held = _held.dirs = Counter()
        if held[key]:
            held[key] += 1
            try:
                yield
            finally:
                held[key] -= 1
            return
        fd = os.open(self.docs, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
            held[key] += 1
            try:
                yield
            finally:
                held[key] -= 1
        finally:
            os.close(fd)

    # ── reading ───────────────────────────────────────────────────────
    def manifest(self):
        """The manifest, or None before the first save / migration."""
        try:
            with self.manifest_path.open(encoding="utf-8") as f:
                m = json.load(f)
        except FileNotFoundError:
            return None
        if not isinstance(m, dict) or m.get("schema") != SCHEMA or not isinstance(m.get("shards"), list):
            raise ValueError("invalid shard manifest")
        seen = set()
        for e in m["shards"]:
            if not isinstance(e, dict) or not {"path", "cf", "rows", "bytes", "tier", "slug"} <= e.keys():
                raise ValueError("incomplete shard entry")
            path = e["path"]
            if (path in seen or not re.fullmatch(r"shards/[a-z0-9_]+\.[0-9a-f]{64}\.json", path)
                    or type(e["rows"]) is not int or not 0 < e["rows"] <= m["max_rows"]
                    or type(e["bytes"]) is not int or not 0 < e["bytes"] <= m["max_bytes"]):
                raise ValueError(f"invalid shard entry: {path}")
            seen.add(path)
        if any(m.get(k) != v for k, v in _summary(m["shards"]).items()):
            raise ValueError("shard manifest totals or country entries disagree")
        return m

    def _part_bytes(self, entry):
        path = self.docs / entry["path"]
        try:
            data = path.read_bytes()
        except FileNotFoundError as exc:
            # A missing part is never the same as a missing optional inventory.
            raise ValueError(f"missing shard: {path}") from exc
        if len(data) != entry["bytes"] or hashlib.sha256(data).hexdigest() != path.stem.split(".")[-1]:
            raise ValueError(f"shard size or digest mismatch: {path}")
        return data

    def read_parts(self, manifest, want=None):
        """Read a locked snapshot directly, bypassing the compatibility mirror."""
        rows = []
        for e in manifest["shards"]:
            if want is not None and e["cf"] not in want:
                continue
            part = json.loads(self._part_bytes(e))
            if (not isinstance(part, list) or len(part) != e["rows"] or
                    any(not isinstance(r, dict) or (r.get("cf") or None) != e["cf"] for r in part)):
                raise ValueError(f"shard contents disagree with manifest: {e['path']}")
            rows.extend(part)
        return rows

    def fingerprint(self):
        """Changes whenever anyone rewrites the shards, or edits the legacy file directly.

        Our own refresh of the legacy copy (load() after a git pull) leaves it alone."""
        m = self.manifest()
        if m is not None:
            return (_stat_key(self.manifest_path), self._mirror_edited() and _stat_key(self.legacy),
                    [_stat_key(self.docs / e["path"]) for e in m["shards"]])
        return None, _stat_key(self.legacy)

    def _state(self):
        try:
            state = json.loads(self.state_path.read_text())
            return state if isinstance(state, dict) else {}
        except (FileNotFoundError, ValueError):
            return {}

    def _mirror_edited(self):
        """True when the legacy copy was written by someone else after our last save."""
        mirror, manifest = _stat_key(self.legacy), _stat_key(self.manifest_path)
        if mirror is None or manifest is None or mirror[2] <= manifest[2]:
            return False   # no copy, or the shards are newer (a later save, or a git pull)
        state = self._state()
        if state.get("mirror") == mirror:
            return False
        # A crash between the two renames (or a pull) may leave an older
        # generation on disk. Never sync edits based on that stale copy.
        if "manifest" in state and state["manifest"] != manifest:
            # The mirror rename may have succeeded and only its receipt failed.
            # Recover only the exact snapshot we checked, never a concurrent edit.
            with self.locked():
                try:
                    rows = json.loads(self.legacy.read_bytes())
                except ValueError as exc:
                    raise StaleInventory("unreadable mirror from an older manifest") from exc
                if rows != self.read_parts(self.manifest()):
                    raise StaleInventory("edited listings mirror belongs to an older manifest")
                if (mirror, manifest) != (_stat_key(self.legacy), _stat_key(self.manifest_path)):
                    raise StaleInventory("inventory changed during mirror recovery")
                try:
                    self._write_state(mirror, manifest)
                except OSError as exc:
                    # The verified inventory remains readable on a full disk.
                    print(f"shards: could not repair {self.state_path}: {exc}", file=sys.stderr)
                return False
        return True

    def _mirror_current(self):
        state = self._state()
        return (state.get("mirror") == _stat_key(self.legacy) is not None
                and state.get("manifest") == _stat_key(self.manifest_path))

    def source(self):
        """Where load() reads from: 'shards', 'legacy' or None (no data at all)."""
        if self.manifest_path.exists():
            return "legacy" if self._mirror_edited() else "shards"
        if self.state_path.exists() or any(self.dir.glob("*.json")):
            raise ValueError(f"missing shard manifest: {self.manifest_path}")
        return "legacy" if self.legacy.exists() else None

    def load(self, countries=None):
        """All rows (or only `countries`), country by country in manifest order."""
        with self.locked():
            return self._load(None if countries is None else set(countries))

    def _load(self, want):
        src = self.source()
        if src is None:
            raise FileNotFoundError(f"no listings: neither {self.manifest_path} nor {self.legacy}")
        if src == "legacy":
            if self.manifest_path.exists():
                self.read_parts(self.manifest())
                print(f"shards: {self.legacy} was edited directly, reading it instead of the shards",
                      file=sys.stderr)
            with self.legacy.open(encoding="utf-8") as f:
                rows = json.load(f)
            return rows if want is None else [r for r in rows if r.get("cf") in want]
        rows = self.read_parts(self.manifest(), want)
        if want is None and mirror_enabled() and not self._mirror_current():
            # new shards (a git pull, a fresh clone): bring the copy direct readers use up to date
            try:
                self._write_mirror(rows)
            except OSError as e:
                print(f"shards: could not refresh {self.legacy}: {e}", file=sys.stderr)
        return rows

    def counts(self):
        """{country: rows} from the manifest without reading any shard."""
        m = self.manifest()
        if m is None or self.source() != "shards":
            return Counter(r.get("cf") for r in self.load())
        return Counter({cf: c["rows"] for cf, c in m["countries"].items()})

    # ── writing ───────────────────────────────────────────────────────
    def tiers(self):
        try:
            with (self.docs / "tax_tiers.json").open(encoding="utf-8") as f:
                snapshot = json.load(f)
            countries = snapshot.get("countries") or {}
            if snapshot.get("schema") == "tax_tiers_v1" and "tier1_islands" not in snapshot:
                # Apply new island overrides until the next generated tax tier snapshot.
                if __package__:
                    from .tax_tiers import TIER1_ISLANDS
                else:
                    from tax_tiers import TIER1_ISLANDS
                for cf in TIER1_ISLANDS:
                    if cf not in snapshot.get("owner_tier2", []):
                        countries[cf] = {"tier": 1}
        except (FileNotFoundError, ValueError):
            countries = {}
        return lambda cf: (countries.get(cf) or {}).get("tier", TIER_DEFAULT)

    def save(self, rows, countries=None, allow_empty=False, *, refresh_mirror=True):
        """Replace every shard with `rows`, or only the shards of `countries`.

        A partial save must only carry rows of those countries: the other
        countries' shards stay as they are. Saving no rows at all over a
        non-empty inventory is refused (a failed read that fell back to [])
        unless allow_empty."""
        with self.locked():
            old = self.manifest()
            if old is not None:
                # Never publish on top of a damaged snapshot, even for a partial update.
                for entry in old["shards"]:
                    self._part_bytes(entry)
            if not rows and countries is None and not allow_empty and self.source() is not None:
                held = old["total"] if old else len(self.load())
                if held:
                    raise ValueError(f"refusing to replace {held} listings with an empty inventory")
            self.dir.mkdir(parents=True, exist_ok=True)
            return self._write(rows, countries, refresh_mirror)

    def _write(self, rows, countries, refresh_mirror):
        groups = {}
        for row in rows:
            groups.setdefault(row.get("cf") or None, []).append(row)
        keep = []
        if countries is not None:
            replace = set(countries)
            stray = set(groups) - replace
            if stray:
                raise ValueError(f"rows for countries outside the partial save: {sorted(map(str, stray))}")
            old = self.manifest() if self.source() == "shards" else None
            if old is None and self.legacy.exists():
                # first save of a partial set: the other countries come from the legacy file
                for row in self.load():
                    if (row.get("cf") or None) not in replace:
                        groups.setdefault(row.get("cf") or None, []).append(row)
            elif old is not None:
                keep = [e for e in old["shards"] if e["cf"] not in replace]

        tier = self.tiers()
        taken = {e["slug"] for e in keep}
        names, entries = {}, list(keep)
        for cf in sorted(groups, key=lambda c: (c is None, str(c))):
            base = slug(cf)
            if base in taken or base in names.values():
                # slug collision, e.g. 'Côte' and 'Cote': a stable suffix from the full name
                base = f"{base}_{hashlib.blake2b(str(cf).encode(), digest_size=2).hexdigest()}"
            names[cf] = base
        staged = []
        for cf, base in names.items():
            parts = split_rows(groups[cf], self.max_rows, self.max_bytes)
            for i, lines in enumerate(parts, 1):
                data = encode_part(lines)
                if len(data) > self.max_bytes:
                    raise ValueError(f"oversized row in {cf}")
                stem = base if len(parts) == 1 else f"{base}_{i:02d}"
                name = f"{stem}.{hashlib.sha256(data).hexdigest()}.json"
                staged.append((name, data))
                entries.append({"path": f"shards/{name}", "cf": cf, "slug": base, "rows": len(lines),
                                "bytes": len(data), "tier": tier(cf)})
        totals = Counter()
        for e in entries:
            totals[e["cf"]] += e["rows"]
        # Stable sorting preserves numeric part order even beyond part 99.
        entries.sort(key=lambda e: (-totals[e["cf"]], str(e["cf"])))
        manifest = {"schema": SCHEMA, "max_rows": self.max_rows, "max_bytes": self.max_bytes,
                    **_summary(entries), "shards": entries}
        # Shards first, manifest last: a reader that sees the new manifest sees its files.
        for name, data in staged:
            path = self.dir / name
            if not path.exists():
                _atomic_write(path, data)
            elif path.read_bytes() != data:
                raise ValueError(f"unexpected content at immutable path: {path}")
        encoded = (json.dumps(manifest, ensure_ascii=False, indent=1) + "\n").encode()
        mirror = refresh_mirror and mirror_enabled()
        # On first migration there is no previous receipt to identify the
        # surviving legacy file if publication stops between the two renames.
        # An explicit null manifest denotes that pre-migration generation.
        if mirror and self.legacy.exists() and "manifest" not in self._state():
            self._write_state(_stat_key(self.legacy), _stat_key(self.manifest_path))
        if mirror and countries is not None:
            self._publish_partial(entries, encoded)
        else:
            _atomic_write(self.manifest_path, encoded)
        live = {e["path"].split("/", 1)[1] for e in entries} | {"manifest.json"}
        for path in self.dir.glob("*.json"):
            if path.name not in live:
                path.unlink()
        if mirror and countries is None:
            order = dict.fromkeys(e["cf"] for e in entries)
            self._write_mirror([r for cf in order for r in groups[cf]])
        return manifest

    def _publish_partial(self, entries, encoded):
        """Stage the full mirror before committing a country update under the store lock."""
        before = _stat_key(self.manifest_path), _stat_key(self.legacy)
        with tempfile.TemporaryDirectory(dir=self.docs, prefix=".mirror-") as scratch:
            staged = Path(scratch) / "listings.json"
            with staged.open("wb") as out:
                out.write(b"[")
                for i, entry in enumerate(entries):
                    # Immutable parts are already JSON arrays in manifest order.
                    # Verify each digest and reuse the encoded rows without a global parse.
                    part = self._part_bytes(entry).strip()
                    body = part[1:-1].strip()
                    if not part.startswith(b"[") or not part.endswith(b"]") or not body:
                        raise ValueError(f"invalid shard array: {entry['path']}")
                    if i:
                        out.write(b",")
                    out.write(body.replace(b"\n", b""))
                out.write(b"]")
            if before != (_stat_key(self.manifest_path), _stat_key(self.legacy)):
                raise StaleInventory("inventory changed while staging the mirror")
            _atomic_write(self.manifest_path, encoded)
            os.replace(staged, self.legacy)
            self._record_mirror()

    def materialize(self):
        """Write the legacy listings.json copy from the shards and remember its stamp."""
        with self.locked():
            if self.source() != "shards":
                return None
            return self._write_mirror()

    def _write_mirror(self, rows=None):
        """The legacy copy of what the shards now hold (`rows`, or read back from them)."""
        with self.locked():
            if rows is None:
                rows = self.read_parts(self.manifest())
            _atomic_write(self.legacy, json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode())
            self._record_mirror()
            return len(rows)

    def _record_mirror(self):
        self._write_state(_stat_key(self.legacy), _stat_key(self.manifest_path))

    def _write_state(self, mirror, manifest):
        _atomic_write(self.state_path, json.dumps({"mirror": mirror, "manifest": manifest}).encode())

    def sync(self):
        """Fold a directly edited legacy copy back into the shards. Returns True if it did."""
        with self.locked():
            if not self.manifest_path.exists() or self.source() != "legacy":
                return False
            self.save(self.load())
            return True


STORE = Store()


def store_for(path):
    """The Store behind `path` if it is a listings.json the shards replace, else None.

    That is the repo's docs/listings.json (including symlinks), or any
    listings.json with a shards/manifest.json beside it.
    Staging files and test fixtures stay plain JSON files."""
    p = Path(path)
    if p.name != "listings.json":
        return None
    try:
        if p.resolve() == STORE.legacy.resolve():
            return STORE
    except OSError:
        pass
    if (p.parent / "shards").is_dir() or (p.parent / ".listings_mirror.json").exists():
        return Store(p.parent)
    return None


class StaleInventory(RuntimeError):
    """The inventory changed after it was read: saving would discard that write."""


def locked(path):
    """The lock every store save takes, for the inventory at `path` or the directory of a plain file."""
    return (store_for(path) or Store(Path(path).parent)).locked()


def version(path):
    """Changes whenever anyone publishes the inventory at `path` (or rewrites a plain file)."""
    store = store_for(path)
    return store.fingerprint() if store is not None else _stat_key(path)


def check_version(path, expect):
    """Refuse a read-modify-write whose input is no longer what is published."""
    if version(path) != expect:
        raise StaleInventory(f"{path} changed after it was read, refusing to overwrite it")


def read_json(path, default=None):
    """json.load(open(path)) that reads the shards when `path` is the inventory."""
    store = store_for(path)
    if store is not None:
        with store.locked():
            if store.source() is None:
                raise ValueError(f"missing inventory: {path}")
            return store.load()
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        if default is not None:
            return default
        raise


def write_json(path, rows, **dump_kw):
    """json.dump(rows, open(path, 'w')) that writes the shards when `path` is the inventory."""
    store = store_for(path)
    if store is not None:
        store.save(rows)
        return
    dump_kw.setdefault("ensure_ascii", False)
    if "indent" not in dump_kw:
        dump_kw.setdefault("separators", (",", ":"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f, **dump_kw)


def replace_file(staged, path):
    """os.replace(staged, path) for a fully written staging file of the inventory."""
    store = store_for(path)
    if store is None:
        os.replace(staged, path)
        return
    with open(staged, encoding="utf-8") as f:
        rows = json.load(f)
    store.save(rows)
    os.remove(staged)


def load(countries=None):
    return STORE.load(countries)


def save(rows, countries=None):
    return STORE.save(rows, countries)


def main(argv):
    cmd = argv[0] if argv else "status"
    if cmd == "materialize":
        n = STORE.materialize()
        print(f"wrote {STORE.legacy} ({n} rows)" if n is not None else "no shards yet, nothing to write")
    elif cmd == "sync":
        print("folded docs/listings.json into the shards" if STORE.sync() else "shards already current")
    elif cmd == "status":
        m = STORE.manifest()
        if m is None:
            print(f"no manifest (reading {STORE.source()})")
            return 0
        print(f"{m['total']:,} rows in {len(m['shards'])} shards, {m['bytes'] / 2**20:.1f} MiB, source={STORE.source()}")
        for e in m["shards"]:
            print(f"  {e['path']:42} {str(e['cf']):20} {e['rows']:>7,} {e['bytes'] / 2**20:7.2f} MiB  tier {e['tier']}")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
