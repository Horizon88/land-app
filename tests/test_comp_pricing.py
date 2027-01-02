"""Offline, synthetic checks for market estimates, seller signals and publication."""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from statistics import median
from unittest.mock import patch

from scripts import rank_listings as rank, snapshot_history, swipe_deck, th_distress_signals, th_local_comps


def plot(i, price=100, **fields):
    return dict({"u": f"https://example.test/{i}", "code": str(i), "tp": "land",
                 "cf": "Thailand", "t": "Chanote", "rg": "Phuket", "a": "Kata", "m2": 1600,
                 "usd": price * 1600, "lat": 8 + i / 1000, "lon": 98.35, "imgs": ["x"],
                 "v": "sea_view", "view_score": 75}, **fields)


def peers(n=5, start=1, **fields):
    return [plot(i, **fields) for i in range(start, start + n)]


class LandSegments(unittest.TestCase):
    def test_mixed_zoning_keeps_building_comps(self):
        r = plot(0, 75, cf="Canada", zoning="Mixed")
        building = peers(10, cf="Canada", zoning="Residential")
        mixed = peers(10, 20, cf="Canada", land_type="mixed", price=400)
        rank.rank_listings([r] + building + mixed)
        self.assertEqual((r["land_class"], r["comp"]["n"], r["comp"]["discount_pct"]),
                         ("building", 10, 25))
        self.assertEqual(mixed[0]["land_class"], "mixed")
        self.assertIsNone(rank.land_use({"name": "Mixed"}))

    def test_forest_names_and_scenery_are_not_land_use(self):
        for name in ("Forest", "0 Forest Ave", "Forest Glen Dr", "Forest Ridge Rd",
                     "Forest Farms", "Havila Forest farm", "Toscana The forest",
                     "Atlantic Forest", "Beachfront covered with forest",
                     "Private Forest with Trails", "Secondary and primary forest within its boundaries",
                     "Ocean Views & Native Forest", "National forest access", "apple forest",
                     "Near forest land", "Adjacent to a forest parcel"):
            with self.subTest(name=name):
                self.assertIsNone(rank.land_use({"name": name, "desc": "Land for sale"}))
        self.assertEqual(rank.land_use({"title": "Residential lot with forest views"}), "building")

    def test_forest_use_labels_and_phrases(self):
        for fields in (dict(land_type="Forest"), dict(land_use="forest"), dict(zoning="Forest"),
                       dict(title="Forest parcel for sale"), dict(name="Timberland"),
                       dict(description="Forestry zone"), dict(title="Forest land")):
            with self.subTest(fields=fields):
                self.assertEqual(rank.land_use(fields), "forest")

    def test_project_and_street_names_are_not_parcel_uses(self):
        for name in ("The Glades at Timberland Heights San Mateo Rizal", "TIMBERLAND ESTATES",
                     "Timberland Village", "Timberland Hills Subdivision", "12 Timberland Ave.",
                     "Forest Land Ridge Rd", "Timberland Dr", "timberland heights"):
            with self.subTest(name=name):
                row = dict(cf="Philippines", name=name)
                self.assertIsNone(rank.land_use(row))
                self.assertEqual(rank.land_use(dict(row, desc="Residential lot")), "building")
        self.assertEqual(rank.land_use({"name": "Timberland Heights", "desc": "Includes timberland"}), "forest")
        self.assertEqual(rank.land_use({"name": "Timberland Near Oak Village"}), "forest")
        self.assertEqual(rank.land_use({"name": "Residential Lot Timberland Heights"}), "building")

    def test_shortened_timberland_heights_project_names(self):
        for name in ("Lot at The Glades Timberland", "Celestia Timberland by Filinvest",
                     "Timberland Lot for Sale in San Mateo Rizal"):
            with self.subTest(name=name):
                self.assertIsNone(rank.land_use(dict(cf="Philippines", rg="Rizal", name=name)))
        self.assertEqual(rank.land_use(dict(cf="USA", name="Timberland Lot for Sale")), "forest")
        self.assertEqual(rank.land_use(dict(cf="Philippines", rg="Rizal", name="Mature timberland lot")), "forest")

    def test_neighbouring_forest_in_either_direction(self):
        for desc in ("National forest land borders the ranch",
                     "National forest land borders most of the ranch",
                     "Forest parcel adjoins this property", "Forest land is nearby",
                     "National forest land runs from the back boundary to the river bank",
                     "Hunting across public forestland",
                     "Big game hunting across vast public and private forestland",
                     "The gated lot borders open space and forest land"):
            with self.subTest(desc=desc):
                self.assertIsNone(rank.land_use(dict(cf="USA", desc=desc)))
                self.assertEqual(rank.land_use(dict(cf="USA", name="Residential", desc=desc)), "building")
        for desc in ("Mature timberland, a stocked pond", "Forest land borders a creek",
                     "Trails across 500 acres of timberland", "Timberland road access included",
                     "Forest land for sale near the ranch", "Near public forest land, includes timberland"):
            with self.subTest(desc=desc):
                self.assertEqual(rank.land_use(dict(cf="USA", desc=desc)), "forest")

    def test_unaccented_suma_needs_croatian_source(self):
        for cf in ("Spain", "Costa Rica", None):
            with self.subTest(cf=cf):
                self.assertIsNone(rank.land_use(dict(cf=cf, desc="Terreno de suma belleza")))
        self.assertEqual(rank.land_use(dict(cf="Croatia", name="Suma")), "forest")
        for text in ("Šuma", "Šumsko", "Šumsko zemljište"):
            with self.subTest(text=text):
                self.assertEqual(rank.land_use(dict(name=text)), "forest")

    def test_japanese_protection_forest_share(self):
        for desc in ("A13 国有林 100% · 保安林 0%", "Forest: 保安林 0.0% · 国有林 0%",
                     "保安林：０．００％", "保安林 0.00 %", "保安林なし", "保安林 不明", "保安林=false"):
            with self.subTest(desc=desc):
                self.assertIsNone(rank.land_use(dict(cf="Japan", desc=desc)))
                self.assertEqual(rank.land_use(dict(cf="Japan", name="住居", desc=desc)), "building")
        for desc in ("保安林", "保安林 0.07%", "保安林 10%", "保安林 0% · 山林", "保安林 0% · 保安林 3%"):
            with self.subTest(desc=desc):
                self.assertEqual(rank.land_use(dict(cf="Japan", desc=desc)), "forest")

    def test_thai_crops_keep_ordinary_radius_peers(self):
        for crop in ("สวนยาง", "สวนปาล์ม", "ที่นา", "เกษตรกรรม", "Rubber plantation",
                     "ที่ดินเพื่อการเกษตร"):
            for title in ("Chanote", "โฉนด", ""):
                with self.subTest(crop=crop, title=title):
                    r = plot(0, 75, name=crop, t=title)
                    self.assertIsNone(rank.land_pool(rank.land_use(r)))
                    self.assertEqual(rank.land_use(dict(r, desc="ปลูกบ้าน")), "building")
        for text in ("โฉนด ไม่ใช่ ส.ป.ก.", "Chanote, not Sor Por Kor"):
            self.assertIsNone(rank.land_use(plot(0, name="สวนยาง", desc=text)))
        r = plot(0, 75, name="สวนยาง")
        same = peers(10, name="ขายที่นา โฉนด")
        rank.rank_listings([r] + same + peers(5, 20, t="Sor Por Kor", price=400))
        self.assertEqual((r["comp"]["n"], r["comp"]["discount_pct"]), (10, 25))

    def test_thai_ag_only_title_across_source_fields(self):
        for fields in (dict(t="ส.ป.ก. 4-01"), dict(title_deed="Sor Por Kor"),
                       dict(deed_type="S.P.K."), dict(title_note="Agricultural-only title"),
                       dict(title_deed="Ag-only"), dict(deed_type="Agricultural purposes only"),
                       dict(name="ขายที่ดิน สปก"), dict(tenure="Agricultural use only"),
                       dict(description="ที่ดินเพื่อการเกษตรเท่านั้น")):
            with self.subTest(fields=fields):
                self.assertEqual(rank.land_use(plot(0, zoning="Residential", **fields)), "agricultural")

    def test_panama_former_or_negated_possession_rights(self):
        for text in ("Titled, converted from ROP", "Titled land, no longer ROP",
                     "Formerly rights of possession", "ROP, now titled",
                     "R.O.P. converted to title", "Titulada, sin derechos posesorios",
                     "Titled without possession rights", "Not ROP"):
            with self.subTest(text=text):
                r = plot(0, cf="Panama", desc=text, tenure_class="rop")
                rank.classify_market(r)
                self.assertNotIn("tenure_class", r)
        self.assertTrue(rank.possession_rights("Formerly ROP. Second parcel sold as ROP"))
        self.assertTrue(rank.possession_rights("ROP, can be converted to title"))

    def test_same_class_required_even_for_verified_views(self):
        for name, expected in [("Poljoprivredno zemljište", "agricultural"), ("Šuma", "forest"),
                               ("forest land", "forest"), ("farmland", "agricultural")]:
            with self.subTest(name=name):
                r = plot(0, 60, cf="Croatia", name=name, view_verified=True, days_on_market=400, upm=60)
                rows = [r] + peers(15, cf="Croatia", name="Građevinsko", upm=100) + peers(15, 20, cf="Croatia")
                rank.flag_cheap(rows)
                rank.prepare_feeds(rows)
                self.assertEqual(r["land_class"], expected)
                self.assertNotIn("comp", r)
                self.assertNotIn("bench", r)
                self.assertNotIn("distressed", r)
                self.assertNotIn(r["rank_tier"], ("strong", "top"))
                self.assertFalse(swipe_deck.special(r))
                self.assertEqual(rows[1]["comp"]["n"], 29)
                self.assertEqual(rows[-1]["land_class"], "unknown")

    def test_size_view_benchmark_and_country_fallback(self):
        farm = dict(cf="Croatia", land_use="Agricultural")
        r = plot(0, 24, **farm)
        same = [plot(i, 25 + i, **farm) for i in range(1, 14)]
        other = peers(20, 20, cf="Croatia", land_type="forest", price=100)
        rank.rank_listings([r] + same + other)
        self.assertEqual((r["comp"]["n"], r["comp"]["discount_pct"]), (13, 25))
        self.assertEqual((r["bench"]["n"], r["bench"]["usd_m2"]), (13, 32))
        r.update(rg="", a="", usd=1600 * 40, view_verified=True, days_on_market=400)
        rank.rank_listings([r] + same + other)
        self.assertEqual(r["bench"]["lvl"], "country")
        self.assertLess(r["bench"]["disc"], 0)
        self.assertNotIn(r["rank_tier"], ("strong", "top"))

    def test_thai_radius_and_province_do_not_mix_farms_and_forest(self):
        r = plot(0, 75, t="ส.ป.ก. 4-01", lp="500000")
        forest = peers(10, 20, title="forest land", price=400, lp="2000000")
        same = peers(10, t="Sor Por Kor", name="ขายที่นา")
        rank.rank_listings([r] + same + forest)
        self.assertEqual((r["land_class"], r["comp"]["radius_km"], r["comp"]["n"]), ("agricultural", 3, 10))
        self.assertEqual(r["comp"]["discount_pct"], 25)
        self.assertNotIn("bench", r)
        th_distress_signals.apply([r] + forest)
        self.assertFalse(any("median" in reason for reason, _ in r["th_distress_reasons"]))

    def test_panama_possession_rights(self):
        for text in ("ROP", "R.O.P.", "Rights of Possession", "derechos posesorios", "Possessory rights"):
            with self.subTest(text=text):
                r = plot(0, 65, cf="Panama", description=text, view_verified=True, days_on_market=400)
                ordinary = peers(20, 20, cf="Panama", desc="Titled property, not ROP")
                rank.rank_listings([r] + ordinary)
                self.assertEqual(r["tenure_class"], "rop")
                self.assertNotIn("tenure_class", ordinary[0])
                self.assertEqual(ordinary[0]["comp"]["n"], 19)
                self.assertFalse(swipe_deck.special(r))
                self.assertNotIn("comp", r)
                self.assertNotIn("bench", r)
                self.assertNotIn(r["rank_tier"], ("strong", "top"))
                same = peers(10, cf="Panama", tenure="rights of possession", price=80)
                preview = rank.prepare_feeds([r] + same + ordinary)
                self.assertEqual((r["comp"]["n"], r["comp"]["discount_pct"]), (10, 18.8))
                self.assertTrue(swipe_deck.special(r))
                self.assertTrue(r["comp"]["priority"])
                slim = next(x for x in preview["rows"] if x["u"] == r["u"])
                self.assertEqual((slim["land_class"], slim["tenure_class"]), ("unknown", "rop"))
                r.update(description="Titled property")
                rank.rank_listings([r] + ordinary)
                self.assertNotIn("tenure_class", r)
                self.assertEqual(r["comp"]["n"], 20)


class ThaiTenure(unittest.TestCase):
    def test_offered_interest_overrides_underlying_title(self):
        for fields, expected in [
            ({"t": "Chanote"}, "freehold"), ({"title": "โฉนด"}, "freehold"),
            ({"ownership": "Freehold"}, "freehold"), ({"t": "verify title"}, "unknown"),
            ({"description": "30-year lease on Chanote land"}, "leasehold"),
            ({"name": "30y term"}, "leasehold"), ({"tenure": "leasehold"}, "leasehold"),
            ({"name": "สิทธิการเช่า 30 ปี"}, "leasehold"),
            ({"t": "Chanote", "desc": "30 yr lease + BVI shares"}, "company_share"),
            ({"land_ownership": "Company"}, "company_share"),
            ({"name": "estate-share"}, "company_share"),
            ({"t": "Chanote", "a": "At Santikhiri Estate In Na Mue"}, "company_share"),
            ({"name": "shared road near an estate"}, "unknown"),
            ({"name": "near Santikhiri Estate"}, "unknown"),
            ({"name": "no chanote"}, "unknown"),
            ({"t": "Chanote", "nominee": {"title_q": "lease"}}, "leasehold"),
        ]:
            with self.subTest(fields=fields):
                self.assertEqual(rank.thai_tenure(fields), expected)

    def test_merge_defaults_do_not_establish_freehold(self):
        for label in ("Chanote (Thai) — verify with seller", "Chanote (Thai)",
                      "Chanote (verify)", "Freehold"):
            with self.subTest(label=label):
                self.assertEqual(rank.thai_tenure({"t": label}), "unknown")
                self.assertEqual(rank.thai_tenure({"t": label, "name": "Freehold plot"}), "freehold")
                self.assertEqual(rank.thai_tenure({"t": label, "name": "30-year lease"}), "leasehold")

    def test_dual_offers_and_lease_to_own_keep_the_sale_option(self):
        for name in ("Freehold or Leasehold", "Freehold & Leasehold Options!",
                     "Freehold/ Leasehold", "For sale/lease", "For sale and lease",
                     "Sale or long-term lease", "Lease-to-Own Option",
                     "ขาย หรือเช่า ระยะยาว", "ขาย/ให้เช่า"):
            with self.subTest(name=name):
                self.assertEqual(rank.thai_tenure({"name": name, "t": "Chanote"}), "freehold")
        for name in ("Sale or lease", "Lease or sale", "Long-term lease / sale"):
            self.assertEqual(rank.thai_tenure({"name": name}), "unknown")
        # A dual offer alone does not say which interest the price buys.
        for name in ("Leasehold or freehold", "Long-term lease & freehold", "Freehold or leasehold"):
            self.assertEqual(rank.thai_tenure({"name": name}), "unknown")
        self.assertEqual(rank.thai_tenure({"name": "Lease or sale", "desc": "30-year lease only"}),
                         "leasehold")
        self.assertEqual(rank.thai_tenure({"name": "Freehold or leasehold", "lease_years": 30}),
                         "leasehold")

    def test_freehold_evidence_survives_a_dual_offer(self):
        for fields in ({"name": "Freehold or leasehold: Freehold"},
                       {"desc": "Ownership: Freehold (leasehold or freehold for foreigners)"},
                       {"name": "Freehold or leasehold", "desc": "Freehold condo"},
                       {"name": "Freehold or leasehold", "title": "โฉนด"},
                       {"name": "Leasehold or freehold", "freehold": True},
                       {"name": "Sale or lease", "desc": "freehold title"}):
            with self.subTest(fields=fields):
                self.assertEqual(rank.thai_tenure(fields), "freehold")
        # Merge defaults never become freehold evidence beside a dual offer.
        self.assertEqual(rank.thai_tenure({"name": "Leasehold or freehold", "t": "Freehold"}), "unknown")

    def test_leasehold_only_never_reads_as_freehold(self):
        for fields in ({"name": "Leasehold", "desc": "Freehold or leasehold"},
                       {"name": "Freehold or leasehold", "desc": "30 year lease only"},
                       {"name": "Leasehold condo", "ownership": "Freehold land title"},
                       {"name": "Freehold or leasehold", "t": "Chanote", "lease_years": 30}):
            with self.subTest(fields=fields):
                self.assertEqual(rank.thai_tenure(fields), "leasehold")

    def test_leasehold_condo_is_never_a_freehold_deal(self):
        fields = dict(tp="apartment", t="", m2=100, name="Freehold condo")
        rows = [plot(i, **fields) for i in range(1, 13)]
        r = plot(0, 60, view_verified=True, **dict(fields, name="Leasehold condo",
                                                   desc="Freehold or leasehold"))
        rank.rank_listings([r] + rows)
        self.assertEqual(r["tenure_class"], "leasehold")
        self.assertNotIn("comp", r)
        self.assertFalse(rank.acquisition(r))
        self.assertFalse(any("cheaper" in x for x in r["rank_reasons"]))

    def test_thai_and_term_lease_wording_is_never_freehold(self):
        for name in ("ขายสิทธิ์การเช่า 20 ปี", "สัญญาเช่า 20 ปี", "สิทธิ์ในการเช่า 30 ปี",
                     "เซ้งคอนโด", "เช่า 30 ปี ต่อได้", "ระยะเวลาเช่า 30 ปี", "เช่าระยะยาว",
                     "20-year lease", "30 year lease term", "Lease term: 30 years",
                     "leasehold 30+30", "30+30+30 years", "30 yr contract", "Leasing rights",
                     "Registered lessee", "ขายที่ดินลีสโฮลด์ 400 ตร.ม."):
            with self.subTest(name=name):
                self.assertEqual(rank.thai_tenure({"name": name, "title": "โฉนด", "t": "Chanote"}),
                                 "leasehold")
        # A rent offer leaves the offered interest unclear.
        self.assertEqual(rank.thai_tenure({"name": "ให้เช่า", "title": "โฉนด"}), "unknown")
        # Tenant and rental-income marketing is neither a lease nor a deed.
        for name in ("รายได้ค่าเช่าดี", "มีผู้เช่าแล้ว"):
            with self.subTest(name=name):
                self.assertEqual(rank.thai_tenure({"name": name, "title": "โฉนด"}), "freehold")
                self.assertEqual(rank.thai_tenure({"name": name}), "unknown")
        for name in ("ขายหรือให้เช่า", "ให้เช่าหรือขาย"):
            with self.subTest(name=name):
                self.assertEqual(rank.thai_tenure({"name": name, "title": "โฉนด"}), "freehold")
                self.assertEqual(rank.thai_tenure({"name": name}), "unknown")

    def test_thai_lease_condo_is_never_a_freehold_top_pick(self):
        for name in ("ขายสิทธิ์การเช่า 20 ปี", "สัญญาเช่า 20 ปี"):
            with self.subTest(name=name):
                fields = dict(tp="apartment", t="", m2=45, rg="Koh Samui", a="")
                rows = [plot(i, 1000, name="Freehold condo", **fields) for i in range(1, 11)]
                r = plot(0, 700, name=name, title="โฉนด", **fields)
                rank.rank_listings([r] + rows)
                self.assertEqual(r["tenure_class"], "leasehold")
                self.assertNotIn("comp", r)
                self.assertNotEqual(r["rank_tier"], "top")
                self.assertFalse(rank.acquisition(r))

    def test_lease_rights_survive_sale_or_rent_option_stripping(self):
        # "ขายสิทธิการเช่า ขายด่วน" must not lose "เช่า ขาย" as a dual offer,
        # across fields or within one.
        fields = dict(tp="apartment", t="", m2=45, rg="Koh Samui", a="")
        for layout in (dict(name="ขายสิทธิการเช่า", desc="ขายด่วน เหลือ 20 ปี"),
                       dict(name="ขายสิทธิการเช่า ขายด่วน เหลือ 20 ปี"),
                       dict(name="ขายด่วน", desc="สัญญาเช่า ขาย")):
            with self.subTest(**layout):
                rows = [plot(i, 1000, name="Freehold condo", **fields) for i in range(1, 11)]
                r = plot(0, 700, title="โฉนด", **dict(fields, **layout))
                rank.rank_listings([r] + rows)
                self.assertEqual(r["tenure_class"], "leasehold")
                self.assertNotIn("comp", r)
                self.assertEqual((r["rank_score"], r["rank_tier"]), (39, "standard"))
                self.assertFalse(rank.acquisition(r))
        # A genuine dual offer still strips, and a short rent term is not a lease.
        for name in ("ขาย/ให้เช่า", "ขาย/ให้เช่า 1 ปี"):
            self.assertEqual(rank.thai_tenure({"name": name, "title": "โฉนด"}), "freehold")

    def test_tenancy_rights_and_long_lease_wording_are_never_freehold_top_picks(self):
        # Tenant-marketing removal must not eat "ผู้เช่า 30 ปี" from the right to
        # be the tenant, and a bare "เช่าระยะยาว ขาย…" is no sale-or-rent offer.
        fields = dict(tp="apartment", t="", m2=45, rg="Koh Samui", a="")
        for layout in (dict(name="ขายสิทธิการเป็นผู้เช่า 30 ปี"),
                       dict(name="ที่ดินเช่าระยะยาว", desc="ขายสิทธิที่เหลือ 20 ปี"),
                       dict(name="ที่ดินเช่าระยะยาว ขายสิทธิที่เหลือ 20 ปี"),
                       dict(name="คอนโดลีซโฮลด์ 30 ปี"), dict(name="ขายคอนโดลีสโฮลด์"),
                       dict(name="ขายพร้อมผู้เช่า", desc="สัญญาเช่า 30 ปี")):
            with self.subTest(**layout):
                rows = [plot(i, 1000, name="Freehold condo", **fields) for i in range(1, 11)]
                r = plot(0, 700, title="โฉนด", **dict(fields, **layout))
                rank.rank_listings([r] + rows)
                self.assertEqual(r["tenure_class"], "leasehold")
                self.assertNotIn("comp", r)
                self.assertNotEqual(r["rank_tier"], "top")
                self.assertFalse(rank.acquisition(r))
        self.assertEqual(rank.thai_tenure({"name": "คอนโดลีซโฮลด์"}), "leasehold")
        # Genuine sale-or-rent offers, with or without a connector, still strip.
        for name in ("ขายหรือให้เช่า", "ให้เช่าหรือขาย", "ให้เช่า ขาย", "เช่าระยะยาว/ขาย",
                     "ขาย หรือเช่า ระยะยาว"):
            with self.subTest(name=name):
                self.assertEqual(rank.thai_tenure({"name": name, "title": "โฉนด"}), "freehold")
                self.assertEqual(rank.thai_tenure({"name": name}), "unknown")

    def samui_condo(self, **layout):
        fields = dict(tp="apartment", t="", m2=45, rg="Koh Samui", a="")
        rows = [plot(i, 1000, name="Freehold condo", **fields) for i in range(1, 11)]
        r = plot(0, 700, **dict(fields, **layout))
        rank.rank_listings([r] + rows)
        return r

    def test_rental_income_never_erases_a_lease_contract_for_sale(self):
        for layout in (dict(name="ขายสัญญาเช่าระยะยาว 30 ปี", desc="รายได้ค่าเช่า 8% ต่อปี"),
                       dict(name="Condo for sale on a 10-year lease", desc="Rental income 7%"),
                       dict(name="ขายพร้อมผู้เช่า", desc="สัญญาเช่า 360 เดือน"),
                       dict(name="มีผู้เช่า", desc="สัญญาเช่าระยะยาว"),
                       dict(name="Land for sale (10-year lease)", desc="Rental income 7%"),
                       dict(name="Condo for sale, 10-year lease", desc="Rental income 7%"),
                       # Selling or transferring the tenant's rights is a lease sale.
                       dict(name="ขายสิทธิ์ผู้เช่า 30 ปี"), dict(name="โอนสิทธิผู้เช่า"),
                       dict(name="โอนสิทธิผู้เช่า", desc="รายได้ค่าเช่า 8% ต่อปี"),
                       dict(name="มีผู้เช่า", desc="สัญญาเช่าระยะเวลา 30 ปี"),
                       # Any "N-year lease" / "on (a) lease" describing the asset is a lease sale.
                       dict(name="Sea view land on a 10-year lease", desc="Rental income 7%"),
                       dict(name="Villa on lease", desc="Rental income 7%"),
                       dict(name="Sea view condo, 10 year lease", desc="Rental pool"),
                       dict(name="Condo on a long-term lease"),
                       dict(desc="Rental income 7% under a 10-year lease"),
                       dict(desc="Sold with tenant on a 30-year lease")):
            with self.subTest(**layout):
                r = self.samui_condo(title="โฉนด", **layout)
                self.assertEqual(r["tenure_class"], "leasehold")
                self.assertNotIn("comp", r)
                self.assertEqual((r["rank_score"], r["rank_tier"]), (39, "standard"))
                self.assertFalse(rank.acquisition(r))

    def test_ownership_sale_and_negated_lease_keep_freehold_pricing(self):
        # กรรมสิทธิ์ (ownership) then a tenant note is not สิทธิ์…ผู้เช่า, and a
        # negated lease label is no lease evidence.
        for layout in (dict(name="ขายกรรมสิทธิ์", desc="ผู้เช่าเดิมอยู่ถึงสิ้นปี"),
                       dict(name="ขายขาด ไม่ใช่ลีซโฮลด์"), dict(name="ขายขาด ไม่ใช่ลีสโฮลด์"),
                       dict(name="Freehold, not leasehold"), dict(name="Non-leasehold condo")):
            with self.subTest(**layout):
                r = self.samui_condo(freehold=True, **layout)
                self.assertEqual(r["tenure_class"], "freehold")
                self.assertEqual(r["comp"]["discount_pct"], 30)
                self.assertEqual((r["rank_score"], r["rank_tier"]), (76, "top"))
        for name in ("ลีซโฮลด์", "ลีสโฮลด์", "ขายสิทธิ์การเช่า ๒๐ ปี", "เช่า ๓๐ ปี"):
            self.assertEqual(rank.thai_tenure({"name": name, "title": "โฉนด"}), "leasehold")

    def test_tenanted_land_keeps_freehold_discount_for_sitting_tenant_contracts(self):
        for desc in ("Sold with a sitting tenant on a 10-year lease",
                     "ขายพร้อมผู้เช่า สัญญาเช่าระยะ 1 ปี",
                     "ขายพร้อมผู้เช่า ห้องมุม สัญญาเช่าระยะ ๑ ปี"):
            with self.subTest(desc=desc):
                r = plot(0, 70, name="Freehold land for sale", desc=desc)
                rank.rank_listings([r] + peers(10))
                self.assertEqual(r["tenure_class"], "freehold")
                self.assertEqual(r["comp"]["discount_pct"], 30)
                self.assertEqual(r["rank_tier"], "top")

    def test_land_lease_sales_never_reach_top_picks(self):
        # A verified view or a price cut can qualify a plot even without a comp.
        for name in ("Tenanted land for sale on a 10-year lease",
                     "Tenanted land on a 10-year lease", "Tenanted land for sale (12-month lease)",
                     "Tenanted, 10-year lease rights for sale", "30-year lease", "เซ้ง", "Leasehold",
                     "ขายพร้อมผู้เช่า สัญญาเช่าระยะ 30 ปี", "ขายสัญญาเช่าระยะ 1 ปี"):
            with self.subTest(name=name):
                r = plot(0, 70, name=name, desc="Rental income 7%", view_verified=True,
                         total_drop_pct=20)
                rows = rank.rank_listings([r] + peers(10))
                self.assertEqual(r["tenure_class"], "leasehold")
                self.assertNotIn("comp", r)
                self.assertFalse(rank.acquisition(r))
                self.assertNotEqual(r["rank_tier"], "top")
                self.assertNotIn(r, rank.preview_rows(rows))

    def test_sitting_tenant_contract_never_overrides_ownership(self):
        f = dict(tp="villa", m2=200, living_m2=200)
        for desc in ("ขายพร้อมผู้เช่า สัญญาเช่า 1 ปี", "ขายพร้อมผู้เช่า มีสัญญาเช่า",
                     "ขายพร้อมผู้เช่า ห้องมุม สัญญาเช่า ๑ ปี", "Sold with tenant (10-year contract)",
                     "ขายพร้อมผู้เช่า ห้องมุม สัญญาเช่าระยะเวลา ๑ ปี",
                     "ขายพร้อมผู้เช่า ห้องมุม สัญญาเช่าระยะสั้น 1 ปี", "ขายพร้อมผู้เช่า สัญญาเช่าระยะสั้น",
                     "Sold with tenant on a 10-year lease",
                     "Sold with tenant on a 10-year contract",
                     "Rental income 7% under a 10-year contract",
                     "Tenanted, with a 6 month lease agreement"):
            with self.subTest(desc=desc):
                r = plot(0, 700, freehold=True, name="Villa for sale", desc=desc, **f)
                rank.rank_listings([r] + [plot(i, 1000, **f) for i in range(1, 7)])
                self.assertEqual(r["tenure_class"], "freehold")
                self.assertEqual(r["comp"]["discount_pct"], 30)
                self.assertEqual(rank.thai_tenure({"name": "Villa", "desc": desc}), "unknown")
        # Without tenant wording a lease contract is still the interest sold.
        self.assertEqual(rank.thai_tenure({"title": "โฉนด", "desc": "สัญญาเช่า 1 ปี"}), "leasehold")

    def test_rental_marketing_never_overrides_explicit_freehold(self):
        f = dict(tp="villa", m2=200, living_m2=200)
        for desc in ("Includes leasing services", "Rental income under a 10-year contract",
                     "ขายพร้อมผู้เช่า 1 ปี", "รายได้ค่าเช่า 8% ต่อปี", "Ready to lease", "Ready to rent",
                     "In the rental pool", "Rental income 7%", "Sold with tenant"):
            with self.subTest(desc=desc):
                r = plot(0, 700, freehold=True, name="Villa for sale", desc=desc, **f)
                rank.rank_listings([r] + [plot(i, 1000, **f) for i in range(1, 7)])
                self.assertEqual(r["tenure_class"], "freehold")
                self.assertEqual(r["comp"]["discount_pct"], 30)
                # Without ownership evidence it stays unclear, never freehold.
                self.assertEqual(rank.thai_tenure({"name": "Villa", "desc": desc}), "unknown")
        # A lease alongside rental marketing still wins.
        self.assertEqual(rank.thai_tenure({"title": "โฉนด", "desc": "Rental income 7%, 30 year lease"}),
                         "leasehold")

    def test_age_and_experience_are_not_lease_terms(self):
        for name in ("30 years old house", "30 yrs in business", "30y"):
            self.assertEqual(rank.thai_tenure({"name": name}), "unknown")
        for name in ("30 yrs lease", "30 year term", "Long-term lease", "30 years lease term"):
            self.assertEqual(rank.thai_tenure({"name": name}), "leasehold")

    def test_thai_company_wording_overrides_deed_and_lease(self):
        for phrase in ("ขายพร้อมบริษัท", "พร้อมบริษัทไทย", "ในนามบริษัท", "บริษัท", "ถือหุ้น"):
            with self.subTest(phrase=phrase):
                self.assertEqual(rank.thai_tenure({"name": phrase, "t": "Chanote", "lease_years": 30}),
                                 "company_share")
        self.assertEqual(rank.thai_tenure({"land_ownership": "บริษัท"}), "company_share")

    def test_company_byline_is_not_an_ownership_claim(self):
        for field in ("name", "desc"):
            byline = {field: "บริษัท ตัวอย่าง จำกัด"}
            self.assertEqual(rank.thai_tenure(byline), "unknown")
            self.assertEqual(rank.thai_tenure(dict(byline, t="Chanote")), "freehold")
            self.assertEqual(rank.thai_tenure(dict(byline, tenure="leasehold")), "leasehold")

    def test_district_sanity_screen_includes_rare_interests_without_pricing_them(self):
        for offer in ("leasehold", "company shares"):
            r = plot(0, 3, name=offer)
            rank.rank_listings([r] + peers())
            self.assertTrue(r["price_suspect"])
            self.assertNotIn("comp", r)
            r["usd"] = 100 * r["m2"]
            rank.rank_listings([r] + peers())
            self.assertNotIn("price_suspect", r)
            self.assertEqual(r["comp_thin_n"], 0)

    def test_view_sale_recovers_ten_peers_across_portals_and_softens_if_thinned(self):
        for title in ("Chanote", "Chanote (verify)"):
            r = plot(0, 30, t=title, view_verified=True)
            rows = [r] + peers(9, t="Chanote (Thai)") + [plot(10, t="Chanote")]
            rank.rank_listings(rows)
            self.assertEqual((r["rank_tier"], r["comp"]["n"], r["comp"]["discount_pct"]),
                             ("top", 10, 70))
            rows[-1]["tenure"] = "leasehold"
            rank.rank_listings(rows)
            self.assertEqual((r["rank_tier"], r["comp"]["n"], r["comp"]["confidence"]),
                             ("top", 9, "low"))
            self.assertNotIn("discount_pct", r["comp"])
            self.assertFalse(any("verify price" in x for x in r["rank_reasons"]))

    def test_ordinary_unknown_deep_discounts_need_verification(self):
        for tp in ("land", "apartment"):
            fields = dict(tp=tp, t="", m2=100 if tp == "apartment" else 1600)
            r = plot(0, 30, view_verified=True, **fields)
            rows = [r] + peers(8, **fields) + [plot(9, tenure="leasehold", **fields)]
            rank.rank_listings(rows)
            self.assertEqual(r["rank_tier"], "weak")
            self.assertIn("⚠ verify price and area", r["rank_reasons"])
            self.assertTrue(r["comp"]["verify"])
            rank.rank_listings(rows + [plot(10, tenure="company shares", **fields)])
            self.assertEqual(r["rank_tier"], "top")
            self.assertNotIn("verify", r["comp"])
            self.assertNotIn("discount_pct", r["comp"])

    def test_excluded_distant_lease_does_not_waive_local_verification(self):
        r = plot(0, 30, t="")
        distant = plot(10, lat=7.86, a="Other", tenure="leasehold")
        rank.rank_listings([r] + peers(9) + [distant])
        self.assertIn("⚠ verify price and area", r["rank_reasons"])
        self.assertEqual(r["rank_tier"], "weak")

    def test_thin_premiums_keep_actual_percentile_only_for_weak_floor(self):
        plain = dict(t="", v="none", view_score=0, m2=5000)
        for n in (5, 6, 9):
            for price, tier in [(100, "standard"), (100.01, "weak"), (578, "weak")]:
                r = plot(0, price, **plain)
                rank.rank_listings([r] + peers(n, **plain))
                self.assertEqual(r["rank_tier"], tier)
                self.assertLess(r["rank_score"], 25)
                self.assertNotIn("discount_pct", r["comp"])
        # Three of seven peers cost more. Their actual percentile clears
        # the weak floor without awarding a score bonus to this premium.
        r = plot(0, 110, **plain)
        rank.rank_listings([r] + peers(4, **plain) + peers(3, 5, price=120, **plain))
        self.assertEqual(r["rank_tier"], "standard")
        self.assertLess(r["rank_score"], 25)

    def test_explicit_freehold_keeps_local_discount_with_five_unlabelled_sales(self):
        r = plot(0, 75, t="Chanote (verify)", name="Freehold view plot")
        rank.rank_listings([r] + peers(t="verify title") + peers(10, 10, price=300, t="leasehold"))
        self.assertEqual((r["tenure_class"], r["comp"]["n"], r["comp"]["discount_pct"]),
                         ("freehold", 5, 25))
        self.assertTrue(rank.acquisition(r))

    def test_shared_sale_pool_and_separate_lease_benchmark_on_replay(self):
        r = plot(0, 75)
        free = [plot(i, 90+i) for i in range(1, 14)]
        lease = [plot(i, 2000+i, tenure="leasehold") for i in range(14, 26)]
        rows = [r] + free + lease + [plot(i, 100, t="", lat=8 + i / 10000) for i in range(40, 60)]
        rank.rank_listings(rows)
        self.assertEqual(r["comp"]["n"], 33)
        self.assertLess(r["bench"]["usd_m2"], 110)
        self.assertNotIn("price_suspect", r)
        self.assertEqual(lease[0]["comp"]["n"], 11)
        self.assertEqual(lease[0]["bench"]["conf"], "low")
        self.assertNotIn("score", lease[0]["bench"])
        r["desc"] = "30 year lease plus BVI share"
        rank.rank_listings(rows)
        self.assertEqual(r["tenure_class"], "company_share")
        self.assertEqual(r["comp_thin_n"], 0)
        self.assertNotIn("comp", r)
        self.assertNotIn("bench", r)
        self.assertFalse(rank.acquisition(r))

    def test_only_supported_unknowns_can_publish_discounts(self):
        for title, n, supported in [("", 9, False), ("", 10, True),
                                    ("leasehold", 12, False), ("company shares", 12, False)]:
            with self.subTest(title=title, n=n):
                r = plot(0, 70, t=title)
                excluded = peers(15, 20, price=200, t="leasehold" if not title else "Chanote")
                rank.rank_listings([r] + peers(n, t=title) + excluded)
                self.assertEqual(r["comp"]["n"], n)
                self.assertEqual(rank.acquisition(r), supported)
                if not supported:
                    self.assertEqual(r["comp"]["confidence"], "low")
                    self.assertTrue({"priority", "discount_pct", "value"}.isdisjoint(r["comp"]))
                    self.assertFalse(any("cheaper" in x for x in r["rank_reasons"]))

    def test_local_before_region_with_same_tenure(self):
        r = plot(0, 70)
        distant = [plot(i, 150, lat=7.86 + i / 10000, a="Other") for i in range(20, 40)]
        rows = [r] + peers(4) + distant + peers(20, 40, t="leasehold")
        rank.rank_listings(rows)
        self.assertEqual((r["comp"]["scope"], r["comp"]["n"]), ("region", 24))
        self.assertEqual(r["comp"]["confidence"], "low")
        rank.rank_listings(rows + [plot(5)])
        self.assertEqual((r["comp"]["radius_km"], r["comp"]["n"]), (3, 5))
        self.assertEqual(r["comp"]["discount_pct"], 30)

    def test_apartments_never_borrow_a_different_tenure(self):
        fields = dict(tp="apartment", m2=100)
        r = plot(0, 75, **fields)
        rank.rank_listings([r] + peers(15, price=200, t="leasehold", **fields)
                           + peers(5, 20, t="verify title", **fields))
        self.assertEqual(r["comp"]["n"], 5)
        self.assertNotIn("bench", r)


def condo(i, price=1000, **fields):
    """A plain Thai condo: no view, motivation or tenure label, so price alone decides the tier."""
    return plot(i, price, **dict(dict(tp="apartment", t="", m2=45, v="none", view_score=0), **fields))


class RegionalThaiCondos(unittest.TestCase):
    def phuket(self, r, n=8):
        # One same-district peer: only the Phuket-wide size band is deep enough.
        return [r, condo(1)] + [condo(i, a=f"District {i}") for i in range(2, n + 2)]

    def test_regional_pool_keeps_parity_floor_without_price_points(self):
        for price, tier in [(1000, "standard"), (700, "standard"), (1500, "weak")]:
            with self.subTest(price=price):
                r = condo(0, price)
                rank.rank_listings(self.phuket(r))
                self.assertEqual((r["comp"]["scope"], r["comp"]["confidence"]), ("region", "low"))
                self.assertNotIn("discount_pct", r["comp"])
                self.assertLess(r["rank_score"], 25)
                self.assertEqual(r["rank_tier"], tier)
                self.assertFalse(rank.acquisition(r))
                self.assertFalse(any("cheaper" in x for x in r["rank_reasons"]))

    def test_regional_floor_matches_a_district_pool_at_parity(self):
        regional, district = condo(0), condo(0, a="Kathu")
        rank.rank_listings(self.phuket(regional))
        # Half of these district peers cost more: the subject sits at their median.
        rank.rank_listings([district] + [condo(i, 950 + 10 * i, a="Kathu") for i in range(1, 11)])
        self.assertEqual(district["comp"]["scope"], "area")
        self.assertEqual(regional["rank_tier"], district["rank_tier"])

    def test_island_band_is_the_local_market(self):
        for island in ("Koh Samui", "Koh Phangan", "Koh Chang"):
            with self.subTest(island=island):
                fields = dict(rg=island, a="", name="Freehold condo")
                r = condo(0, 700, **fields)
                rank.rank_listings([r] + [condo(i, **fields) for i in range(1, 11)])
                self.assertEqual((r["comp"]["scope"], r["comp"]["n"], r["comp"]["discount_pct"]),
                                 ("area", 10, 30))
                self.assertIn("💰 cheaper than 100% of similar homes per m² in " + island,
                              r["rank_reasons"])

    def test_island_pool_ignores_the_locality_field(self):
        for island in ("Koh Samui", "Koh Phangan", "Koh Chang"):
            with self.subTest(island=island):
                fields = dict(rg=island, name="Freehold condo")
                ask = []
                for a in ("Bo Phut", ""):
                    r = condo(0, 700, **dict(fields, a=a))
                    rows = ([condo(i, 1000, **dict(fields, a="Bo Phut")) for i in range(1, 6)]
                            + [condo(i, 500, **dict(fields, a="")) for i in range(6, 16)])
                    rank.rank_listings([r] + rows)
                    ask.append((r["comp"]["scope"], r["comp"]["n"], r["comp"].get("discount_pct"),
                                r["rank_tier"]))
                self.assertEqual(ask[0], ask[1])
                self.assertEqual(ask[0][:3], ("area", 15, -40))

    def test_regional_condo_gets_no_benchmark_deal(self):
        # Ten Phuket-wide peers set a regional comp. Twelve larger Kathu
        # condos give the separate district benchmark a deep discount.
        r = condo(0, a="Kathu", v="sea_view", view_score=75, name="Freehold condo")
        rows = [r] + [condo(i, a=f"District {i}") for i in range(1, 11)]
        rows += [condo(i, 3000 + 10 * i, a="Kathu", m2=90, name="Freehold condo") for i in range(20, 32)]
        rank.rank_listings(rows)
        self.assertEqual(r["comp"]["scope"], "region")
        self.assertEqual((r["bench"]["lvl"], r["bench"]["n"], r["bench"]["conf"]), ("district", 12, "high"))
        self.assertGreaterEqual(r["bench"]["disc"], rank.DEAL_DISCOUNT)
        self.assertFalse(rank.bench_deal(r))
        self.assertFalse(any(x.startswith("💎") for x in r["rank_reasons"]))
        self.assertEqual((r["rank_score"], r["rank_tier"]), (39, "standard"))
        # An indicative local comp declines the price signal in the same way.
        local = dict(r, comp=dict(r["comp"], scope="area", discount_pct=40))
        local["comp"].pop("confidence")
        self.assertTrue(rank.bench_deal(local))
        self.assertFalse(rank.bench_deal(dict(local, comp=dict(local["comp"], confidence="low"))))

    def test_island_benchmark_ignores_the_locality_field(self):
        for island in ("Koh Samui", "Koh Phangan", "Koh Chang"):
            with self.subTest(island=island):
                out = []
                for a in ("", "Bo Phut"):
                    fields = dict(rg=island, name="Freehold condo")
                    r = condo(0, 700, a=a, v="sea_view", view_score=75, **fields)
                    rows = [r] + [condo(i, 900 + i, a="", **fields) for i in range(1, 11)]
                    rows += [condo(i, 3210 + 10 * (i - 20), a="Bo Phut", m2=90, **fields) for i in range(20, 32)]
                    rank.rank_listings(rows)
                    out.append((r["bench"], r["rank_score"], r["rank_tier"], r["rank_reasons"],
                                rank.bench_deal(r), rank.priority(r)[:3]))
                self.assertEqual(out[0], out[1])
                self.assertNotEqual(out[0][0]["lvl"], "district")
                self.assertNotIn("flag", out[0][0])
                self.assertEqual(out[0][2], "top")

    def test_thin_regional_condo_pool_gets_no_benchmark_deal(self):
        # Four other-district peers: no comp at all, yet the district
        # benchmark still sees twelve larger Kathu units far above it.
        for n in (4, 10):
            with self.subTest(n=n):
                r = condo(0, a="Kathu", v="sea_view", view_score=75, name="Freehold condo")
                rows = [r] + [condo(i, a=f"District {i}") for i in range(1, n + 1)]
                rows += [condo(i, 3000 + 10 * i, a="Kathu", m2=90, name="Freehold condo") for i in range(20, 32)]
                rank.rank_listings(rows)
                self.assertGreaterEqual(r["bench"]["disc"], rank.DEAL_DISCOUNT)
                self.assertFalse(rank.bench_deal(r))
                self.assertFalse(any(x.startswith("💎") for x in r["rank_reasons"]))
                self.assertEqual((r["rank_score"], r["rank_tier"]), (39, "standard"))
        # A supported local comp is needed, and a thin one is not enough.
        local = dict(r, comp=dict(r["comp"], scope="area", discount_pct=40, n=10))
        local["comp"].pop("confidence")
        self.assertTrue(rank.bench_deal(local))
        self.assertFalse(rank.bench_deal(dict(local, comp=dict(local["comp"], n=rank.MIN_LOCAL_PEERS - 1))))
        self.assertFalse(rank.bench_deal(dict(local, comp={})))

    def test_suspiciously_cheap_regional_and_island_asks_are_blocked(self):
        for fields in (dict(), dict(rg="Koh Samui", a="")):
            with self.subTest(**fields):
                r = condo(0, 100, view_verified=True, v="sea_view", view_score=90, **fields)
                rows = (self.phuket(r) if not fields
                        else [r] + [condo(i, **fields) for i in range(1, 11)])
                rank.rank_listings(rows)
                self.assertEqual(r["rank_tier"], "weak")
                self.assertEqual(r["rank_reasons"][0], "⚠ suspiciously cheap")
                self.assertNotIn("comp", r)
                self.assertFalse(rank.acquisition(r))

    def test_national_only_pool_still_flags_typo_prices(self):
        r = condo(0, 100, rg="Nan", a="")
        rank.rank_listings([r] + [condo(i, rg=f"Province {i}", a="") for i in range(1, 10)])
        self.assertEqual(r["rank_reasons"][0], "⚠ suspiciously cheap")
        self.assertEqual(r["rank_tier"], "weak")


class Pricing(unittest.TestCase):
    def test_thai_price_guard_keeps_bank_npa_among_small_town_plots(self):
        # Mae Sot BAM ask: 19.7 rai at about ฿355k/rai. Town lots dominate
        # the district median, but the five other large plots support this ask.
        district = dict(rg="Tak", a="Mae Sot", v="", view_score=0)
        for marker in [dict(npa_code="example"), dict(npa=True),
                       dict(distress_type="bank_npa"), dict(distress_type="amc_npa")] + [
                dict(rb=f"src:{src}+acc+16") for src in
                ("bam", "sam-npa", "ktb-npa", "krungsri-npa", "ghb-npa")]:
            with self.subTest(marker=marker):
                bank = plot(0, m2=31592, usd=194444, distressed=True, price_suspect=True,
                            **district, **marker)
                portal = plot(1, m2=31592, usd=194444, rb="src:dotproperty", **district)
                large = peers(5, 2, m2=32000, usd=288000, **district)
                town = peers(10, 7, price=150, **district)
                rank.rank_listings([bank, portal] + large + town)
                self.assertTrue(portal["price_suspect"])
                self.assertNotIn("price_suspect", bank)
                self.assertTrue(bank["distressed"])
                self.assertNotEqual(bank["rank_tier"], "weak")
                self.assertFalse(any("verify price" in reason for reason in bank["rank_reasons"]))
                self.assertEqual(bank["comp"]["n"], 5)
                self.assertEqual(large[0]["comp"]["n"], 5)

    def test_thai_price_guard_still_checks_court_auctions(self):
        for marker in [dict(rb="src:led+acc+16"), dict(distress_type="court_auction")]:
            auction = plot(0, 4, **marker)
            self.assertTrue(th_distress_signals.is_npa(auction))
            rank.rank_listings([auction] + peers())
            self.assertTrue(auction["price_suspect"])

    def test_thai_price_guard_precedes_view_and_size_bands_and_clears_on_repair(self):
        r = plot(0, 4, rg="Surat-thani", a="Koh-samui", view_verified=True,
                 distressed=True, comp={"priority": True}, distress=90, upm=100)
        # Cheap-looking view peers alone would promote the subject. Most of
        # the district is in a different size band with no measured view.
        views = peers(10, price=6, rg="Koh Samui", a="")
        others = peers(15, 20, rg="Surat Thani", a="เกาะสมุย", m2=8000,
                       usd=800000, v="", view_score=0)
        rows = [r] + views + others
        for row in rows:
            row.update(lat=9.5 + int(row["code"]) / 1000, lon=100)
        preview = rank.prepare_feeds(rows)
        self.assertEqual(len(rows), 26)
        self.assertTrue(r["price_suspect"])
        self.assertIn("district median", r["rank_reasons"][0])
        self.assertEqual(r["rank_tier"], "weak")
        self.assertNotIn("distressed", r)
        self.assertNotIn("comp", r)
        self.assertNotIn(r["u"], [x["u"] for x in preview["rows"]])
        self.assertEqual(views[0]["comp"]["n"], 9)
        r["usd"] = 5 * 1600  # exactly 5%, no longer below the cutoff
        rank.rank_listings(rows)
        self.assertNotIn("price_suspect", r)
        self.assertEqual(views[0]["comp"]["n"], 10)
        self.assertTrue(rank.acquisition(r))

    def test_thai_price_guard_requires_five_other_eligible_district_land_asks(self):
        r = plot(0, 3, a="Hua-hin", rg="Prachuap Khiri Khan")
        local = peers(4, a="Hua Hin", rg="Prachuap-Khiri-Khan")
        for change in [dict(a="Other"), dict(rg="Other"), dict(tp="villa"), dict(area_est=True),
                       dict(price_is_official=True), dict(cf="USA"), dict(m2=None)]:
            rank.rank_listings([r] + local + [dict(local[0], u="extra", **change)])
            self.assertNotIn("price_suspect", r)
        rank.rank_listings([r] + local + [dict(local[0], u="extra")])
        self.assertTrue(r["price_suspect"])
        for change in [dict(a=""), dict(cf="USA"), dict(tp="house")]:
            other = plot(0, 3, **change)
            rank.rank_listings([other] + peers(10, **change))
            self.assertNotIn("price_suspect", other)

    def test_unsized_land_neither_receives_nor_supplies_a_comp(self):
        project = plot(0, upm=1.43, comp={"priority": True})
        del project["m2"]
        self.assertEqual(rank.comparison(project), (0, []))
        rows = peers()
        rank.rank_listings(rows + [project])
        self.assertFalse(any("comp" in r for r in rows + [project]))
        rank.rank_listings(rows + [project, plot(6)])
        self.assertEqual(rows[0]["comp"]["n"], 5)
        self.assertNotIn("comp", project)

    def test_peer_stats_exclude_one_subject_even_with_ties(self):
        for prices in ([2, 3, 4, 4, 6, 7], [1, 2, 3, 3, 3, 4, 8]):
            for i, price in enumerate(prices):
                others = prices[:i] + prices[i + 1:]
                self.assertEqual(rank.peer_stats(prices, price),
                                 (median(others), sum(p > price for p in others) / len(others)))

    def test_local_median_discount_and_rai_ignore_source_upm(self):
        r = plot(0, 75, upm=999, view_verified=True)
        rows = [r] + [plot(i, p) for i, p in enumerate([60, 90, 100, 110, 200], 1)]
        rank.rank_listings(rows + peers(20, 10, price=500, a="Other", lon=98.7))
        self.assertEqual(r["comp"], dict(scope="radius", radius_km=3, n=5, usd_m2=100, usd_rai=160000,
                                         confidence="local", view_matched=True,
                                         fair_usd=160000, discount_pct=25, value=55, priority=True))
        self.assertEqual(r["upm"], 999)

    def test_view_to_view_across_district_boundary_then_mixed(self):
        r = plot(0, 85)
        mixed = peers(8, 10, v="", view_score=0, price=60)
        rows = [r] + peers(4) + mixed
        rank.rank_listings(rows + [plot(8, a="Other")])
        self.assertEqual((r["comp"]["scope"], r["comp"]["n"], r["comp"]["usd_m2"]), ("radius", 5, 100))
        rank.rank_listings(rows)
        self.assertEqual((r["comp"]["scope"], r["comp"]["n"], r["comp"]["usd_m2"]), ("radius", 12, 60))
        self.assertFalse(r["comp"]["view_matched"])
        self.assertFalse(rank.acquisition(r))
        self.assertLess(r["comp"]["discount_pct"], 0)

    def test_only_other_eligible_asks_can_meet_sample_floor(self):
        r = plot(0, 75)
        rows = [r] + peers(4)
        for change in [dict(usd=None), dict(usd=float("nan")), dict(m2=0), dict(m2=30_000),
                       dict(area_est=True), dict(price_is_official=True), dict(deal=["blocked"]),
                       dict(restricted_foreign=True), dict(tp="house"), dict(cf="USA"),
                       dict(rg="Krabi"), dict(rb="src:snowrecon"), dict(u=r["u"])]:
            rank.rank_listings(rows + [plot(9, **change)] + peers(12, 20, rg="Another"))
            self.assertNotIn("comp", r, change)
        rank.rank_listings(rows + [plot(9), plot(9)])
        self.assertNotIn("comp", r)

    def test_thai_island_aliases_do_not_pull_in_the_mainland(self):
        for label, province, aliases in [
            ("Koh Samui", "Surat Thani", ["Koh-samui", "Ko Samui", "KohSamui", "เกาะสมุย", "เกาะสมุย สุราษฎร์ธานี"]),
            ("Koh Phangan", "Surat Thani", ["Koh Phangan", "Ko Pha Ngan", "Phangan", "เกาะพะงัน", "เกาะพะงัน สุราษฎร์ธานี"]),
            ("Koh Chang", "Trat", ["Ko Chang", "Koh Chang", "KohChang", "เกาะช้าง", "เกาะช้าง ตราด"]),
        ]:
            r = plot(0, 80, rg=f"{label} ({province})")
            island = [plot(i, rg=province, a=a) for i, a in enumerate(aliases, 1)]
            for row in island:
                self.assertEqual(rank.market_area(row), (label, ""))
                self.assertEqual(rank.market_area(plot(0, rg=row["a"])), (label, "kata"))
            y, x = {"Koh Samui": (9.5, 100), "Koh Phangan": (9.73, 100.01), "Koh Chang": (12.05, 102.32)}[label]
            for i, row in enumerate([r] + island):
                row.update(lat=y + i / 1000, lon=x)
            rank.rank_listings([r] + island + peers(10, 10, rg=province, price=50, lat=y, lon=x))
            self.assertEqual((r["comp"]["scope"], r["comp"]["n"]), ("radius", 5))
            self.assertEqual(r["comp"]["discount_pct"], 20)

    def test_thai_province_spellings_share_one_market(self):
        for canonical, aliases in [
            ("Phang Nga", ["Phangnga", " Phang  Nga ", "Phang-Nga", "พังงา", "PHANG_NGA"]),
            ("Krabi", ["Krabi/Andaman", " Krabi / Andaman ", "กระบี่", "Krabi", "KRABI"]),
        ]:
            rows = [plot(0, 80, rg=canonical, a="")] + [
                plot(i, rg=rg, a=canonical) for i, rg in enumerate(aliases, 1)]
            self.assertEqual({rank.market_area(r) for r in rows}, {(canonical, "")})
            rank.rank_listings(rows)
            self.assertEqual(rows[0]["comp"]["n"], 5)
        self.assertEqual(rank.market_area(plot(0, cf="USA", rg="Phangnga"))[0], "Phangnga")

    def test_tiny_area_cannot_supply_a_peer_or_qualify_even_by_beds_or_view(self):
        for tp, minimum in [("land", 50), ("villa", 15), ("house", 15), ("apartment", 15)]:
            with self.subTest(tp=tp):
                rows = peers(5, tp=tp, m2=minimum, beds=2)
                tiny = plot(0, tp=tp, m2=minimum - .1, beds=2, view_verified=True, distress=100)
                if tp == "villa":
                    tiny.update(living_m2=.1, m2=500, usd=3950000)
                self.assertEqual(rank.comparison(tiny), (0, []))
                self.assertEqual(rank.comparison(dict(tiny, m2=-1, living_m2=-1)), (0, []))
                rank.rank_listings(rows + [tiny])
                self.assertFalse(any("comp" in r for r in rows + [tiny]))
                self.assertEqual(tiny["rank_tier"], "weak")
                rank.rank_listings(rows + [plot(6, tp=tp, m2=minimum), tiny])
                self.assertEqual(rows[0]["comp"]["n"], 5)
                self.assertNotIn("comp", tiny)

    def test_premiums_above_500_percent_are_withheld_from_display_and_sort(self):
        r = plot(0, 600, view_verified=True)
        rank.rank_listings([r] + peers())
        self.assertEqual(r["comp"]["discount_pct"], -500)
        r["usd"] += 1
        preview = rank.prepare_feeds([r] + peers())
        self.assertNotIn("comp", r)
        self.assertNotIn("comp", next(x for x in preview["rows"] if x["u"] == r["u"]))

    def test_discount_beyond_half_price_needs_ten_other_asks(self):
        for price, n, promoted in [(50, 5, True), (49.99, 9, False), (20, 5, False), (30, 10, True)]:
            with self.subTest(price=price, n=n):
                r = plot(0, price, view_verified=True, distress=100)
                rank.rank_listings([r] + peers(n))
                self.assertEqual(r["comp"].get("priority", False), promoted)
                self.assertEqual(rank.acquisition(r), promoted)
                self.assertEqual(r["rank_tier"], "top" if promoted else "weak")
                if not promoted:
                    self.assertIn("⚠ verify price and area", r["rank_reasons"])
                    self.assertTrue(r["comp"]["verify"])
                    self.assertEqual(r["comp"]["confidence"], "low")
                    self.assertEqual(swipe_deck.score(r), swipe_deck.score(dict(r, comp=None)))

    def test_photo_required_for_promotion_even_on_saved_annotations(self):
        r = plot(0, 75)
        rank.rank_listings([r] + peers())
        self.assertTrue(rank.acquisition(r))
        for images in (None, [], [None, " "]):
            missing = dict(r, imgs=images)
            self.assertFalse(rank.acquisition(missing))
            rank.rank_listings([missing] + peers())
            self.assertNotIn("priority", missing["comp"])

    def test_lot_and_living_areas_never_mix(self):
        r = plot(0, tp="villa", living_m2=500, plot_m2=1000, usd=250000)
        lots = peers(tp="villa", m2=500, plot_m2=500)
        rank.rank_listings([r] + lots)
        self.assertNotIn("comp", r)
        rank.rank_listings([r] + lots + peers(5, 10, tp="villa", living_m2=500, usd=500000))
        self.assertEqual(r["comp"]["fair_usd"], 500000)
        self.assertNotIn("usd_rai", r["comp"])
        rank.rank_listings(lots + [plot(21, tp="villa", m2=7000, plot_m2=7000)])
        self.assertNotIn("comp", lots[0])

    def test_blocked_and_discount_outliers_do_not_get_promoted(self):
        for change in [dict(usd=16000), dict(lat=None), dict(area_est=True), dict(poa=True),
                       dict(restricted_foreign=True), dict(deal=["blocked"])]:
            r = plot(0, 70, view_verified=True, distress=100, **change)
            rank.rank_listings([r] + peers())
            self.assertNotIn("comp", r)
            self.assertEqual(r["rank_tier"], "weak")
        for change in [dict(loc_approx=True), dict(view_verified=False), dict(v="no_view")]:
            r = plot(0, 80, **change)
            rank.rank_listings([r] + peers())
            self.assertFalse(rank.acquisition(r))

    def test_measured_headland_and_fair_ask_qualify_but_proximity_alone_does_not(self):
        r = plot(0, v="", view_score=None, coast_km=.2)
        rank.rank_listings([r] + peers())
        self.assertFalse(rank.acquisition(r))
        r.update(view_deg=120, view_score=35, elev_m=30)
        rank.rank_listings([r] + peers())
        self.assertFalse(rank.acquisition(r))  # existing flat-lot view cap
        r["view_score"] = 50
        rank.rank_listings([r] + peers())
        self.assertTrue(rank.acquisition(r))
        self.assertEqual(r["comp"]["discount_pct"], 0)

    def test_seller_evidence_counts_once_and_improves_rank(self):
        strong = plot(0, 70, distress=60, pressure=80, days_on_market=400, drop_30d_pct=12)
        other = plot(1, 70)
        rows = [strong, other] + peers(15, 2)
        rank.rank_listings(rows)
        self.assertEqual((strong["comp"]["value"], other["comp"]["value"]), (100, 60))
        self.assertEqual(strong["rank_score"] - other["rank_score"], 15)
        self.assertEqual(strong["rank_tier"], "top")
        self.assertEqual(rank.motivation({"dom_src": 365})[0], 1)
        self.assertEqual(rank.motivation({"drop_30d_pct": 5})[0], .5)

    def test_replay_preview_privacy_and_stale_removal(self):
        r = plot(0, 80, view_verified=True, private_note="private", drop_30d_pct=4)
        rows = [r] + peers(15)
        first = rank.prepare_feeds(rows)
        preview = next(x for x in first["rows"] if x["u"] == r["u"])
        self.assertEqual(preview["tenure_class"], "freehold")
        self.assertEqual(preview["comp"], r["comp"])
        self.assertEqual(preview["drop_30d_pct"], 4)
        self.assertNotIn("private", json.dumps(preview))
        prior = deepcopy(rows)
        rank.prepare_feeds(rows[::-1])
        self.assertEqual(rows, prior)
        self.assertFalse(any("owner_pick" in x or "user_added" in x for x in rows))
        rank.prepare_feeds([r])
        self.assertNotIn("comp", r)


class RadiusPricing(unittest.TestCase):
    def test_smallest_supported_radius_and_price_per_living_metre(self):
        for delta, radius in ((.02, 3), (.04, 5), (.08, 10)):
            with self.subTest(radius=radius):
                home = plot(0, tp="house", living_m2=100, usd=9000)
                others = [plot(i, tp="house", living_m2=100, usd=10_000) for i in range(1, 5)]
                others.append(plot(5, lat=8 + delta, tp="house", living_m2=100, usd=12_000))
                others += peers(8, 10, tp="house", living_m2=210, usd=90_000)
                others += peers(8, 20, tp="house", living_unknown=True, m2=100)
                others += peers(8, 30, tp="villa", living_m2=100)
                rank.rank_listings([home] + others)
                c = home["comp"]
                self.assertEqual((c["radius_km"], c["n"], c["fair_usd"]), (radius, 5, 10000))
                self.assertTrue(c["view_matched"])
                self.assertNotIn("usd_rai", c)

    def test_mixed_then_wider_view_sample_and_no_self_duplicates(self):
        subject = plot(0, 90)
        near = peers(5, price=160, view_score=30)
        far = [plot(i, lat=8.06 + i / 1000, view_score=65) for i in range(10, 20)]
        clones = [dict(subject, u="duplicate"), dict(far[0], u="also-duplicate", view_score=68)]
        rows = [subject] + near + far[:-1] + clones
        rank.rank_listings(rows)
        c = subject["comp"]
        self.assertEqual((c["radius_km"], c["n"], c["view_matched"]), (3, 5, False))
        rank.rank_listings(rows + far[-1:])
        c = subject["comp"]
        self.assertEqual((c["radius_km"], c["n"], c["view_matched"]), (10, 10, True))
        self.assertEqual(c["discount_pct"], 10)
        rank.rank_listings(list(reversed(rows + far[-1:])))
        self.assertEqual(subject["comp"], c)

    def test_thin_or_regional_comp_preserves_view_selection_without_price_points(self):
        r = plot(0, 40, view_verified=True, pressure=60)
        nearby = peers(4)
        rank.rank_listings([r] + nearby)
        self.assertEqual(r["comp_thin_n"], 4)
        self.assertNotIn("comp", r)
        self.assertEqual(r["rank_tier"], "top")
        self.assertTrue(swipe_deck.special(r))
        view_score = swipe_deck.score(r)
        self.assertGreater(view_score, 0)
        score = r["rank_score"]
        distant = [plot(i, lat=7.86 + i / 10000, a="Other") for i in range(10, 25)]
        rank.prepare_feeds([r] + nearby + distant)
        c = r["comp"]
        self.assertEqual((c["scope"], c["confidence"], c["radius_km"], c["n"]), ("region", "low", None, 19))
        self.assertEqual(c["fair_usd"], 160000)
        self.assertTrue({"priority", "discount_pct", "value"}.isdisjoint(c))
        self.assertEqual(r["rank_score"], score)
        r.update(bench=dict(conf="high", n=30, disc=60, score=90))
        self.assertFalse(rank.bench_deal(r))
        self.assertFalse(rank.acquisition(dict(r, comp=dict(c, priority=True))))
        self.assertEqual(r["rank_tier"], "top")
        self.assertTrue(swipe_deck.special(r))
        self.assertEqual(swipe_deck.score(r), view_score)
        rank.rank_listings([r] + nearby + [plot(5)])
        self.assertNotIn("comp_thin_n", r)
        self.assertEqual(r["comp"]["confidence"], "low")  # >50% off needs ten peers

    def test_far_below_regional_asks_needs_verification_before_promotion(self):
        for fields in (dict(), dict(tp="house", living_m2=100, m2=100)):
            with self.subTest(**fields):
                r = plot(0, 10, view_verified=True, **fields)
                # Five distant peers: no local radius, only a regional cohort.
                distant = [plot(i, 101 + i % 5, lat=7.86 + i / 10000, a="Other", **fields)
                           for i in range(10, 15)]
                rank.rank_listings([r] + distant)
                self.assertIn("⚠ verify price: far below regional asks", r["rank_reasons"])
                self.assertNotIn("comp", r)
                # Held back from promotion, but not demoted below the parity floor.
                self.assertEqual(r["rank_tier"], "standard")
                self.assertFalse(rank.acquisition(r))
                # The warning survives publication of a non-top row.
                published = deepcopy(r)
                rank.prepare_feeds([published] + deepcopy(distant))
                self.assertNotIn("flag", published.get("bench") or {})
                self.assertEqual(published["rank_reasons"], [rank.VERIFY_REGIONAL])
                # At 20% of the regional median the exemption no longer applies.
                r = plot(0, 21, view_verified=True, **fields)
                rank.rank_listings([r] + distant)
                self.assertFalse(any("far below regional" in x for x in r["rank_reasons"]))

    def test_agricultural_land_and_missing_views(self):
        r = plot(0, 90, name="Rubber plantation", t="S.P.K.", view_score=None)
        farms = peers(10, t="Sor Por Kor", view_score=0)
        rank.prepare_feeds([r] + farms + peers(20, 20, price=400))
        self.assertEqual(r["comp"]["n"], 10)
        self.assertFalse(r["comp"]["view_matched"])
        self.assertEqual(r["comp"]["discount_pct"], 10)
        self.assertFalse(rank.acquisition(r))

    def test_approximate_and_unsampled_verified_views_do_not_need_a_price_signal(self):
        for fields in (dict(loc_approx=True), dict(m2=8500)):
            r = plot(0, view_verified=True, view_score=42, **fields)
            rank.rank_listings([r] + peers())
            self.assertEqual(r["rank_tier"], "top")
            self.assertNotIn("comp", r)
            self.assertTrue(swipe_deck.special(r))
            self.assertGreater(swipe_deck.score(r), 0)
            if r.get("loc_approx"):
                self.assertEqual(swipe_deck.score(r), swipe_deck.score(dict(r, coast_km=.01)))
            self.assertFalse(rank.acquisition(r))
            self.assertFalse(rank.bench_deal(r))

    def test_islands_and_samui_coast_are_land(self):
        for name, lat, lon in [
                ("Samet", 12.56, 101.45), ("Phi Phi Don", 7.737, 98.770),
                ("Lipe", 6.488, 99.302), ("Lone", 7.785, 98.365),
                ("Ngai", 7.41557, 99.20375), ("Mook", 7.3846, 99.29873),
                ("Kradan", 7.312, 99.251), ("Bulon", 6.831, 99.588),
                ("Kham (Trat)", 11.82, 102.46), ("Kham (Sattahip)", 12.573, 100.934),
                ("Taling Ngam", 9.435, 99.935), ("southwest Samui", 9.42374, 99.92873)]:
            self.assertFalse(th_local_comps.at_sea(lat, lon), name)
        # Phi Phi Don is distant from the mainland cluster, in the same district.
        phi = plot(0, lat=7.73925, lon=98.78476, rg="Krabi", a="Mueang-krabi")
        town = [plot(i, lat=8.07 + i / 1000, lon=98.91, rg="Krabi", a="Mueang Krabi")
                for i in range(1, 9)]
        rank.rank_listings([phi] + town)
        self.assertNotIn("pin_flag", phi)

    def test_sea_warning_keeps_comp_without_ranking_credit_or_peer_membership(self):
        r = plot(0, 70, lon=98, view_score=98, view_verified=True, coast_km=.01)
        others = peers(6)
        rank.rank_listings([r] + others)
        self.assertEqual(r["pin_flag"], "at sea")
        self.assertTrue(rank.market_ask(r))
        self.assertEqual(r["comp"]["n"], 6)
        # The at-sea ask never enters anyone else's comp set.
        self.assertTrue(all(x["comp"]["n"] == 5 for x in others))
        self.assertEqual(r["comp"]["fair_usd"], 160000)
        self.assertTrue({"priority", "discount_pct", "value"}.isdisjoint(r["comp"]))
        self.assertFalse(r["comp"]["view_matched"])
        self.assertEqual(rank.setting(r)[0], 0)
        self.assertFalse(rank.confirmed_open_view(r))
        self.assertEqual(r["rank_tier"], "standard")
        self.assertNotIn("⚠ missing or invalid pin", r["rank_reasons"])
        # Too few points for standard on its own; the soft pin keeps it there.
        self.assertLess(r["rank_score"], 25)
        self.assertEqual(swipe_deck.score(r), 8)
        self.assertTrue(swipe_deck.special(r))

    def test_thin_comps_alone_never_force_weak_or_open_promotion(self):
        plain = dict(v="none", view_score=0)
        r = plot(0, 50, **plain)
        rank.rank_listings([r] + peers(4, **plain))
        self.assertEqual(r["comp_thin_n"], 4)
        self.assertLess(r["rank_score"], 25)
        self.assertEqual(r["rank_tier"], "standard")
        self.assertFalse(rank.acquisition(dict(r, comp=dict(r.get("comp") or {}, priority=True))))
        # Any other penalty keeps the usual floor, even when parity would clear it.
        for fields in (dict(imgs=[]), dict(warn="x")):
            with self.subTest(**fields):
                bad = plot(0, 50, **plain, pressure=60, **fields)
                rank.rank_listings([bad] + peers(4, **plain))
                self.assertIn("comp_thin_n", bad)
                self.assertLess(bad["rank_score"], 25)
                self.assertGreaterEqual(bad["rank_score"] + rank.WEIGHTS["percentile"] / 2, 25)
                self.assertEqual(bad["rank_tier"], "weak")

    def test_placeholder_sea_pins_never_join_other_comp_sets(self):
        placeholders = [plot(i, 5, lat=10.0, lon=98.0) for i in range(10, 13)]
        others = peers(6)
        rank.rank_listings(others + placeholders)
        self.assertTrue(all(p["pin_flag"] == "at sea" for p in placeholders))
        self.assertTrue(all(x["comp"]["n"] == 5 and x["comp"]["fair_usd"] == 160000 for x in others))
        # Nor do they count toward, or drag down, the district price guard.
        cheap = plot(0, 3)
        rank.rank_listings([cheap] + peers(4) + [plot(9, 3, lat=10.0, lon=98.0)])
        self.assertNotIn("price_suspect", cheap)
        rank.rank_listings([cheap] + peers(5) + placeholders)
        self.assertTrue(cheap["price_suspect"])

    def test_sea_subject_needs_five_land_asks_for_the_district_price_guard(self):
        for n, suspect in ((4, False), (5, True), (6, True)):
            with self.subTest(n=n):
                sea = plot(0, 3, lat=10.0, lon=98.0, distressed=True)
                rank.rank_listings([sea] + peers(n))
                self.assertEqual(sea["pin_flag"], "at sea")
                self.assertEqual(bool(sea.get("price_suspect")), suspect)
                self.assertEqual("distressed" in sea, not suspect)
                self.assertEqual(sea["rank_tier"], "weak" if suspect else "standard")

    def test_placeholder_sea_pins_never_join_another_benchmark(self):
        r = plot(0, 15, view_verified=True, view_score=90)
        far = [plot(i, 90 + i, lat=8.12 + i / 1000) for i in range(1, 8)]
        sea = plot(9, 100, lat=10.0, lon=98.0)
        rank.rank_listings([r] + far + [sea])
        # Seven land asks are below the district minimum of eight. Far below
        # the regional cohort, the verified view still waits for verification.
        self.assertNotIn("bench", r)
        self.assertEqual(r["rank_tier"], "standard")
        self.assertEqual(r["rank_reasons"][0], "⚠ verify price: far below regional asks")
        rank.rank_listings([r] + far + [plot(8, 100, lat=8.13)])
        self.assertEqual(r["bench"]["flag"], "verify price")
        # A sea pin is itself still benchmarked against eight land asks.
        cheap = plot(9, 5, lat=10.0, lon=98.0)
        rank.rank_listings([cheap] + far + [plot(8, 100, lat=8.13)])
        self.assertEqual((cheap["bench"]["n"], cheap["bench"]["flag"]), (8, "verify price"))

    def test_reclassification_clears_stale_annotations(self):
        for fields in (dict(tp="apartment"), dict(cf="Canada")):
            r = plot(0, pin_flag="off island", comp_thin_n=0, **fields)
            rank.rank_listings([r])
            self.assertNotIn("pin_flag", r)
            self.assertNotIn("comp_thin_n", r)
            self.assertTrue(rank.market_ask(r))

    def test_hard_pin_mismatches_neither_supply_peers_nor_score_views_and_recover(self):
        r = plot(0, view_score=99, view_verified=True, coast_km=.01)
        for fields, flag in [
                (dict(lat=30, lon=98), "outside Thailand"),
                (dict(rg="Surat Thani", a="Ko Samui", lat=9.52683, lon=99.68426), "off island"),
                (dict(lat=8.5), "far from district"),
                (dict(lat=7.85, subdistrict="Here"), "far from subdistrict")]:
            with self.subTest(flag=flag):
                bad = dict(r, **fields)
                neighbors = peers(5, subdistrict="Here")
                rank.rank_listings([bad] + neighbors)
                self.assertEqual(bad["pin_flag"], flag)
                self.assertEqual(bad["rank_tier"], "weak")
                self.assertEqual(rank.setting(bad)[0], 0)
                self.assertFalse(rank.confirmed_open_view(bad))
                self.assertFalse(swipe_deck.special(bad))
                self.assertEqual(swipe_deck.score(bad), 0)
                self.assertTrue(all("comp" not in item for item in [bad] + neighbors))
                bad.update(r)
                rank.rank_listings([bad] + neighbors)
                self.assertNotIn("pin_flag", bad)
                self.assertTrue(rank.acquisition(bad))


class PriceHistory(unittest.TestCase):
    def setUp(self):
        self.r = plot(0, cur="THB", lp="900,000", dom_src=120)
        self.entry = {"date": "2026-04-15", "cur": "THB", "lp": 900000, "usd": 25000}
        self.record = {"first_seen": "2026-03-01", "history": [self.entry]}
        self.hist = {self.r["u"]: self.record}

    def enrich(self, watch=None, day="2026-04-20"):
        snapshot_history.enrich(self.hist, [self.r], day, {self.r["u"]: watch})

    def test_trailing_cut_uses_baseline_not_sum_or_lifetime(self):
        self.record["history"][:0] = [dict(self.entry, date=date, lp=lp) for date, lp in
                                       [("2026-03-01", 1200000), ("2026-03-21", 1000000),
                                        ("2026-04-01", 800000)]]
        self.enrich()
        self.assertEqual(self.r["days_on_market"], 120)
        self.assertEqual(self.r["drop_30d_pct"], 10)
        self.assertEqual(self.r["total_drop_pct"], 25)
        self.enrich(day="2026-06-01")
        self.assertNotIn("drop_30d_pct", self.r)

    def test_fx_currency_switch_and_rebounds_do_not_create_recent_cuts(self):
        for changes in [dict(usd=30000), dict(cur="USD", lp=30000), dict(lp=800000), dict(lp=9000000)]:
            self.record["history"] = [dict(self.entry, date="2026-04-10", **changes), self.entry]
            self.enrich()
            self.assertNotIn("drop_30d_pct", self.r)

    def test_watch_only_with_matching_currency_and_active_price(self):
        watch = dict(cur="THB", history=[dict(date="2026-04-02", price=1000000),
                                        dict(date="2026-04-10", price=900000)])
        self.enrich(watch)
        self.assertEqual(self.r["drop_30d_pct"], 10)
        for change in [dict(cur="USD"), dict(history=watch["history"][:1]),
                       dict(history=watch["history"] + [dict(date="2026-04-18", event="Off market")])]:
            self.enrich(dict(watch, **change))
            self.assertNotIn("drop_30d_pct", self.r)

    def test_watch_without_currency_only_supplies_usd_history(self):
        watch = dict(history=[dict(date="2026-04-02", price=1000000),
                              dict(date="2026-04-10", price=900000)])
        self.enrich(watch)
        self.assertNotIn("drop_30d_pct", self.r)
        self.r.update(cur="USD", usd=900000, lp=None)
        self.enrich(watch)
        self.assertEqual(self.r["drop_30d_pct"], 10)


class SwipePricing(unittest.TestCase):
    def select(self, rows, skip=None, saved=None):
        with patch.object(swipe_deck.shards, "read_json", return_value=rows), \
             patch.object(swipe_deck.shards.STORE, "tiers", return_value=lambda cf: 1), \
             patch.object(swipe_deck, "write_cards") as write, \
             patch.object(swipe_deck.json, "load", side_effect=[saved or [], {}, {"skip": skip}, {}]), \
             patch.dict("os.environ", KEEP_CODES=""):
            swipe_deck.main("unused", len(rows) + len(saved or []))
        return write.call_args.args[1]

    def test_soft_warning_keeps_swipe_and_saved_plots_drop_stale_flags(self):
        offshore = plot(0, lon=98)
        saved = plot(1, pin_flag="off island", comp_thin_n=3, comp={"priority": True}, bench={"disc": 80})
        selected = self.select([offshore], saved=[saved])
        self.assertIn(offshore, selected)
        self.assertEqual(offshore["pin_flag"], "at sea")
        self.assertIn(saved, selected)
        self.assertTrue({"pin_flag", "comp_thin_n", "comp", "bench"}.isdisjoint(saved))

    def test_only_supported_deals_with_photos_open_before_fixed_blocks(self):
        fixed = plot(0, cf="Cyprus")
        deal = plot(1, 70)
        for tp in ("land", "villa"):
            with self.subTest(tp=tp):
                fields = dict(tp=tp, company_owned=tp == "villa", view_verified=True)
                deep = plot(2, 30, distress=100, **fields)
                no_photo = plot(3, 70, imgs=[], distress=100, **fields)
                rows = [fixed, dict(deal, **fields), deep, no_photo] + peers(5, 10, imgs=[], **fields)
                picks = self.select(rows)
                if tp == "villa":
                    # Company villas remain available, without opening as bargains.
                    self.assertEqual(picks[0], fixed)
                    self.assertIn(rows[1], picks)
                    self.assertFalse(rank.acquisition(rows[1]))
                else:
                    self.assertEqual(picks[:2], [rows[1], fixed])
                self.assertIn(deep, picks)
                self.assertIn(no_photo, picks)

    def test_promote_before_fixed_blocks_and_preserve_manual_priority(self):
        manual = plot(0, user_added=True, rg="Other")
        deal = plot(1, 70, view_verified=True, distress=60)
        fixed = plot(2, cf="Cyprus", view_score=100)
        skipped = plot(3, 60, view_verified=True)
        rows = [fixed, skipped, deal, manual] + peers(8, 10)
        picks = self.select(rows, {skipped["u"]: {}})
        self.assertEqual(picks[:2], [manual, deal])
        self.assertIn(fixed, picks)
        self.assertNotIn(skipped, picks)
        self.assertEqual(len(picks), len({x["code"] for x in picks}))

    def test_deck_exports_only_derived_pricing_data(self):
        r = plot(0, 80, days_on_market=100, drop_30d_pct=5, private_note="private")
        rank.rank_listings([r] + peers())
        with tempfile.TemporaryDirectory() as tmp, patch.object(swipe_deck, "fetch", return_value=b"jpg"):
            swipe_deck.write_cards(tmp, [r])
            card, = json.loads((Path(tmp) / "deck.json").read_text())["cards"]
        self.assertEqual(card["comp"], r["comp"])
        self.assertEqual((card["days_on_market"], card["drop_30d_pct"]), (100, 5))
        self.assertFalse(card["pick"])
        self.assertNotIn("private", json.dumps(card))
