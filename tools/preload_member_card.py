"""실물 회원카드 한 장을 미리 등록한다. UID 원문은 파일에 저장하지 않는다.

시연 모드: python tools/preload_member_card.py --demo
실제 모드: python tools/preload_member_card.py
"""
import argparse
import getpass
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from core import auth
from core.storage import MemoryVault
from domain.member_cards import INVENTORY, preload_card
from domain.customers import card_hash

DEMO_PLACEHOLDER_HASH = card_hash("84E3D273")


def replace_demo_placeholder(vault, uid):
    """예시 1번을 실물 카드로 바꾸되 가상 카드 2~5번은 유지한다."""
    inventory = vault.read(INVENTORY, default={})
    placeholder = inventory.get(DEMO_PLACEHOLDER_HASH)
    if not placeholder or placeholder.get("sequence") != 1 or placeholder.get("status") != "available":
        raise ValueError("교체할 예시 1번 카드가 없어요. 현재 재고를 확인해 주세요")
    if card_hash(uid.strip().upper()) == DEMO_PLACEHOLDER_HASH:
        return placeholder
    del inventory[DEMO_PLACEHOLDER_HASH]
    vault.write(INVENTORY, inventory)
    entry = preload_card(vault, uid)
    inventory = vault.read(INVENTORY)
    inventory[entry["hash"]]["sequence"] = 1
    vault.write(INVENTORY, inventory)
    return inventory[entry["hash"]]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="회원카드 사전 등록")
    parser.add_argument("--demo", action="store_true", help="시연 모드의 메모리 금고용 설정 생성")
    parser.add_argument("--scan", action="store_true", help="RFID 리더로 고객용 카드를 직접 읽기")
    parser.add_argument("--replace-demo-card", action="store_true", help="시연 재고 1번의 예시 카드를 실물 카드로 교체")
    parser.add_argument("--admin", default="admin", help="실제 모드 관리자 ID")
    args = parser.parse_args()
    if args.replace_demo_card and not args.demo:
        parser.error("--replace-demo-card는 --demo와 함께 사용해 주세요")

    if args.demo:
        vault = MemoryVault()
        path = config.DATA_DIR / "demo_card_inventory.json"
        if path.exists():
            vault.write(INVENTORY, json.loads(path.read_text(encoding="utf-8")))
    else:
        if not config.KEYSTORE_PATH.exists():
            raise SystemExit("실제 모드의 암호화 금고가 없습니다. --demo를 사용하세요")
        password = getpass.getpass("관리자 비밀번호: ")
        vault = auth.unlock(config.KEYSTORE_PATH, config.DATA_DIR, args.admin, password)

    if args.scan:
        from tools.register_admin_badge import read_card
        uid = read_card("고객용 회원카드")
    else:
        uid = getpass.getpass("고객용 카드 번호(화면에 표시되지 않음): ")
    entry = replace_demo_placeholder(vault, uid) if args.replace_demo_card else preload_card(vault, uid)
    if args.demo:
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(vault.read(INVENTORY), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"미배정 회원카드 1장 등록 완료 (끝 4자리: {entry['tail']})")


if __name__ == "__main__":
    main()
