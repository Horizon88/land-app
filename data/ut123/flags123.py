from lane123 import live, m, f

if __name__ == "__main__":
    groups = m.load("groups")
    with live():
        for county, ids in [
            ("SanJuan", {g["anchor"] for g in groups if g["county"] == "San Juan"}),
            (
                "Iron",
                {i for layout in m.load("iron")["layouts"] for i in layout.split("+")},
            ),
        ]:
            flags = f.flags(county, dict.fromkeys(sorted(ids)))
            if county == "Iron":
                m.save("iron-flags", flags)
            else:
                for g in groups:
                    if g["county"] == "San Juan":
                        g["flags"] = {g["anchor"]: flags.get(g["anchor"], [])}
                m.save("groups", groups)
            print(county, sum(map(len, flags.values())))
