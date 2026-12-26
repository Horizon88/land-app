import pytest
from bs4 import BeautifulSoup

from scripts import hokkaido_landsale_scrape as sale


def test_wrapped_pdf_rows():
    header = "番号 所在地 面積（平方メートル）\n"
    rows = header + "1 小樽市 600.00\n2\n阿寒郡鶴居村\n字雪裡\n30,000.00 管財課"
    assert [area for _, area in sale.planned_rows(rows)] == [600, 30000]
    for bad in [rows.replace("2\n", "3\n"), rows + " 20.00", rows.replace("600.00", "")]:
        with pytest.raises(ValueError):
            list(sale.planned_rows(bad))


def test_filter_and_no_fuzzy_district(monkeypatch):
    rows = [("北海道函館市", 40000), ("江差町", 40000), ("岩内郡岩内町", 40000),
            ("小樽市", 29999.99), ("阿寒郡鶴居村字雪裡", 30000)]
    monkeypatch.setattr(sale, "tenders", lambda fetch: [("pdf", rows)])

    def fetch(url):
        if url.startswith(sale.GSI):
            return '[{"properties":{"title":"北海道鶴居村雪裡原野"}}]'
        return b'<span class="keyword_num">0</span>'

    result = sale.scrape(fetch)
    assert [r["municipality"] for r in result["leads"]] == ["鶴居村"]
    assert result["leads"][0]["blocker"] == "district_unresolved"
    assert "雪裡" not in str(result)


def test_auction_scope_and_dates():
    box = """<div class="search_result_box">
    <a href="hp0201.php?kyoku_no=04001&amp;koubai_nendo=2026&amp;koubai_no=09&amp;koubai_kind=2&amp;baikyaku_no=3540006"></a>
    <span class="result_type_body">土地</span><dl class="real_estate_timoku"><dd>宅地</dd></dl>
    <div class="real_estate_title">北海道釧路市</div>
    <dl class="real_estate_tomenseki"><dd>17,074.93平米</dd></dl></div>"""
    page = BeautifulSoup(box + box.replace("04001", "01001") + box.replace("土地", "土地付建物"), "html.parser")
    land, mixed = sale.auction_rows(page, 3)
    assert land[1] == 17074.93 and mixed is None
    with pytest.raises(ValueError):
        list(sale.auction_rows(page, 4))
    terms = BeautifulSoup("""<table><tr><th>見積価額</th><td>１８，６９０，０００円</td></tr>
        <tr><th>入札期間</th><td>令和９年２月８日から令和９年２月１６日</td></tr></table>""", "html.parser")
    assert sale.auction_terms(terms) == dict(opens="2027-02-08", closes="2027-02-16", estimate_yen=18690000)


def test_disallowed_path_never_requested(monkeypatch):
    fetch = sale.Fetch()
    calls = []

    def request(url, delay=2):
        calls.append(url)
        return type("Response", (), dict(status_code=200, ok=True, text="User-agent: *\nDisallow: /hokkaido/"))

    monkeypatch.setattr(fetch, "request", request)
    with pytest.raises(ValueError, match="robots exclusion"):
        fetch(sale.INDEX)
    assert calls == [sale.MOF + "/robots.txt"]
