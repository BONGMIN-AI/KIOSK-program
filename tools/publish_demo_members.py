"""시연 모드의 회원·주문·혜택 표본을 공개 사이트의 초기 데이터로 올린다.

기본 실행은 업로드 대상 건수만 확인한다.
최종 업로드: python tools/publish_demo_members.py --upload
토큰은 data/cloud_sync_token.txt에서만 읽고 출력하지 않는다.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import schema  # noqa: E402
from core.storage import MemoryVault  # noqa: E402
from domain import seed  # noqa: E402
from domain.demo_activity import add_demo_activity  # noqa: E402
from domain.public_members import member_snapshot, without_team_demo_members  # noqa: E402
from domain.random_members import make_random_members  # noqa: E402
from domain.seasonal_theme import set_theme  # noqa: E402
from domain.team_members import add_team_members  # noqa: E402


def demo_snapshot() -> list[dict]:
    vault = MemoryVault()
    vault.write("settings", dict(schema.DEFAULT_SETTINGS))
    seed.run(vault)
    seed.add_demo_events(vault)
    set_theme(vault, "none")
    make_random_members(vault)
    add_team_members(vault)
    add_demo_activity(vault)
    return without_team_demo_members(member_snapshot(vault))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--upload", action="store_true", help="준비된 시연 회원을 공개 D1에 업로드")
    parser.add_argument("--dry-run", action="store_true", help="이전 사용법과 호환되는 건식 실행")
    parser.add_argument("--member-id", action="append", default=[], help="지정한 회원 ID만 준비·업로드 (반복 가능)")
    args = parser.parse_args()
    if args.upload and args.dry_run:
        parser.error("--upload와 --dry-run은 함께 사용할 수 없습니다")
    members = demo_snapshot()
    if args.member_id:
        selected = set(args.member_id)
        members = [member for member in members if member["id"] in selected]
        if len(members) != len(selected):
            parser.error("업로드 제외 대상이거나 없는 회원 ID가 포함됐습니다")
    if any(member["phone"] != ("12341234" if member["id"] == "C0201" else f"demo-{member['id']}")
           for member in members):
        raise RuntimeError("시연 회원 전화번호 익명화 검사가 실패했습니다")
    print(f"회원 {len(members)}명, 회원 주문 {sum(len(m['profile']['orders']) for m in members)}건")
    if not args.upload:
        print("건식 실행: --upload를 지정하기 전까지 공개 D1에 쓰지 않습니다")
        return
    url = (ROOT / "public_site_url.txt").read_text(encoding="utf-8").strip().rstrip("/")
    token = (ROOT / "data" / "cloud_sync_token.txt").read_text(encoding="utf-8").strip()
    for start in range(0, len(members), 5):
        body = json.dumps({"members": members[start:start + 5]}, ensure_ascii=False).encode("utf-8")
        request = Request(url + "/api/kiosk/members", data=body, method="POST", headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0",
        })
        with urlopen(request, timeout=15) as response:
            result = json.load(response)
        if result.get("updated") != len(members[start:start + 5]):
            raise RuntimeError("일부 회원 업로드가 누락됐습니다")
    print("공개 웹 회원 데이터 업로드 완료")


if __name__ == "__main__":
    main()
