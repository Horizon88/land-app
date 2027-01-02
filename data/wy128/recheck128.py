"""One network recovery and exact start margins for short stops."""

from native128 import *
import native128, json
import controls110


def supported(z, t, p, roads, floor):
    original = controls110.sweep.highest
    selected = []

    def record(*args):
        top, parent = original(*args)
        selected.append(top)
        return top, parent

    with patch.object(controls110.sweep, "highest", record):
        result = stops(z, t, p, roads, floor)
    for v in result["near"]:
        start = float(z.flat[selected[0][v["cell"]]])
        v.update(start_m=start, margin_m=start - floor)
    return result


def repeat():
    table = load("native")
    shapes = read(m.W / "qualified")
    previous = load("prior_attempt") if (m.D / "prior_attempt.json").exists() else {}
    for k, old in list(table.items()):
        wide = old["status"] == "road coverage unknown"
        if (
            not wide
            and old.get("error") != "ConnectionError"
            and not old.get("stops", {}).get("near")
        ):
            continue
        previous.setdefault(k, old)
        if old.get("error"):
            for entry in old["tiles"]:
                if not entry.get("used"):
                    assert not (m.W / entry["url"].split("/")[-1]).exists()
                    entry.update(aborted=True, absent_at=m.stamp())
        m.save("prior_attempt", previous)
        fresh = dict(cached_bytes=0, rule10="unresolved", lead=False)
        g = transform(edge.ll, sh.from_wkb(shapes[k]))
        epsg, p, _ = gate.rt.project(n.nw.n.row(k, g))
        assert epsg == 32612
        try:
            acquire(k, p, load("products")[k], fresh)
            with patch.object(
                native128,
                "roads",
                lambda area: roads(area.buffer(0.10) if wide else area),
            ):
                measure(k, g, p, fresh)
            if wide:
                fresh["road_buffer_deg"] = 0.125
            if old.get("grid"):
                assert fresh["grid"] == old["grid"]
                if old.get("stops"):
                    assert (
                        json.loads(json.dumps(fresh["stops"]["longest"]))
                        == old["stops"]["longest"]
                    )
            if old.get("followup_tiles"):
                fresh["verification_tiles"] = old["followup_tiles"]
            table[k] = fresh
        except Exception as ex:
            traceback.print_exc()
            old["followup_error"] = type(ex).__name__
            old["followup_tiles"] = fresh.get("tiles", [])
        finally:
            (m.W / k / "block.npy").unlink(missing_ok=True)
            m.save("native", table)


if __name__ == "__main__":
    with run.live(), patch.object(nt, "m", m), patch.object(
        n.lidar, "get", requests.get
    ), patch.object(n.lidar, "W", m.W), patch.object(n.mosaic, "W", m.W), patch.object(
        native128, "stops", supported
    ):
        repeat()
