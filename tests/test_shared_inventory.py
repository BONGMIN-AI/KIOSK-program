"""D1 재고 스냅샷은 웹 주문 수신 뒤에도 정확한 서버 수량으로 표시한다."""

import threading
from types import SimpleNamespace

from PySide6.QtWidgets import QApplication

from core.storage import MemoryVault
from domain.seed import run
from gui import cloud_sync
from gui.order import OrderSession


def make_vault():
    vault = MemoryVault()
    run(vault)
    menu = vault.read("menu")
    menu["M001"]["stock"] = 1
    vault.write("menu", menu)
    return vault


def test_web_order_uses_d1_stock_snapshot(monkeypatch):
    app = QApplication.instance() or QApplication([])
    vault = make_vault()
    router = SimpleNamespace(session=SimpleNamespace(vault=vault), current_name="idle")
    monkeypatch.setattr(cloud_sync, "sync_config", lambda: None)
    bridge = cloud_sync.CloudSync(router)
    try:
        bridge._import({"members": [], "orders": [{
            "id": "WEB-ABCDEF01", "created_at": "2026-11-20T00:00:00Z",
            "total": 3000, "takeout": False, "status": "waiting",
            "items": [{"menu_id": "M001", "name": "아메리카노", "options": {},
                       "quantity": 1, "unit_price": 3000, "subtotal": 3000}],
        }], "stock": {"M001": 0}})
        assert bridge.stock_supported
        assert "WEB-ABCDEF01" in vault.read("orders")
        assert vault.read("menu")["M001"]["stock"] == 0
        assert vault.read("menu")["M001"]["sold_out"] is True
        bridge._import({"members": [], "orders": [], "stock": {"M001": 2}})
        assert vault.read("menu")["M001"]["stock"] == 2
        assert vault.read("menu")["M001"]["sold_out"] is False
    finally:
        bridge.stop()
        del app


def test_admin_stock_change_is_sent_to_worker(monkeypatch):
    app = QApplication.instance() or QApplication([])
    vault = make_vault()
    router = SimpleNamespace(session=SimpleNamespace(vault=vault), current_name="idle")
    monkeypatch.setattr(cloud_sync, "sync_config", lambda: ("https://example.test", "secret"))
    done = threading.Event()
    calls = []

    def fake_request(url, token, path, data=None):
        calls.append((path, data))
        done.set()
        return {"menu_id": "M001", "stock": 1}

    monkeypatch.setattr(cloud_sync, "cloud_request", fake_request)
    bridge = cloud_sync.CloudSync(router)
    try:
        bridge.stock_supported = True
        bridge.publish_stock("M001", 1)
        assert done.wait(2)
        assert calls == [("/api/kiosk/stock", {"menu_id": "M001", "stock": 1})]
    finally:
        bridge.stop()
        del app


def test_admin_menu_save_publishes_stock(monkeypatch):
    from PySide6.QtCore import Qt

    from face import FakeFace
    from gui.main import KioskWindow, demo_vault

    monkeypatch.setenv("COFFEE_SPOON_PRACTICE", "1")
    app = QApplication.instance() or QApplication([])
    window = KioskWindow(vault=demo_vault(), face_factory=lambda _: FakeFace())
    sent = []
    window.cloud_sync.publish_stock = lambda menu_id, stock: sent.append((menu_id, stock))
    try:
        window.router.admin_id = "admin"
        window.router.show_screen("admin", tab="menu")
        admin = window.router.screens["admin"]
        row = next(row for row in range(admin.menu_table.rowCount())
                   if admin.menu_table.item(row, 0).data(Qt.ItemDataRole.UserRole) == "M001")
        admin.menu_table.selectRow(row)
        admin.menu_stock.setText("1")
        admin.save_menu()
        assert sent == [("M001", 1)]
        assert admin.vault().read("menu")["M001"]["stock"] == 1
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_local_sale_is_queued_once_and_removed_after_upload(monkeypatch):
    app = QApplication.instance() or QApplication([])
    vault = make_vault()
    router = SimpleNamespace(session=SimpleNamespace(vault=vault), current_name="idle")
    monkeypatch.setattr(cloud_sync, "sync_config", lambda: ("https://example.test", "secret"))
    bridge = cloud_sync.CloudSync(router)
    attempts = []
    monkeypatch.setattr(bridge, "_send_pending_sale", lambda: attempts.append(True))
    try:
        bridge.stock_supported = True
        order = {"id": "O0001", "created_at": "2026-11-30T10:00:00", "takeout": False,
                 "lines": [{"menu_id": "M001", "options": {"temperature": "ICE", "size": "M", "extras": []},
                            "quantity": 1}]}
        bridge.publish_local_order(order)
        bridge.publish_local_order(order)
        pending = vault.read("cloud_pending_sales")
        assert list(pending) == ["O0001"]
        assert pending["O0001"]["items"][0]["quantity"] == 1
        assert len(attempts) == 1
        bridge._sale_uploaded("O0001")
        assert vault.read("cloud_pending_sales") == {}
    finally:
        bridge.stop()
        del app


def test_paid_order_notifies_cloud_bridge():
    vault = make_vault()
    session = OrderSession(vault)
    delivered = []
    session.on_local_sale = delivered.append
    session.takeout = False
    session.add("M001", {"temperature": "ICE", "size": "M", "extras": []})
    session.inserted = session.final_total()
    paid = session.pay()
    assert len(delivered) == 1
    assert delivered[0]["id"] == paid["id"]
