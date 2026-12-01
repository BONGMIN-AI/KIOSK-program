"""공개 웹 주문이 기존 주문 목록·재고에 들어오고 재시도에 중복되지 않는지 검사."""
from core.storage import MemoryVault
from domain.public_orders import import_public_orders
from domain.seed import run


def test_import_public_order_once():
    vault = MemoryVault()
    run(vault)
    incoming = [{"id": "WEB-1234ABCD", "total": 4500, "takeout": True,
                 "status": "waiting", "created_at": "2026-11-19T15:00:00Z",
                 "items": [{"menu_id": "M001", "name": "아메리카노",
                            "options": {"temperature": "ICE", "size": "L", "extras": ["shot"]},
                            "quantity": 1, "unit_price": 4500, "subtotal": 4500}]}]
    assert import_public_orders(vault, incoming) == ["WEB-1234ABCD"]
    order = vault.read("orders")["WEB-1234ABCD"]
    assert order["created_at"] == "2026-11-20T00:00:00"
    assert order["lines"][0]["option_label"] == "ICE / L / 샷 1회 추가"
    assert order["payment_method"] == "demo_card" and order["cash"] == 0
    assert vault.read("menu")["M001"]["stock"] == 19
    assert import_public_orders(vault, incoming) == ["WEB-1234ABCD"]
    assert len(vault.read("orders")) == 1 and vault.read("menu")["M001"]["stock"] == 19
