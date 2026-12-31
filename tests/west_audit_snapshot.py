"""Replay the pre-#481 Utah audit without changing the published deck."""

import hashlib
import json

UTAH = "docs/snowrecon_us/utah/index.json"
WEBER = "UT-WEBER-230440009--230440010"


def audit_bytes(path):
    raw = path.read_bytes()
    if path.as_posix().endswith("/" + UTAH):
        # Pin the reviewed replacement too. Only this Rule 10 change, the
        # resulting rank shift and the four input stamps may differ.
        assert (
            hashlib.sha256(raw).hexdigest()
            == "7b084b02b9db5da9550ac2222275225fb4c2fa35db09705afee07061f3a4f7e7"
        )
        deck = json.loads(raw)
        rows = deck["rows"]
        excluded = rows.pop()
        assert excluded["snowrecon_id"] == WEBER
        assert excluded["tier"] == "not a lead: resort or club land"
        assert excluded["passed"] is False
        excluded.update(tier="pass", passed=True)
        rows.insert(10, excluded)  # Rank 11 in the frozen western inventory.
        for rank, row in enumerate(rows, 1):
            row["deck_rank"] = rank
        stamps = deck["_inputs"]
        del stamps[f"docs/snowrecon_us/ut-verify/{WEBER}.json"]
        stamps.update(
            {
                "scripts/snowrecon_utah.py": "5314b79503a00c49143fb611abfbe34deb26310f2b4ac5be3cc87c2a2b8af34f",
                "scripts/check_utah.py": "33e6e8409f2711da6863d83b5e773384530d5e7891dea8263d9f9679ca27cadd",
                "scripts/snowrecon_routes.py": "e9907e2694019180edbaad62ccf98d2dfe359df8093b1d89f4f15c5a782a0cff",
            }
        )
        raw = (json.dumps(deck, separators=(",", ":")) + "\n").encode()
        assert (
            hashlib.sha256(raw).hexdigest()
            == "938d60990f93355d1f93b022c73f7df3ad5e50d6afbc24c5fcf711b854e7ccd0"
        )
    return raw


def audit_read(path):
    return json.loads(audit_bytes(path))
