"""공개 주문 웹의 새 주문을 백그라운드에서 가져와 키오스크 금고에 저장한다."""
from __future__ import annotations

import json
import hashlib
import os
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, QTimer, Signal

import config
from core.storage import MemoryVault
from domain.public_orders import import_public_orders
from domain.public_inventory import apply_public_stock
from domain.public_members import (import_public_favorites, import_public_members,
                                   member_snapshot, without_team_demo_members)


def sync_config(root: Path = config.ROOT):
    if os.environ.get("COFFEE_SPOON_PRACTICE") == "1":
        return None
    url_file = root / "public_site_url.txt"
    token_file = root / "data" / "cloud_sync_token.txt"
    if not url_file.exists() or not token_file.exists():
        return None
    url = url_file.read_text(encoding="utf-8").strip().rstrip("/")
    token = token_file.read_text(encoding="utf-8").strip()
    if not url.startswith("https://") or not token:
        return None
    return url, token


def cloud_request(url, token, path, data=None):
    body = None if data is None else json.dumps(data).encode("utf-8")
    request = Request(url + path, data=body, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0",
    }, method="POST" if body is not None else "GET")
    with urlopen(request, timeout=8) as response:
        return json.load(response)


class CloudSync(QObject):
    received = Signal(object)
    failed = Signal(str)
    member_uploaded = Signal(str)
    sale_uploaded = Signal(str)
    sale_failed = Signal(str)
    favorite_uploaded = Signal(object)
    favorite_failed = Signal(str)

    def __init__(self, router, parent=None):
        super().__init__(parent)
        self.router = router
        self.connection = sync_config()
        self.busy = False
        self.closed = False
        self.last_member_hash = None
        self.stock_supported = False
        self.sale_busy = False
        self.favorite_busy = False
        self.timer = QTimer(self)
        self.timer.setInterval(10_000)
        self.timer.timeout.connect(self.poll)
        self.received.connect(self._import)
        self.failed.connect(self._failure)
        self.member_uploaded.connect(self._uploaded)
        self.sale_uploaded.connect(self._sale_uploaded)
        self.sale_failed.connect(self._sale_failed)
        self.favorite_uploaded.connect(self._favorite_uploaded)
        self.favorite_failed.connect(self._favorite_failed)
        if self.connection:
            self.timer.start()
            QTimer.singleShot(1000, self.poll)

    def poll(self):
        vault = self.router.session.vault
        if self.closed or self.busy or vault is None or not self.connection:
            return
        self.busy = True
        url, token = self.connection
        demo = isinstance(vault, MemoryVault)
        order_path = "/api/kiosk/orders?all=1" if demo else "/api/kiosk/orders"
        member_path = "/api/kiosk/members?all=1" if demo else "/api/kiosk/members"

        def fetch():
            try:
                members = cloud_request(url, token, member_path).get("members", [])
                try:
                    favorites = cloud_request(url, token, "/api/kiosk/favorites").get("members", [])
                except HTTPError as error:
                    if error.code != 404:
                        raise
                    favorites = None
                orders = cloud_request(url, token, order_path).get("orders", [])
                stock = None
                try:
                    stock = cloud_request(url, token, "/api/kiosk/stock").get("stock")
                except HTTPError as error:
                    if error.code != 404:
                        raise
                self.received.emit({"members": members, "favorites": favorites,
                                    "orders": orders, "stock": stock})
            except Exception as error:
                self.failed.emit(str(error))

        threading.Thread(target=fetch, daemon=True, name="cloud-order-fetch").start()

    def _import(self, payload):
        self.busy = False
        if self.closed or not isinstance(payload, dict):
            return
        vault = self.router.session.vault
        if vault is None:
            return
        try:
            demo = isinstance(vault, MemoryVault)
            member_ids = import_public_members(vault, payload.get("members", []))
            pending_favorites = vault.read("cloud_pending_favorites", default={}) or {}
            skip_ids = {item.get("id") for item in pending_favorites.values() if isinstance(item, dict)}
            favorites = payload.get("favorites")
            changed_favorites = import_public_favorites(vault, favorites, skip_ids) if isinstance(favorites, list) else []
            if changed_favorites and self.router.session.customer:
                if self.router.session.customer["id"] in changed_favorites:
                    self.router.session.reload_customer()
                    if self.router.current_name == "menu":
                        screen = self.router.screens["menu"]
                        if getattr(screen, "category", None) == "My Menu":
                            screen.show_category("My Menu")
            stock = payload.get("stock")
            has_stock = isinstance(stock, dict)
            ids = import_public_orders(vault, payload.get("orders", []), decrement_stock=not has_stock)
            changed_stock = apply_public_stock(vault, stock) if has_stock else []
            self.stock_supported = has_stock
            if has_stock:
                self._send_pending_sale()
            self._send_pending_favorite()
            if ids and self.router.current_name == "admin":
                self.router.screens["admin"].load_orders()
            if changed_stock and self.router.current_name == "admin":
                self.router.screens["admin"].load_menu()
            if demo and os.environ.get("COFFEE_SPOON_DEMO_MEMBER_UPLOAD") != "1":
                return
            snapshot = without_team_demo_members(member_snapshot(vault, include_profile=demo))
            snapshot_hash = hashlib.sha256(json.dumps(snapshot, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            if snapshot_hash != self.last_member_hash or (not demo and (ids or member_ids)):
                threading.Thread(target=self._send_updates,
                                 args=(snapshot, snapshot_hash, [] if demo else ids,
                                       [] if demo else member_ids),
                                 daemon=True, name="cloud-member-update").start()
        except Exception as error:
            self._failure(str(error))

    def _send_updates(self, snapshot, snapshot_hash, order_ids, member_ids):
        url, token = self.connection
        try:
            for start in range(0, len(snapshot), 5):
                cloud_request(url, token, "/api/kiosk/members",
                              {"members": snapshot[start:start + 5]})
            self.member_uploaded.emit(snapshot_hash)
            if member_ids:
                cloud_request(url, token, "/api/kiosk/members/ack", {"ids": member_ids})
            if order_ids:
                cloud_request(url, token, "/api/kiosk/ack", {"ids": order_ids})
        except Exception as error:
            self.failed.emit(str(error))

    def _uploaded(self, snapshot_hash):
        self.last_member_hash = snapshot_hash

    def publish_stock(self, menu_id: str, stock: int):
        """관리자가 바꾼 재고를 D1에 전송한다. 구버전 Worker는 기존 로컬 흐름을 유지한다."""
        if not self.connection or not self.stock_supported:
            return
        url, token = self.connection
        def send():
            try:
                cloud_request(url, token, "/api/kiosk/stock", {"menu_id": menu_id, "stock": stock})
            except Exception as error:
                self.failed.emit(str(error))
        threading.Thread(target=send, daemon=True, name="cloud-stock-update").start()

    def publish_local_order(self, order):
        """완료된 현장 음료 주문을 재시도 가능한 로컬 큐에 넣는다."""
        vault = self.router.session.vault
        if not self.connection or not self.stock_supported or vault is None or not order.get("lines"):
            return
        try:
            pending = vault.read("cloud_pending_sales", default={}) or {}
            order_id = order["id"]
            if order_id in pending:
                return
            pending[order_id] = {
                "token": f"KIOSK-{order_id}-{order.get('created_at', '')}".replace(":", "").replace(".", "").replace("+", "").replace("-", ""),
                "takeout": bool(order.get("takeout")),
                "guest": True,
                "items": [{"menu_id": line["menu_id"], "options": line.get("options") or {},
                           "quantity": line["quantity"]} for line in order["lines"]],
            }
            vault.write("cloud_pending_sales", pending)
            self._send_pending_sale()
        except Exception as error:
            print(f"현장 주문 D1 전송 대기 실패: {error}", flush=True)

    def _send_pending_sale(self):
        vault = self.router.session.vault
        if self.closed or self.sale_busy or not self.connection or not self.stock_supported or vault is None:
            return
        pending = vault.read("cloud_pending_sales", default={}) or {}
        if not pending:
            return
        order_id, payload = next(iter(pending.items()))
        self.sale_busy = True
        url, token = self.connection
        def send():
            try:
                cloud_request(url, token, "/api/kiosk/sales", payload)
                self.sale_uploaded.emit(order_id)
            except Exception as error:
                self.sale_failed.emit(f"{order_id}: {error}")
        threading.Thread(target=send, daemon=True, name="cloud-sale-update").start()

    def _sale_uploaded(self, order_id):
        self.sale_busy = False
        vault = self.router.session.vault
        if vault is not None:
            pending = vault.read("cloud_pending_sales", default={}) or {}
            if pending.pop(order_id, None) is not None:
                vault.write("cloud_pending_sales", pending)
        self._send_pending_sale()

    def _sale_failed(self, error):
        self.sale_busy = False
        print(f"현장 주문 D1 전송 재시도 예정: {error}", flush=True)

    def publish_favorite(self, change):
        """키오스크에서 바뀐 좋아요·노선을 D1에 재시도 가능하게 예약한다."""
        vault = self.router.session.vault
        if not self.connection or vault is None or change.get("id") == "C0203":
            return
        key = json.dumps([change.get("id"), change.get("kind"), change.get("menu_id"),
                          change.get("origin"), change.get("destination")], ensure_ascii=False)
        pending = vault.read("cloud_pending_favorites", default={}) or {}
        pending[key] = change
        vault.write("cloud_pending_favorites", pending)
        self._send_pending_favorite()

    def _send_pending_favorite(self):
        vault = self.router.session.vault
        if self.closed or self.favorite_busy or not self.connection or vault is None:
            return
        pending = vault.read("cloud_pending_favorites", default={}) or {}
        if not pending:
            return
        key, change = next(iter(pending.items()))
        self.favorite_busy = True
        url, token = self.connection
        def send():
            try:
                cloud_request(url, token, "/api/kiosk/favorites", change)
                self.favorite_uploaded.emit({"key": key, "change": change})
            except Exception as error:
                self.favorite_failed.emit(f"{key}: {error}")
        threading.Thread(target=send, daemon=True, name="cloud-favorite-update").start()

    def _favorite_uploaded(self, result):
        self.favorite_busy = False
        vault = self.router.session.vault
        if vault is not None:
            pending = vault.read("cloud_pending_favorites", default={}) or {}
            if pending.get(result["key"]) == result["change"]:
                pending.pop(result["key"])
                vault.write("cloud_pending_favorites", pending)
        self._send_pending_favorite()

    def _favorite_failed(self, error):
        self.favorite_busy = False
        print(f"좋아요·즐겨찾기 D1 전송 재시도 예정: {error}", flush=True)

    def _failure(self, error):
        self.busy = False
        print(f"공개 주문 동기화 재시도 예정: {error}", flush=True)

    def stop(self):
        self.closed = True
        self.timer.stop()
