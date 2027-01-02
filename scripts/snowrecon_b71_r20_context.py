"""Audit the two road-review variants together, offline."""

from snowrecon_b71_r20_queue import *
import snowrecon_b71_r18_context as ctx


def dossier():
    setup20()
    if not (J / "chubu").exists():
        (J / "chubu").symlink_to(C / "chubu")
    k = "15225"
    root = J / ("more" + k)
    data = read(J / "proofs")
    picks = [h for h, a in data["results"].items() if a["verdict"] == "road review"]
    assert all(data["results"][h]["k"] == k for h in picks)
    with patch.multiple(ctx, B=J, finish=lambda root, k: None, locate18=locate20):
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
            with patch.multiple(ctx.flow, T=root, path=locate20, acquire13=lambda keys: None):
                ctx.flow.audit(x)
            t = site["variants"][x["id"]]
            t["flow"] = read(root / ("flow" + x["id"]))
            print(x["id"], len(t["neighbours"]), t["mapped"], t["route"]["connectors"], flush=True)
        write(J / "newSite", site)


if __name__ == "__main__":
    dossier()
