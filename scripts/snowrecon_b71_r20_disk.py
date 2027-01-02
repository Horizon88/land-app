"""Keep the timestamped run log outside the shared cache."""

import datetime, json, os, shutil
from pathlib import Path

J = Path(os.environ["SNOWRECON_SCRATCH"]) / "lane20"
J.mkdir(exist_ok=True)


def check(phase, count):
    free = shutil.disk_usage(J).free
    with (J / "disk.jsonl").open("a") as f:
        print(
            json.dumps(
                dict(
                    utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    phase=phase,
                    count=count,
                    free=free,
                )
            ),
            file=f,
        )
    if free < 5 * 2**30:
        raise RuntimeError("disk stop")
    return free >= 6 * 2**30
