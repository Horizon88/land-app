from checks import *


def search(url):
    try:
        d = BeautifulSoup(edges.get(url).content, "html.parser")
        return dict(
            code=200,
            season=bool(re.search("2026.27|2027|2026.2027", d.get_text(" "))),
            ski=bool(re.search("skiing|ski area|ski resort", d.get_text(" "), re.I)),
        )
    except Exception as e:
        return dict(error=status(e))


if __name__ == "__main__":
    urls = [
        "https://ruby360lodge.com/",
        "https://www.helicopterskiing.com/",
        "https://www.elkosnobowl.com/",
        "https://www.nyecountynv.gov/",
        "https://www.humboldtcountynv.gov/",
        "https://www.whitepinecounty.net/",
        "https://www.tooeleco.gov/",
        "https://www.summitcountyutah.gov/",
        "https://www.landercountynv.org/government/assessor/index.php",
    ]
    with ThreadPoolExecutor(4) as pool:
        v = dict(zip(urls, pool.map(search, urls)))
    print(v)
    write(W / "verify", v)
