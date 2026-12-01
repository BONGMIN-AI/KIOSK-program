"""QR 주문의 서버 흐름: 기존 메뉴 규칙, 시연 결제, 재고·주문 기록, 중복 탭 방지."""
import http.cookiejar
import json
import re
import urllib.error
import urllib.parse
import urllib.request

import pytest

from core.storage import MemoryVault
from domain.seed import run
from gui.member_site import MemberSite


@pytest.fixture
def site():
    vault = MemoryVault()
    run(vault)
    server = MemberSite(lambda: vault, port=0)
    server.start()
    yield server, vault, f"http://127.0.0.1:{server.port}"
    server.stop()


def browser():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def get(opener, url):
    with opener.open(url) as response:
        return response.read().decode("utf-8")


def post_json(opener, url, data):
    request = urllib.request.Request(url, json.dumps(data).encode("utf-8"),
                                     {"Content-Type": "application/json"})
    try:
        with opener.open(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def token_from(page):
    return re.search(r'const TOKEN="([^"]+)"', page).group(1)


def test_guest_card_button_creates_one_real_order_record(site):
    server, vault, base = site
    phone = browser()
    assert "주문하기" in get(phone, base + "/")
    page = get(phone, base + "/order")
    assert 'name="viewport"' in page and "실제 카드 청구는 없습니다" in page
    token = token_from(page)
    catalog = json.loads(get(phone, base + "/api/menu"))["menu"]
    coffee = next(item for item in catalog if item["id"] == "M001")
    assert coffee["options"]["temperatures"] == ["HOT", "ICE"]
    payload = {"token": token, "takeout": True,
               "items": [{"menu_id": "M001", "options": {"temperature": "ICE", "size": "L", "extras": ["shot"]}, "quantity": 2}]}
    status, result = post_json(phone, base + "/api/mobile-order", payload)
    assert status == 200 and result["total"] == 9000
    order = vault.read("orders")[result["order_id"]]
    assert order["payment_method"] == "demo_card" and order["cash"] == 0
    assert order["takeout"] is True and order["status"] == "waiting"
    assert vault.read("menu")["M001"]["stock"] == 18
    assert post_json(phone, base + "/api/mobile-order", payload) == (200, result)
    assert len(vault.read("orders")) == 1


def test_bad_option_does_not_create_order_and_member_order_links_account(site):
    server, vault, base = site
    phone = browser()
    token = token_from(get(phone, base + "/order"))
    bad = {"token": token, "takeout": False,
           "items": [{"menu_id": "M001", "options": {"temperature": "ICE", "size": "XL"}, "quantity": 1}]}
    status, _ = post_json(phone, base + "/api/mobile-order", bad)
    assert status == 400 and vault.read("orders") == {}

    login = urllib.parse.urlencode({"login_id": "bomin", "password": "1234"}).encode()
    with phone.open(base + "/login", login) as response:
        assert "모바일 주문하기" in response.read().decode("utf-8")
    token = token_from(get(phone, base + "/order"))
    good = {"token": token, "takeout": False,
            "items": [{"menu_id": "M001", "options": {"temperature": "HOT", "size": "M", "extras": []}, "quantity": 1}]}
    status, result = post_json(phone, base + "/api/mobile-order", good)
    assert status == 200
    order = vault.read("orders")[result["order_id"]]
    assert order["customer"]["id"] == "C0001" and order["takeout"] is False
