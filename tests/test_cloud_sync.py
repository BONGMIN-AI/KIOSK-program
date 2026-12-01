"""공개 주문 조회 스레드에서 GUI 스레드로 전달되어 기존 금고에 저장되는지 확인."""
from types import SimpleNamespace

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from core.storage import MemoryVault
from domain.seed import run
from gui import cloud_sync


def test_cloud_poll_imports_order_without_duplicate(monkeypatch):
    app = QApplication.instance() or QApplication([])
    vault = MemoryVault()
    run(vault)
    router = SimpleNamespace(session=SimpleNamespace(vault=vault), current_name="idle")
    incoming = {"members": [], "orders": [{
        "id": "WEB-ABCDEF01", "created_at": "2026-11-20T00:00:00Z",
        "total": 3000, "takeout": False, "status": "waiting",
        "items": [{"menu_id": "M001", "name": "아메리카노", "options": {},
                   "quantity": 1, "unit_price": 3000, "subtotal": 3000}],
    }]}
    paths = []
    monkeypatch.setattr(cloud_sync, "sync_config", lambda: ("https://example.test", "secret"))

    def fake_request(url, token, path, data=None):
        paths.append(path)
        return incoming if path.endswith("/orders?all=1") else {"members": []}

    monkeypatch.setattr(cloud_sync, "cloud_request", fake_request)
    bridge = cloud_sync.CloudSync(router)
    loop = QEventLoop()
    bridge.received.connect(loop.quit)
    bridge.poll()
    QTimer.singleShot(2000, loop.quit)
    loop.exec()
    assert paths[:3] == ["/api/kiosk/members?all=1", "/api/kiosk/favorites",
                         "/api/kiosk/orders?all=1"]
    assert "WEB-ABCDEF01" in vault.read("orders")
    assert vault.read("menu")["M001"]["stock"] == 19
    bridge._import(incoming)
    assert vault.read("menu")["M001"]["stock"] == 19
    bridge.stop()
