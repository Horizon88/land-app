"""Check the archived #757 extensions without switching branches."""

from lane121 import m, json
import subprocess

pin = "576c349da3fbf57cd99878a0f522fa706b01a7e9"


def replay():
    def archive(name):
        return json.loads(
            subprocess.check_output(
                ["git", "show", pin + ":data/snowrecon_us_mt119/" + name + ".json"]
            )
        )

    changes, extended, terrain = map(archive, ["extensions", "extended", "terrain"])
    recovered = {
        k
        for row in changes.values()
        for k, v in row["extensions"].items()
        if v["status"] == "floor_via_extension"
    }
    assert len(recovered) == 4
    rows = {}
    for k in [
        "40111705101010000+40111708101010000",
        "40111705101010000+40111707101010000+40111708101010000",
    ]:
        row = terrain[k]
        a = row["measurement"]
        assert not row["candidate"] and not row["lead"] and not row["discretion"]
        assert extended[k]["fit"]["floor_m"] == 2236.420707153126
        assert (
            a["return_m"] == 482.558837890625 and a["vertical_m"] == 804.4054647218741
        )
        rows[k] = dict(
            floor_m=extended[k]["fit"]["floor_m"],
            return_m=a["return_m"],
            vertical_m=a["vertical_m"],
            status=row["reason"],
        )
    assert k in recovered
    m.save("extension-control", dict(revision=pin, rows=rows))


if __name__ == "__main__":
    replay()
