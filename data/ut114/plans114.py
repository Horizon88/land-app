from first114 import *


def search(q):
    try:
        a = fetch(AG, params=dict(q=q, f="json", num=30)).json()
        print(q, [(v["title"], v["type"]) for v in a["results"]][:9], flush=True)
        return dict(query=q, total=a["total"], items=[v["id"] for v in a["results"]])
    except Exception as e:
        return dict(query=q, error=error(e))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102), ThreadPoolExecutor(
        4
    ) as pool:
        write(
            D / "catalog.json",
            list(
                pool.map(
                    search,
                    [
                        '"Deer Valley" AND "permit"',
                        '"Mayflower" AND "permit"',
                        '"Wasatch County" AND "master plan"',
                        '"Wasatch County" AND "Jordanelle" AND "development"',
                        '"Wasatch County" AND "zoning"',
                    ],
                )
            ),
        )
        write(
            D / "county.json",
            list(
                pool.map(
                    web,
                    [
                        "https://wasatch.utah.gov/",
                        "https://www.wasatchcounty.gov/",
                        "https://www.wasatchcounty.gov/Planning",
                        "https://www.wasatch.utah.gov/Planning-Development",
                    ],
                )
            ),
        )
