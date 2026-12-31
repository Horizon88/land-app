"""Transient Kenai comparison. Only anonymous block indices leave this function."""

from acquire70 import AK, W, D, query, read, save
from snowrecon_owner_blocks import normalize
import re


def compare():
    ids = sorted(read(W / "AK-blocks")["lots"])
    assert all(re.fullmatch("[0-9]+", k) for k in ids)
    groups = {}
    out = {}
    for j in range(0, len(ids), 45):
        batch = ids[j : j + 45]
        data = query(
            AK["kenai"]["url"],
            where="PARCEL_ID IN ('" + "','".join(batch) + "')",
            outFields="PARCEL_ID,OWNER,OWN_TYPE_1",
            returnGeometry="false",
        )
        assert not data.get("exceededTransferLimit")
        for f in data["features"]:
            a = f["attributes"]
            k = a["PARCEL_ID"]
            assert k in batch and a["OWN_TYPE_1"] == "Private" and k not in out
            v = normalize(a["OWNER"])
            valid = v and not re.search(
                "redact|unknown|withheld|unavailable|not available|confidential|opt.?out|suppress|restrict",
                v,
                re.I,
            )
            out[k] = dict(
                block=groups.setdefault(v, len(groups) + 1) if valid else None,
                category="private",
            )
    assert set(out) == set(ids)
    save(D / "kenai.json", out)
    print(len(out), len(groups), sum(not r["block"] for r in out.values()))


if __name__ == "__main__":
    compare()
