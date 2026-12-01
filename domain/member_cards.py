"""회원카드 구매·발급·분실 처리.

사전 등록한 실물 카드가 있으면 결제와 함께 첫 미배정 카드를 회원에게 연결한다.
사전 등록 재고가 없는 기존 데이터에서는 첫 태그 등록 흐름을 유지한다.

키오스크와 운영자 PC가 서버로 이어져 있지 않아 '운영자 승인'은 시연이 어렵다. 그래서 승인 없이 결제로 받는다.
  ① 가입 · 비밀번호 로그인 때 '회원카드 신청' 체크 → 장바구니에 '회원카드' 한 줄 (음료와 함께 결제)
  ② 사전 등록 카드가 있으면 결제 즉시 '사용 중'으로 연결하고 카드를 전달한다.
     기존 흐름에서는 '미사용' 기록을 만들고 다음 주문의 첫 태그 때 연결한다.
  ③ 등록된 카드로 로그인하면 카드 회원 혜택을 받는다.
     그 주문 음료 10% 할인(신규 카드만) · 그때부터 카드 회원 적립률(기본 3%) · 첫 결제 스탬프 2개, 이후 1개
     (10개면 음료 1잔 무료 쿠폰) · 신규 카드 즉시 배정 뒤 카드 단독 로그인이 켜지며 My Menu에서 끌 수 있다.
분실 신고(My Menu 또는 운영자 화면)하면 예전 카드를 바로 막는다. 재발급 카드(500원)는 장바구니로 산다.
카드 번호(UID)는 회원 카드에 해시로만 저장하고, 화면·기록에는 끝 4자리만 보인다.
"""
from datetime import datetime

from core import schema
from . import coupons
from .customers import card_hash, link_card

REQUESTS = "card_requests"          # 카드 기록 (저장 이름은 예전 그대로)
INVENTORY = "card_inventory"         # 사전 등록 카드: UID 원문 없이 해시만 저장
KINDS = {"new": "신규", "reissue": "분실 재발급"}
STATUS = {"unused": "미사용", "issued": "사용 중", "revoked": "등록 해제"}
LIVE = ("unused", "issued")


def request_status_text(request: dict) -> str:
    """분실로 막힌 카드와 관리자가 해제한 카드를 목록에서 구분한다."""
    if request["status"] == "revoked" and request.get("by") == "분실 신고":
        return "분실신고"
    return STATUS[request["status"]]

CARD_DEFAULTS = {"card_price": 1000, "card_first_discount": 10, "card_point_rate": 3.0, "card_stamp_goal": 10,
                 "card_reissue_fee": 500}


def has_card(customer: dict | None) -> bool:
    """카드 번호까지 등록된 회원 (카드 적립 · 카드 로그인)."""
    return bool(customer and customer["extra"].get("card_hash"))


def set_card_only_login(vault, customer_id: str, enabled: bool) -> dict:
    """로그인한 회원이 My Menu에서 카드 단독 로그인을 켜거나 끈다."""
    customers = vault.read("customers", default={})
    customer = customers.get(customer_id)
    if customer is None:
        raise ValueError("회원을 찾을 수 없어요")
    customer["extra"]["card_only_login"] = bool(enabled)
    schema.touch(customer)
    vault.write("customers", customers)
    return customer


def requests_of(vault) -> dict:
    return vault.read(REQUESTS, default={})


def preload_card(vault, card_uid: str, now: datetime | None = None) -> dict:
    """실물 카드 한 장을 미리 등록한다. 번호 원문은 저장하지 않는다."""
    uid = card_uid.strip().upper()
    digest = card_hash(uid)
    from core import admin_badge
    if admin_badge.is_admin_card(uid):
        raise ValueError("관리자 카드는 회원카드 재고에 등록할 수 없어요")
    customers = vault.read("customers", default={})
    if any(record.get("extra", {}).get("card_hash") == digest or
           digest in record.get("extra", {}).get("lost_card_hashes", [])
           for record in customers.values()):
        raise ValueError("이미 사용 중이거나 분실 신고된 카드예요")
    inventory = vault.read(INVENTORY, default={})
    if digest in inventory:
        raise ValueError("이미 등록된 카드예요")
    entry = {"hash": digest, "tail": uid[-4:], "status": "available", "sequence": len(inventory) + 1,
             "added_at": (now or datetime.now()).isoformat(timespec="seconds")}
    inventory[digest] = entry
    vault.write(INVENTORY, inventory)
    return entry


def first_available_card(inventory: dict) -> dict | None:
    """표시 순서가 바뀌어도 가장 앞 순번의 미배정 카드를 선택한다."""
    available = [(entry.get("sequence", position), position, entry)
                 for position, entry in enumerate(inventory.values(), 1)
                 if entry["status"] == "available"]
    return min(available, default=None, key=lambda item: (item[0], item[1]))[2] if available else None


def next_preloaded_card(vault) -> dict | None:
    return first_available_card(vault.read(INVENTORY, default={}))


def prepare_immediate_card(vault, customers: dict, customer_id: str, kind: str,
                           order_id: str, price: int, now: datetime):
    """주문 저장 전에 카드·회원·재고 기록을 준비한다. 호출자가 함께 저장한다."""
    inventory = vault.read(INVENTORY, default={})
    entry = first_available_card(inventory)
    if entry is None:
        raise ValueError("등록된 미배정 회원카드가 없어요")
    digest = entry["hash"]
    if any(record.get("extra", {}).get("card_hash") == digest or
           digest in record.get("extra", {}).get("lost_card_hashes", [])
           for record in customers.values()):
        raise ValueError("미배정 카드가 이미 사용 중이거나 분실 신고됐어요")
    stamp = now.isoformat(timespec="seconds")
    extra = customers[customer_id]["extra"]
    extra["card_hash"] = digest
    extra["card_issued_at"] = stamp
    if kind == "new":
        # 신규 발급 직후 첫 태그로 로그인하고, 이후 My Menu에서 끌 수 있다.
        extra["card_only_login"] = True
        extra["card_first_discount"] = True
        extra["card_first_double_stamp"] = True
    schema.touch(customers[customer_id])
    requests = requests_of(vault)
    request = {"id": schema.next_id("R", requests), "customer_id": customer_id,
               "kind": kind, "fee": price, "status": "issued", "order_id": order_id,
               "requested_at": stamp, "decided_at": stamp, "issued_at": stamp,
               "card_tail": entry["tail"], "by": "사전 등록 카드 배정"}
    requests[request["id"]] = request
    entry.update(status="issued", customer_id=customer_id, order_id=order_id, issued_at=stamp)
    return {"customers": customers, REQUESTS: requests, INVENTORY: inventory}


def unused_card(vault, customer_id: str) -> dict | None:
    """결제해서 받았지만 아직 리더기에 대 보지 않은 카드."""
    return next((r for r in requests_of(vault).values()
                 if r["customer_id"] == customer_id and r["status"] == "unused"), None)


def card_price(kind: str, policy: dict | None = None) -> int:
    policy = {**CARD_DEFAULTS, **(policy or {})}
    return policy["card_reissue_fee"] if kind == "reissue" else policy["card_price"]


def card_point_bonus(policy: dict) -> float:
    """카드 회원 적립률(기본 3%)이 되도록 기본 적립률에 더할 %p."""
    policy = {**CARD_DEFAULTS, **policy}
    return max(0.0, float(policy["card_point_rate"]) - float(policy.get("base_rate", 1.0)))


def check_can_buy(vault, customer: dict, kind: str) -> None:
    """장바구니에 카드를 담아도 되는지. 안 되면 ValueError(손님에게 보일 말)."""
    if kind not in KINDS:
        raise ValueError(f"없는 카드 종류입니다: {kind}")
    if unused_card(vault, customer["id"]):
        raise ValueError("키오스크에서 나온 회원카드를 아직 등록하지 않았어요.\n로그인한 뒤 카드를 리더기에 대 주세요")
    if vault.exists(INVENTORY) and next_preloaded_card(vault) is None:
        raise ValueError("현재 발급할 회원카드 재고가 없어요")
    extra = customer["extra"]
    if kind == "new" and has_card(customer):
        raise ValueError("이미 회원카드가 있어요. 잃어버렸으면 My Menu에서 분실 신고해 주세요")
    if kind == "new" and extra.get("card_lost_at"):
        raise ValueError("분실 신고한 카드가 있어요.\nMy Menu에서 재발급 카드를 장바구니에 담아 주세요")
    if kind == "reissue" and not lost(customer):
        raise ValueError("분실 신고한 회원카드가 없어요")


def lost(customer: dict) -> bool:
    """분실 신고(또는 운영자 분실 처리)를 해서 지금 쓸 카드가 없는 회원 → 재발급을 살 수 있다."""
    return bool(customer["extra"].get("card_lost_at")) and not has_card(customer)


def report_lost(vault, customer_id: str, now: datetime | None = None) -> dict:
    """분실 신고: 예전 카드를 지금부터 못 쓰게 막는다 (등록 전 카드면 그 기록을 닫는다)."""
    customers = vault.read("customers", default={})
    record = customers.get(customer_id)
    if record is None:
        raise ValueError("회원을 찾을 수 없어요")
    now = now or datetime.now()
    extra = record["extra"]
    extra.pop("card_only_login", None)
    if has_card(record):
        extra.setdefault("lost_card_hashes", []).append(extra.pop("card_hash"))
    extra.pop("card_first_discount", None)          # 재발급 카드에는 첫 주문 할인이 없다
    extra.pop("card_first_double_stamp", None)
    extra["card_lost_at"] = now.isoformat(timespec="seconds")
    schema.touch(record)
    vault.write("customers", customers)
    requests = requests_of(vault)
    for request in requests.values():
        if request["customer_id"] == customer_id and request["status"] in LIVE:
            request.update(status="revoked", decided_at=now.isoformat(timespec="seconds"), by="분실 신고")
    vault.write(REQUESTS, requests)
    return record


def stamp_coupon(settings: dict | None) -> dict | None:
    """스탬프를 다 모으면 주는 음료 무료 쿠폰 종류 (운영자가 쿠폰 화면에서 지웠으면 None)."""
    return next((t for t in coupons.templates(settings) if t["id"] == coupons.STAMP_TEMPLATE), None)


def add_stamp(vault, customer: dict, policy: dict, today=None) -> dict:
    """신규 카드 등록 뒤 첫 결제는 2개, 이후 결제는 1개. 목표 달성 시 무료 쿠폰을 준다."""
    goal = int({**CARD_DEFAULTS, **policy}["card_stamp_goal"])
    extra = customer["extra"]
    if not goal or not has_card(customer):
        return None                                     # 카드가 없으면 스탬프도 없다 (완료 화면에 안 보임)
    earned = 2 if extra.pop("card_first_double_stamp", False) else 1
    extra["card_stamps"] = extra.get("card_stamps", 0) + earned
    coupon = None
    if extra["card_stamps"] >= goal:
        extra["card_stamps"] -= goal
        coupon = stamp_coupon(vault.read("settings", default={}))
    return {"stamps": extra["card_stamps"], "goal": goal, "coupon": coupon, "earned": earned}


def purchase_card(vault, customer_id: str, kind: str, order_id: str, price: int,
                  now: datetime | None = None) -> dict:
    """결제가 끝난 카드: '미사용' 기록을 만든다 (카드는 음료와 함께 받는다)."""
    now = now or datetime.now()
    request = {
        "id": schema.next_id("R", requests_of(vault)), "customer_id": customer_id, "kind": kind,
        "fee": price, "status": "unused", "order_id": order_id,
        "requested_at": now.isoformat(timespec="seconds"), "decided_at": "", "issued_at": "",
        "card_tail": "", "by": "",
    }
    requests = requests_of(vault)
    requests[request["id"]] = request
    vault.write(REQUESTS, requests)
    return request


def register_first_tap(vault, customer_id: str, card_uid: str, now: datetime | None = None) -> dict:
    """받은 카드를 처음 리더기에 댔다: 번호를 회원에게 등록하고 '사용 중'으로. 분실·남의 카드는 거절.

    신규 카드면 이 주문(바로 지금 담고 있는 주문) 음료 10% 할인이 붙는다. 재발급 카드는 할인 없음.
    """
    request = unused_card(vault, customer_id)
    if request is None:
        raise ValueError("등록할 회원카드가 없어요")
    if is_lost_card(vault, card_uid):
        raise ValueError("분실 신고된 카드예요. 새로 나온 카드를 대 주세요")
    link_card(vault, customer_id, card_uid)              # 다른 회원 카드면 여기서 ValueError
    now = now or datetime.now()
    customers = vault.read("customers", default={})
    record = customers[customer_id]
    record["extra"]["card_issued_at"] = now.isoformat(timespec="seconds")
    if request["kind"] == "new":
        record["extra"]["card_first_discount"] = True
        record["extra"]["card_first_double_stamp"] = True
    schema.touch(record)
    vault.write("customers", customers)
    requests = requests_of(vault)
    requests[request["id"]].update(status="issued", issued_at=now.isoformat(timespec="seconds"),
                                   card_tail=card_uid.strip().upper()[-4:], by="첫 태그")
    vault.write(REQUESTS, requests)
    return requests[request["id"]]


def unregister_card(vault, request_id: str, admin_id: str, now: datetime | None = None) -> dict:
    """운영자 '등록 해제': 그 카드로는 더 로그인 · 적립할 수 없다 (등록 전 카드도 닫는다)."""
    requests = requests_of(vault)
    request = requests.get(request_id)
    if request is None or request["status"] not in LIVE:
        raise ValueError("미사용 · 사용 중인 카드만 등록 해제할 수 있어요")
    if request["status"] == "issued":
        customers = vault.read("customers", default={})
        record = customers.get(request["customer_id"])
        if record is not None:
            record["extra"].pop("card_hash", None)
            record["extra"].pop("card_only_login", None)
            record["extra"].pop("card_first_discount", None)
            record["extra"].pop("card_first_double_stamp", None)
            schema.touch(record)
            vault.write("customers", customers)
    request.update(status="revoked", decided_at=(now or datetime.now()).isoformat(timespec="seconds"), by=admin_id)
    vault.write(REQUESTS, requests)
    return request


def remove_card_record(vault, request_id: str, admin_id: str, now: datetime | None = None) -> dict:
    """등록 해제 후 관리자 목록에서 제거한다. 기록 ID는 재사용되지 않게 보존한다."""
    requests = requests_of(vault)
    request = requests.get(request_id)
    if request is None or request["status"] == "removed":
        raise ValueError("목록에서 제거할 카드 기록을 찾을 수 없어요")
    if request["status"] in LIVE:
        unregister_card(vault, request_id, admin_id, now)
        requests = requests_of(vault)
        request = requests[request_id]
    request.update(status="removed", removed_at=(now or datetime.now()).isoformat(timespec="seconds"),
                   removed_by=admin_id)
    vault.write(REQUESTS, requests)
    return request


def masked_card(tail: str) -> str:
    """카드 번호는 끝 4자리만: '****D273'."""
    return f"****{tail}" if tail else ""


def is_lost_card(vault, card_uid: str) -> bool:
    digest = card_hash(card_uid)
    return any(digest in record["extra"].get("lost_card_hashes", [])
               for record in vault.read("customers", default={}).values())


def card_status_text(vault, customer: dict) -> str:
    """회원에게 보여 줄 한 줄: 카드 없음('') / 등록 전 / 사용 중."""
    if unused_card(vault, customer["id"]):
        return "회원카드 등록 전"
    if has_card(customer):
        return "회원카드 사용 중"
    return ""


def perks_text(policy: dict | None = None) -> str:
    """회원카드 혜택: '첫 주문 10% 할인 · 매 주문 3% 적립 · 스탬프 10개 = 음료 1잔 무료'."""
    policy = {**CARD_DEFAULTS, **(policy or {})}
    parts = []
    if policy["card_first_discount"]:
        parts.append(f"첫 주문 {policy['card_first_discount']}% 할인")
    parts.append(f"매 주문 {policy['card_point_rate']:g}% 적립")
    if policy["card_stamp_goal"]:
        parts.append(f"스탬프 {policy['card_stamp_goal']}개 = 음료 1잔 무료")
    return " · ".join(parts)


def first_card_discount(customer: dict | None, total: int, policy: dict | None = None) -> int:
    """카드를 등록한 그 주문 할인 (10원 단위 버림). 해당 없으면 0."""
    if not has_card(customer) or not customer["extra"].get("card_first_discount"):
        return 0
    percent = {**CARD_DEFAULTS, **(policy or {})}["card_first_discount"]
    return total * percent // 100 // 10 * 10
