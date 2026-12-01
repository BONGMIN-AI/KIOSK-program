"""공개 주문 웹에서 온 주문을 기존 키오스크 금고와 주문 목록에 반영한다."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from core.storage import write_together
from .customers import add_point_history
from .options import line_key, option_label
from .policy import calculate_points, load_policy

KST = timezone(timedelta(hours=9))


def import_public_orders(vault, remote_orders: list[dict], *, decrement_stock: bool = True) -> list[str]:
    """동일한 WEB 주문번호는 다시 반영하지 않는다. 반환값은 확인 응답할 주문번호다."""
    orders = vault.read("orders", default={})
    menu = vault.read("menu", default={})
    customers = vault.read("customers", default={})
    policy = load_policy(vault.read("settings", default={}))
    acknowledged = []
    changed = False
    members_changed = False
    for remote in remote_orders:
        order_id = remote.get("id", "")
        if not isinstance(order_id, str) or not order_id.startswith("WEB-"):
            continue
        if order_id in orders:
            acknowledged.append(order_id)
            continue
        member_id = remote.get("member_id")
        if member_id and member_id not in customers:
            continue  # 회원이 먼저 동기화되어야 주문을 연결할 수 있다.
        items = remote.get("items")
        tickets = remote.get("tickets") or []
        if not isinstance(items, list) or not isinstance(tickets, list) or not (items or tickets):
            continue
        try:
            when = datetime.fromisoformat(remote["created_at"].replace("Z", "+00:00"))
            when = when.astimezone(KST).replace(tzinfo=None).isoformat(timespec="seconds")
            lines = []
            for item in items:
                menu_id, quantity = item["menu_id"], item["quantity"]
                if not isinstance(menu_id, str) or type(quantity) is not int or quantity < 1:
                    raise ValueError("잘못된 주문 품목")
                options = item.get("options") or {}
                if not isinstance(options, dict):
                    raise ValueError("잘못된 옵션")
                lines.append({
                    "key": line_key(menu_id, options), "menu_id": menu_id,
                    "name": item["name"], "options": options,
                    "option_label": option_label(options), "quantity": quantity,
                    "unit_price": int(item["unit_price"]), "subtotal": int(item["subtotal"]),
                })
            total = int(remote["total"])
            ticket_lines = []
            for ticket in tickets:
                passengers = ticket["passengers"]
                if not isinstance(passengers, list) or not passengers:
                    raise ValueError("잘못된 승차권")
                ticket_lines.append({
                    "reservation_number": ticket["number"],
                    "origin": ticket["origin"], "destination": ticket["destination"],
                    "depart": ticket["depart"], "grade": ticket["grade"],
                    "company": ticket["company"], "platform": ticket["platform"],
                    "passengers": passengers, "count": len(passengers),
                    "total": int(ticket["total"]),
                })
            ticket_total = sum(ticket["total"] for ticket in ticket_lines)
            drink_total = sum(line["subtotal"] for line in lines)
            if total != drink_total + ticket_total:
                raise ValueError("주문 합계가 맞지 않음")
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        customer_snapshot = None
        earned_points = 0
        if member_id:
            customer = customers[member_id]
            extra = customer["extra"]
            points = calculate_points(policy, lines, menu, drink_total, datetime.fromisoformat(when))
            earned_points = points["earned"]
            extra["points"] = int(extra.get("points", 0)) + earned_points
            extra["visits"] = int(extra.get("visits", 0)) + 1
            if earned_points:
                add_point_history(customer, earned_points, f"웹 주문 {order_id} 적립", "system")
            customer_snapshot = {
                "id": member_id, "name": customer["name"], "nickname": extra.get("nickname", ""),
                "points": extra["points"], "visits": extra["visits"],
            }
            members_changed = True
        orders[order_id] = {
            "id": order_id, "lines": lines, "total": total, "final_total": total,
            "cash": 0, "payment_method": "demo_card", "change": 0,
            "change_breakdown": {}, "customer": customer_snapshot, "takeout": bool(remote.get("takeout")),
            "status": remote.get("status", "waiting"), "created_at": when,
            "tickets": ticket_lines, "ticket_total": ticket_total, "card_kind": None, "card_total": 0,
            "card_discount": 0, "smile_discount": 0, "coupon_name": None,
            "coupon_discount": 0, "points_used": 0, "earned_points": earned_points,
            "point_events": [], "issued_coupon": None, "new_titles": [],
        }
        for line in lines:
            local = menu.get(line["menu_id"])
            if local is None:
                continue
            local["sold_count"] = int(local.get("sold_count", 0)) + line["quantity"]
            if decrement_stock:
                local["stock"] = max(0, int(local.get("stock", 0)) - line["quantity"])
                local["sold_out"] = local["stock"] == 0
        acknowledged.append(order_id)
        changed = True
    if changed:
        datasets = {"orders": orders, "menu": menu}
        if members_changed:
            datasets["customers"] = customers
        write_together(vault, datasets)
    return acknowledged
