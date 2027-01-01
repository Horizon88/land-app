"""Read-only search on the Utah Public Notice Website. Retain no form data."""

from pages101 import *


def run():
    url = "https://www.utah.gov/pmn/search.html"
    result = []
    for term in ["CD-728", "CD-729", "winter maintenance"]:
        a = dict(page=url, term=term)
        try:
            r = edges.get(url)
            form = BeautifulSoup(r.content, "html.parser").select_one("form")
            data = {
                v["name"]: v.get("value", "")
                for v in form.select("input[name]")
                if v.get("type") != "radio"
            }
            data.update(entityName="Summit County", agenda=term)
            res = edges.get(url, method="POST", cookies=r.cookies, data=data)
            doc = BeautifulSoup(res.content, "html.parser")
            notices = {v.get("href") for v in doc.select('a[href*="notice.html"]')}
            a.update(
                status=res.status_code,
                results=len(notices),
                explicit_empty=bool(
                    re.search(
                        "no (records|results|notices)",
                        doc.get_text(" ", strip=True),
                        re.I,
                    )
                ),
            )
        except Exception as ex:
            a.update(status=status(ex))
        result.append(a)
        print(a, flush=True)
        if a["status"] in ("HTTP 401", "HTTP 403"):
            break
    write(W / "minutes", result)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
