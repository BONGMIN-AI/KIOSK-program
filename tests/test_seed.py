"""seed(시연용 샘플 데이터)가 올바르게 만들어지는지 점검한다."""
import unittest

from domain.allergens import ALLERGENS
from domain.options import available_options, normalize_options
from core.storage import MemoryVault
from domain.policy import load_policy
from domain.seed import add_demo_events, enrich_existing_events, make_demo_customers, make_menu

CATEGORIES = {"커피", "디카페인", "논커피", "차", "에이드", "디저트"}


class SeedMenuTest(unittest.TestCase):
    def setUp(self):
        self.menu = make_menu()
        self.by_name = {item["name"]: item for item in self.menu.values()}

    def test_sixty_items_with_unique_ids_and_names(self):
        self.assertEqual(len(self.menu), 60)
        self.assertEqual(len(self.by_name), 60)
        self.assertEqual(sorted(self.menu)[0], "M001")
        self.assertEqual(sorted(self.menu)[-1], "M060")
        self.assertEqual(self.menu["M001"]["name"], "아메리카노")   # 예전 ID 유지

    def test_every_category_has_ten_items(self):
        for category in CATEGORIES:
            items = [i for i in self.menu.values() if i["category"] == category]
            self.assertEqual(len(items), 10, category)

    def test_prices_and_stock(self):
        for item in self.menu.values():
            self.assertGreater(item["price"], 0)
            self.assertEqual(item["price"] % 100, 0, item["name"])
            self.assertEqual(item["stock"], 20)
            self.assertFalse(item["sold_out"])

    def test_allergen_names_are_standard(self):
        for item in self.menu.values():
            for name in item["allergens"]:
                self.assertIn(name, ALLERGENS, item["name"])
        self.assertIn("복숭아", self.by_name["복숭아 아이스티"]["allergens"])

    def test_decaf_has_no_caffeine(self):
        for item in self.menu.values():
            if item["category"] == "디카페인":
                self.assertTrue(item["decaf"])
                self.assertEqual(item["caffeine_mg"], 0)
        self.assertEqual(self.by_name["아메리카노"]["caffeine_mg"], 150)

    def test_drinks_have_options_and_desserts_do_not(self):
        for item in self.menu.values():
            options = available_options(item)
            if item["category"] == "디저트":
                self.assertEqual(options["temperatures"], [])
            else:
                self.assertTrue(options["temperatures"], item["name"])
                normalize_options(item, None)   # 기본값으로 고를 수 있어야 한다

    def test_special_temperatures_and_sizes(self):
        for name in ("콜드브루", "디카페인 콜드브루", "복숭아 아이스티"):
            self.assertEqual(available_options(self.by_name[name])["temperatures"], ["ICE"])
        espresso = self.by_name["에스프레소"]
        self.assertEqual(available_options(espresso)["temperatures"], ["HOT"])
        self.assertEqual(normalize_options(espresso, None)["size"], "M")
        with self.assertRaises(ValueError):
            normalize_options(espresso, {"size": "L"})


class SeedCustomerTest(unittest.TestCase):
    def test_demo_customers(self):
        customers = make_demo_customers()
        self.assertEqual([c["extra"]["login_id"] for c in customers.values()],
                         ["bomin", "member1", "member2", "member3"])
        for customer in customers.values():
            for name in customer["extra"]["allergies"]:
                self.assertIn(name, ALLERGENS)


class DemoEventTest(unittest.TestCase):
    def test_saved_demo_event_period_is_extended_without_overwriting_custom_event(self):
        vault = MemoryVault()
        vault.write("settings", {})
        add_demo_events(vault)
        settings = vault.read("settings")
        events = settings["point_policy"]["events"]
        events[0].update(name="가을 더블 포인트", end="2026-11-11", hours=[10, 22],
                         theme="season", message="커피 3% 적립 · 1만원 이상 구매 시 200P 추가 · 11/11까지")
        events[2]["end"] = "2027-02-28"
        events[3].update(name="가을 티타임", end="2026-11-30", theme="season")
        events[4]["end"] = "2026-12-27"
        events[5]["message"] = "운영자가 정한 크리스마스 문구"
        settings["demo_events_2026_enriched"] = True
        vault.write("settings", settings)

        enrich_existing_events(vault)
        saved = load_policy(vault.read("settings"))["events"]
        self.assertEqual(saved[0]["name"], "커피 적립 행사")
        self.assertEqual(saved[0]["end"], "2028-12-31")
        self.assertIsNone(saved[0]["hours"])
        self.assertEqual([saved[i]["end"] for i in (2, 3, 4)], ["2028-12-31"] * 3)
        self.assertEqual(saved[5]["message"], "운영자가 정한 크리스마스 문구")

    def test_existing_event_details_are_filled_once(self):
        vault = MemoryVault()
        vault.write("settings", {})
        add_demo_events(vault)
        settings = vault.read("settings")
        events = settings["point_policy"]["events"]
        events[0]["message"] = "운영자가 적은 문구"
        events[1]["message"] = ""
        events[1]["hours"] = None
        settings["point_policy"]["events"] = events[:3]
        vault.write("settings", settings)
        enrich_existing_events(vault)
        enriched = load_policy(vault.read("settings"))["events"]
        self.assertEqual(len(enriched), 6)
        self.assertEqual(enriched[0]["message"], "운영자가 적은 문구")
        self.assertTrue(enriched[1]["message"])
        self.assertEqual(enriched[1]["hours"], [16, 22])
        enrich_existing_events(vault)
        self.assertEqual(len(load_policy(vault.read("settings"))["events"]), 6)


if __name__ == "__main__":
    unittest.main()
