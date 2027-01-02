"""Build all new drawings using only pre-existing source hashes. No lot labels added."""

from snowrecon_b71_r19_queue import *
import snowrecon_b71_r18_context as ctx
import snowrecon_b71_r18_network as network


def region19():
    setup19()
    disk()
    with patch.object(network, "B", C):
        network.rebuild18()


def dossier():
    setup19()
    k = "15225"
    root = C / ("more" + k)
    data = read(C / "proofs")
    picks = [h for h, a in data["results"].items() if a["verdict"] == "survey pass"]
    assert all(data["results"][h]["k"] == k for h in picks)
    with patch.multiple(ctx, B=C, finish=lambda root, k: None, locate18=locate19):
        if not (root / "parcels").exists():
            ctx.dossiers("more", k, picks, picks)
        site = read(root / "parcels")
        assert site["picks"] == picks
        site["accessScreen"] = ctx.crossings(k, site, root)
        site["osm"] = census()["osm"]["chubu"]["sha256"]
        print(
            "access",
            [(i, t["inside"], t["buildings"]) for i, t in site["accessScreen"].items()],
            flush=True,
        )
        for x in read(root / "routed"):
            assert x["route"]["gate"].get("line")
            with patch.multiple(ctx.flow, T=root, path=locate19, acquire13=lambda keys: None):
                ctx.flow.audit(x)
            t = site["variants"][x["id"]]
            t["flow"] = read(root / ("flow" + x["id"]))
            print(x["id"], len(t["neighbours"]), t["mapped"], t["route"]["connectors"], flush=True)
        write(C / "newSite", site)


if __name__ == "__main__":
    if "network" in sys.argv:
        region19()
    else:
        dossier()
