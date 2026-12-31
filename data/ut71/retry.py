from edges import *


def retry(job):
    c, j, batch = job
    name = f"{c}.{j}"
    parts = list(batches(sh.MultiLineString(batch), 170))
    for k, part in enumerate(parts):
        yield c, f"{j}-{k}", part


if __name__ == "__main__":
    tasks = [
        a
        for job in jobs()
        if not (W / f"{job[0]}.{job[1]}.ids").exists()
        for a in retry(job)
    ]
    with ThreadPoolExecutor(7) as pool:
        list(pool.map(one, tasks))
