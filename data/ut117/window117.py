from live117 import *
import replay115
from blocks116 import replay

if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard), patch.object(
        replay115, "save", save117
    ):
        if not (D / "native.json").exists():
            replay115.prepare()
        assert get117("native") == load116("native") and get117("lots") == load116(
            "lots"
        )
