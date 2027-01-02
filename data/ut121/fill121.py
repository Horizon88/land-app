from search121 import *


def run():
    rows = m.load("inventory")
    with live(), dem.local():
        for c in counties:
            bank = f.load(c)
            todo = [
                a
                for a in rows
                if a["county"] == c and a["status"] == "missing coverage"
            ]
            todo.sort(key=lambda a: (a["fit_status"] != "qualified", -a["area_m2"]))
            for a in todo[:16]:
                try:
                    t = dem.fill(bank[a["lot"]])
                    a.update(t, status="estimate", source="3DEP 1/3 arc-second")
                    a.pop("reason", None)
                    a.pop("missing", None)
                except Exception as e:
                    a["range_error"] = type(e).__name__
            print(
                c,
                f.Counter(a.get("range_error", a["status"]) for a in todo[:16]),
                m.load("disk")["bytes"],
                flush=True,
            )
            m.save("inventory", rows)


if __name__ == "__main__":
    run()
