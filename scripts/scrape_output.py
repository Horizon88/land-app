"""Only completed crawls can supply a source-wide replacement merge."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile


def refuse(reason):
    print(f"Incomplete scrape: {reason}", file=sys.stderr)
    sys.exit(2)


def begin(path):
    # Keep the last output intact for diagnosis, but revoke merge eligibility
    # even if the new crawl is interrupted before it can report a failure.
    Path(str(path) + ".complete").unlink(missing_ok=True)


def publish(path, rows):
    if not rows:
        refuse("no usable listings")
    payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    digest = hashlib.sha256(payload).hexdigest()
    with tempfile.TemporaryDirectory(dir=Path(path).parent) as scratch:
        staged = Path(scratch) / "rows"
        staged.write_bytes(payload)
        os.replace(staged, path)
        staged.write_text(digest)
        os.replace(staged, str(path) + ".complete")


def read_complete(path):
    try:
        digest = Path(str(path) + ".complete").read_text()
        payload = Path(path).read_bytes()
    except FileNotFoundError:
        refuse("no completed output")
    if hashlib.sha256(payload).hexdigest() != digest:
        refuse("output changed after crawl")
    return json.loads(payload)
