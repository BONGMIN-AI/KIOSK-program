"""웹 가입 회원이 키오스크 계정·주문·포인트로 이어지는지 확인."""
from core.storage import MemoryVault
from domain.customers import hash_member_password, login_with_password
from domain.public_members import import_public_favorites, import_public_members, member_snapshot
from domain.public_orders import import_public_orders
from domain.seed import run


def test_web_member_import_and_member_order():
    vault = MemoryVault()
    run(vault)
    member_id = "W-ABCDEF123456"
    member = {"id": member_id, "login_id": "web_joiner", "name": "웹 가입자",
              "nickname": "웹 손님", "phone": "010-9999-1234", "birthday": "",
              "allergies": [], "privacy_agreed": True, "marketing_agreed": False,
              "points": 0, "visits": 0, "password_hash": hash_member_password("1234")}
    assert import_public_members(vault, [member]) == [member_id]
    assert login_with_password(vault, "web_joiner", "1234")["id"] == member_id
    assert import_public_members(vault, [member]) == [member_id]
    remote_order = {"id": "WEB-1234ABCD", "member_id": member_id, "total": 3000,
                    "takeout": True, "status": "waiting", "created_at": "2026-11-20T00:00:00Z",
                    "items": [{"menu_id": "M001", "name": "아메리카노",
                               "options": {"temperature": "ICE", "size": "M", "extras": []},
                               "quantity": 1, "unit_price": 3000, "subtotal": 3000}]}
    assert import_public_orders(vault, [remote_order]) == ["WEB-1234ABCD"]
    stored = vault.read("customers")[member_id]
    order = vault.read("orders")["WEB-1234ABCD"]
    assert order["customer"]["id"] == member_id
    assert order["earned_points"] > 0
    assert stored["extra"]["points"] == order["earned_points"]
    assert stored["extra"]["visits"] == 1
    assert import_public_orders(vault, [remote_order]) == ["WEB-1234ABCD"]
    assert vault.read("customers")[member_id]["extra"]["points"] == order["earned_points"]
    snapshot = member_snapshot(vault)[-1]
    assert snapshot["id"] == member_id
    assert snapshot["profile"]["orders"][0]["id"] == "WEB-1234ABCD"
    assert "card_uid" not in snapshot["profile"]
    assert member_snapshot(vault)[0]["phone"] == "demo-C0001"
    assert snapshot["phone"] == "010-9999-1234"


def test_favorites_from_d1_update_existing_member_without_erasing_other_fields():
    vault = MemoryVault()
    run(vault)
    member_id = "C0001"
    before = vault.read("customers")[member_id]
    original_points = before["extra"].get("points")
    remote = [{"id": member_id,
               "likes": [{"id": "M001", "name": "아메리카노"}, {"id": "M002", "name": "카페라떼"}],
               "saved_routes": [{"origin": "서울경부", "destination": "대전복합",
                                 "times": 2, "last": "2026-12-01"}]}]
    assert import_public_favorites(vault, remote) == [member_id]
    saved = vault.read("customers")[member_id]["extra"]
    assert saved["likes"] == ["M001", "M002"]
    assert saved["saved_routes"][0]["times"] == 2
    assert saved["points"] == original_points
    assert import_public_favorites(vault, remote) == []
    assert import_public_favorites(vault, [{"id": member_id, "likes": [], "saved_routes": []}],
                                   skip_ids={member_id}) == []
    assert vault.read("customers")[member_id]["extra"]["likes"] == ["M001", "M002"]
