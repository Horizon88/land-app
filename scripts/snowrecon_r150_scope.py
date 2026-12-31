"""Check both lane-4 inventories without relying on mutable branch names."""
import hashlib
import json
import subprocess

BEFORE = "a90d8aacb51b72e01b5bcc336585c7fed6a67c89"
AFTER = "0beb1cbc9bb305bbc1140a0b603d1a7bf9261cbc"
CENSUS = "docs/snowrecon_hok_b71_r4_census.json"
FREEZE = "scripts/snowrecon_hok_b71_r4_scope.json"


def lane4(keys):
    pins = {}

    def load(ref, path):
        spec = ref + ":" + path
        raw = subprocess.check_output(["git", "show", spec])
        pins[spec] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw)

    before = load(BEFORE, CENSUS)
    group = {before["ids"][i] for i in before["groups"][10556]}
    shared = keys.intersection(before["ids"])
    assert "10556" in before["queue"] and len(group) == 916
    assert len(shared) == 23 and shared <= group
    frozen = set(load(AFTER, FREEZE)["access150"])
    assert frozen == keys
    after = load(AFTER, CENSUS)
    current = keys.intersection(after["ids"])
    assert not current
    return dict(original=BEFORE, head=AFTER, pins=pins, originalBlock=10556,
                originalSize=len(group), accessOnly=sorted(shared),
                frozen=len(frozen), intersection=sorted(current),
                role="B71 owns candidate search. B72 uses the shared parcels only for access evidence.")
