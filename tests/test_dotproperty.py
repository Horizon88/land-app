"""Offline DotProperty list-page and merge regressions."""
import json
from unittest.mock import patch

import pytest

from scripts import dotproperty_merge as merge, dotproperty_scrape as scrape


def listing(url, amount, currency, name="Land 1 rai"):
    return {"item": {"url": url, "name": name,
                     "offers": {"price": amount, "priceCurrency": currency}}}


def scrape_page(items, cards=""):
    data = {"@type": "ItemList", "itemListElement": items, "numberOfItems": len(items)}
    html = f'<script type="application/ld+json">{json.dumps(data)}</script>{cards}'
    out = {}
    with patch.object(scrape, "via_relay", return_value=html):
        health = scrape.scrape_province("Krabi", out, pause=0)
    assert health["found"] == len(items)
    return out


def test_currency_round_trip_and_price_floor():
    raw = scrape_page([listing("samui", "2500000", "USD"), listing("local", 3600000.0, "THB"),
                       listing("euro", "195000", "EUR"), listing("pound", "243000", "GBP"),
                       listing("fraction", "5000.25", " usd "), listing("cheap", 4999, "USD"),
                       listing("unknown", 3600000, "XYZ"), listing("missing", 3600000, None)])
    assert raw["samui"]["priceCurrency"] == "USD"
    assert "price_thb" not in raw["samui"]
    rows = merge.merge(raw.values(), [])
    assert {r["u"]: (r["cur"], r["lp"], r["usd"], r["baht"]) for r in rows} == {
        "samui": ("USD", "2500000", 2500000, 90000000),
        "local": ("THB", "3600000", 100000, 3600000),
        "euro": ("EUR", "195000", 210600, 7581600),
        "pound": ("GBP", "243000", 308610, 11109960),
        "fraction": ("USD", "5000.25", 5000, 180009),
    }


def test_converted_prices_drive_dedup_and_relative_value():
    raw = scrape_page([listing("local", 3600000, "THB"), listing("same", 100000, "USD"),
                       listing("duplicate", 100000, "EUR"), listing("bad", 100000, "XYZ")])
    raw["duplicate"].update(lat=8, lng=99)
    existing = dict(u="other", cf="Thailand", lat=8, lon=99, usd=108000)
    rows = merge.merge(raw.values(), [existing])
    assert {r["u"] for r in rows} == {"local", "same", "other"}
    local, same = [r for r in rows if r is not existing]
    assert local["upm"] == same["upm"] == 62.5
    assert local["rb"] == same["rb"]
    assert "val" not in local["rb"]


def test_unusable_dump_cannot_replace_source():
    for amount in (None, "NaN", "inf", "abc", 0, -1):
        assert merge.price_fields({"price": amount, "priceCurrency": "USD"}) is None
    with pytest.raises(ValueError, match="currency"):
        merge.merge([{"price_thb": 3600000, "sqm": 1600}], [{"rb": "src:dotproperty"}])


def test_card_sizes_join_by_url_before_rounded_title_and_ignore_unit_price():
    def card(url, size):
        return f'''<article><link data-testid="unit-url-metadata" href="{url}">
            <div data-testid="unit-search-result-item-details">{size}<span>•</span>
            <span>฿5,250/SqM</span><span>Land</span></div></article>'''

    items = [listing(url, 6000000, "THB", "Mountain view 5 rai")
             for url in ("krabi", "other", "unmatched", "no-size")]
    cards = card("other", "6,581.20 SqM") + card("krabi", "8,630 SqM") + card("no-size", "")
    raw = scrape_page(items, cards)
    assert {u: r["sqm"] for u, r in raw.items()} == {
        "krabi": 8630, "other": 6581.2, "unmatched": 8000, "no-size": 8000}
    assert scrape.parse_size_sqm("Mountain view 5 rai. Land size: 5-1-57 Rai") == 8628
    assert scrape.parse_size_sqm("Land 5 rai 1 ngan 57 sq.wah") == 8628


def test_date_in_title_is_not_a_land_area():
    assert scrape.parse_size_sqm("Updated 2023-1-15 rai") is None
    assert scrape.parse_size_sqm("Updated 2023-1-15 rai. Size 1-1-35.1 Rai") == 2140.4
    assert scrape.parse_size_sqm("Land 2023-0-50 ไร่") == 2023 * 1600 + 200
