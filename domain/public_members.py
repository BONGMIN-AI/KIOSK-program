"""공개 웹 회원과 키오스크 암호화 금고의 회원을 같은 ID로 연결한다."""
from __future__ import annotations

import re

from core import schema
from core.storage import write_together
from domain.customers import normalize_login_id
from core.validators import normalize_phone


EXCLUDED_PUBLIC_MEMBER_IDS = frozenset({"C0203"})


def without_team_demo_members(members: list[dict]) -> list[dict]:
    """공개 D1에서 제거할 김지성 시연 계정은 다시 업로드하지 않는다."""
    return [member for member in members if member.get("id") not in EXCLUDED_PUBLIC_MEMBER_IDS]


def member_snapshot(vault, include_web=True, include_profile=True) -> list[dict]:
    """웹에 회원 계정과 주문·혜택을 공유한다. 키오스크 회원 전화번호는 제외한다."""
    menu = vault.read("menu", default={}) if include_profile else {}
    history = {}
    for order in (vault.read("orders", default={}).values() if include_profile else []):
        customer_id = (order.get("customer") or {}).get("id")
        if not customer_id:
            continue
        history.setdefault(customer_id, []).append({
            "id": order.get("id", ""),
            "created_at": order.get("created_at", ""),
            "total": int(order.get("final_total", order.get("total", 0))),
            "status": order.get("status", ""),
            "items": [{"name": line.get("name", ""), "quantity": int(line.get("quantity", 0))}
                      for line in order.get("lines", [])],
        })
    result = []
    for record in vault.read("customers", default={}).values():
        if not include_web and record["id"].startswith("W-"):
            continue
        extra = record.get("extra", {})
        password_hash = extra.get("password_hash")
        if not extra.get("login_id") or not isinstance(password_hash, dict):
            continue
        orders = sorted(history.get(record["id"], []),
                        key=lambda order: order["created_at"], reverse=True)
        profile = {
            "coupons": [{key: coupon.get(key) for key in ("id", "name", "amount", "min_order", "expires")}
                        for coupon in extra.get("coupons", []) if isinstance(coupon, dict)],
            "likes": [{"id": menu_id, "name": menu.get(menu_id, {}).get("name", menu_id)}
                      for menu_id in extra.get("likes", []) if isinstance(menu_id, str)],
            "title": extra.get("title", ""),
            "titles": extra.get("titles", []),
            "orders": orders,
            "saved_routes": [
                {key: route.get(key) for key in ("origin", "destination", "times", "last")}
                for route in extra.get("saved_routes", []) if isinstance(route, dict)
            ],
        }
        if not include_profile:
            profile = {}
        result.append({
            "id": record["id"], "login_id": extra["login_id"],
            "password_hash": password_hash, "name": record["name"],
            "nickname": extra.get("nickname") or record["name"],
            # 키오스크의 C 계정에는 실제 전화번호가 있을 수 있다. 웹 인증은 ID를 쓰므로
            # 전화번호 대신 유일한 비전화 식별자를 보내고, 이후 주기적 동기화에도 유지한다.
            "phone": ("12341234" if record["id"] == "C0201" else f"demo-{record['id']}")
            if record["id"].startswith("C") else record["phone"],
            "birthday": extra.get("birthday", ""),
            "allergies": extra.get("allergies", []),
            "privacy_agreed": bool(extra.get("privacy_agreed", True)),
            "marketing_agreed": bool(extra.get("marketing_agreed", False)),
            "points": int(extra.get("points", 0)), "visits": int(extra.get("visits", 0)),
            "profile": profile,
            "created_at": record.get("created_at", ""),
            "updated_at": record.get("updated_at", ""),
        })
    return result


def import_public_members(vault, remote_members: list[dict]) -> list[str]:
    customers = vault.read("customers", default={})
    acknowledged = []
    changed = False
    for member in remote_members:
        member_id = member.get("id", "")
        if not isinstance(member_id, str) or not member_id.startswith("W-"):
            continue
        if member_id in customers:
            acknowledged.append(member_id)
            continue
        try:
            login_id = normalize_login_id(member["login_id"])
            phone = normalize_phone(member["phone"])
            password_hash = member["password_hash"]
            if not (isinstance(password_hash["salt"], str)
                    and isinstance(password_hash["digest"], str)
                    and type(password_hash["iterations"]) is int
                    and 10000 <= password_hash["iterations"] <= 1000000):
                raise ValueError("비밀번호 형식 오류")
            if any(c["phone"] == phone or c.get("extra", {}).get("login_id") == login_id
                   for c in customers.values()):
                continue
            name = str(member["name"]).strip()
            nickname = str(member.get("nickname") or name).strip()
            if not name:
                continue
            record = schema.new_record(
                member_id, name, phone, nickname=nickname, login_id=login_id,
                password_hash=password_hash, birthday=member.get("birthday", ""),
                allergies=member.get("allergies", []),
                privacy_agreed=bool(member.get("privacy_agreed")),
                marketing_agreed=bool(member.get("marketing_agreed")),
                face_enrolled=False, points=int(member.get("points", 0)), coupons=[],
                visits=int(member.get("visits", 0)),
            )
        except (KeyError, TypeError, ValueError):
            continue
        customers[member_id] = record
        acknowledged.append(member_id)
        changed = True
    if changed:
        write_together(vault, {"customers": customers})
    return acknowledged


def import_public_favorites(vault, remote_members: list[dict], skip_ids=()) -> list[str]:
    """D1의 음료 좋아요·저장 노선을 기존 로컬 회원에 반영한다."""
    customers = vault.read("customers", default={})
    skipped = set(skip_ids)
    changed_ids = []
    for member in remote_members:
        if not isinstance(member, dict):
            continue
        member_id = member.get("id")
        if member_id not in customers or member_id in skipped:
            continue
        raw_likes = member.get("likes", [])
        raw_routes = member.get("saved_routes", [])
        if not isinstance(raw_likes, list) or not isinstance(raw_routes, list):
            continue
        likes = []
        for item in raw_likes:
            menu_id = item.get("id") if isinstance(item, dict) else None
            if isinstance(menu_id, str) and re.fullmatch(r"M\d{3}", menu_id) and menu_id not in likes:
                likes.append(menu_id)
            if len(likes) == 6:
                break
        routes = []
        for route in raw_routes:
            if not isinstance(route, dict):
                continue
            origin, destination = route.get("origin"), route.get("destination")
            if (not isinstance(origin, str) or not isinstance(destination, str)
                    or not origin or not destination or origin == destination):
                continue
            if any(x["origin"] == origin and x["destination"] == destination for x in routes):
                continue
            try:
                times = max(0, int(route.get("times") or 0))
            except (TypeError, ValueError):
                times = 0
            routes.append({"origin": origin, "destination": destination,
                           "times": times,
                           "last": str(route.get("last") or "")})
        extra = customers[member_id].setdefault("extra", {})
        if extra.get("likes", []) == likes and extra.get("saved_routes", []) == routes:
            continue
        extra["likes"] = likes
        extra["saved_routes"] = routes
        changed_ids.append(member_id)
    if changed_ids:
        write_together(vault, {"customers": customers})
    return changed_ids
