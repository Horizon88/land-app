from maps112 import *
from doc112 import check

PMN = "https://www.utah.gov/pmn/search.html"


def notice(job):
    county, term = job
    out = dict(url=PMN, county=county, term=term)
    try:
        r = fetch(PMN)
        form = BeautifulSoup(r.content, "html.parser").select_one("form")
        data = {
            v["name"]: v.get("value", "")
            for v in form.select("input[name]")
            if v.get("type") != "radio"
        }
        data.update(entityName=county + " County", agenda=term)
        res = fetch(PMN, method="POST", cookies=r.cookies, data=data)
        p = BeautifulSoup(res.content, "html.parser")
        links = {urljoin(PMN, v["href"]) for v in p.select('a[href*="notice.html"]')}
        out.update(
            status=res.status_code,
            notices=len(links),
            explicit_empty=bool(
                re.search(
                    "no (records|results|notices)", p.get_text(" ", strip=True), re.I
                )
            ),
        )
    except Exception as ex:
        out.update(error=error(ex))
    return out


def search(key):
    jobs = (
        [
            ("Cache", "Powder Mountain"),
            ("Cache", "Whisper Ridge"),
            ("Weber", "Powder Mountain"),
            ("Weber", "Snowbasin"),
        ]
        if key == CACHE
        else [("Summit", "Park City Mountain"), ("Summit", "Deer Valley")]
    )
    jobs.extend((key.split("|")[1], i) for i in key.split("|")[-1].split("+"))
    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(notice, jobs))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        write(
            D / (sys.argv[1] + "Notices.json"),
            search(CACHE if sys.argv[1] == "Cache" else SUMMIT),
        )
