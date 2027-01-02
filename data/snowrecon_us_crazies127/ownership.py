"""Compare complete county tuples while the operating screen is in memory."""

from run import *
import snowrecon_id80 as ref
from unittest.mock import patch


def compared(tag, *args, **kw):
    data = r.get(tag, *args, **kw)
    if tag == "flags" and data:
        pairs = {
            f["properties"]["PARCELID"]: ref.identity("MT", f["properties"])
            for f in json.loads(data)["features"]
        }
        save(
            D / "verification.json",
            {
                k: all(all(pairs.get(i, ("", ""))) for i in v["lots"])
                and len({pairs[i] for i in v["lots"]}) == 1
                for k, v in read(W / "variants").items()
            },
        )
    return data


if __name__ == "__main__":
    with patch.object(e, "get", compared):
        e.land()
