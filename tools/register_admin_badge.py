"""관리자 카드 등록: 카드 한 장을 태그하면 운영자 화면에 바로 들어갈 수 있다.

사용: python tools/register_admin_badge.py            카드 대기 → data/admin_badge.bin 저장
      python tools/register_admin_badge.py --remove   관리자 카드 지우기
키오스크를 끄고 실행한다 (카드 리더 포트를 같이 못 씀). 저장 파일은 이 PC의 이 Windows 계정에서만 풀린다.
등록한 카드는 키오스크에서 운영자 비밀번호나 얼굴 확인 없이 바로 운영자 화면을 연다.
"""
import sys
import ctypes as C
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import admin_badge
from domain.customers import card_hash
from gui.serial_card import BAUD, find_port, parse_line

WAIT_SECONDS = 60


def read_hid_card(label):
    """연결된 SV1520 리더에서 카드 한 장만 읽는다. UID 원문은 출력하지 않는다."""
    from gui import hid_device
    from gui.hid_card import VID, PID

    for path in hid_device.hid_paths():
        if f"vid_{VID:04x}&pid_{PID:04x}" not in path.lower():
            continue
        handle = hid_device.kernel.CreateFileW(path, 0x80000000, 3, None, 3, 0, None)
        if handle == hid_device.INVALID:
            raise SystemExit("SV1520 리더를 열 수 없어요. 키오스크를 먼저 닫아 주세요")
        try:
            pre = C.c_void_p()
            caps = hid_device.HIDP_CAPS()
            if not hid_device.hid.HidD_GetPreparsedData(handle, C.byref(pre)):
                raise OSError("SV1520 입력 정보를 읽을 수 없어요")
            try:
                hid_device.hid.HidP_GetCaps(pre, C.byref(caps))
            finally:
                hid_device.hid.HidD_FreePreparsedData(pre)
            if caps.InputReportByteLength <= 0:
                raise OSError("SV1520 카드 입력 채널이 없어요")
            print(f"{label}를 SV1520 리더에 대 주세요 ({WAIT_SECONDS}초 안에)…", flush=True)
            expired = threading.Event()
            def cancel_read():
                expired.set()
                hid_device.kernel.CancelIoEx(handle, None)
            timer = threading.Timer(WAIT_SECONDS, cancel_read)
            timer.daemon = True
            timer.start()
            try:
                while not expired.is_set():
                    data = C.create_string_buffer(caps.InputReportByteLength)
                    count = hid_device.W.DWORD()
                    if not hid_device.kernel.ReadFile(handle, data, len(data), C.byref(count), None):
                        break
                    number = hid_device.card_uid(data.raw[:count.value])
                    if number:
                        return number
            finally:
                timer.cancel()
            raise SystemExit("카드를 읽지 못했어요. 다시 실행해 주세요")
        finally:
            hid_device.kernel.CloseHandle(handle)
    return None


def read_card(label="관리자 카드"):
    number = read_hid_card(label)
    if number:
        return number
    import serial
    port = find_port()
    if not port:
        raise SystemExit("카드 리더(RC카 나노)를 찾지 못했어요. USB를 꽂고 다시 실행해 주세요")
    try:
        link = serial.Serial(port, BAUD, timeout=0.5)
    except serial.SerialException:
        raise SystemExit(f"{port}를 다른 프로그램이 쓰고 있어요. 키오스크 · 카드 리더 시험 창을 끄고 다시 실행해 주세요")
    print(f"{port} 연결. 아두이노가 켜지는 데 2초쯤 걸려요.")
    print(f"{label}를 리더기에 대 주세요 ({WAIT_SECONDS}초 안에)…", flush=True)
    end = time.monotonic() + WAIT_SECONDS
    with link:
        while time.monotonic() < end:
            number = parse_line(link.readline().decode("ascii", errors="ignore"))
            if number:
                return number
    raise SystemExit("카드를 읽지 못했어요. 다시 실행해 주세요")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if "--remove" in sys.argv:
        if admin_badge.PATH.exists():
            admin_badge.PATH.unlink()
        print("관리자 카드를 지웠어요")
        return
    number = read_card()
    print(f"카드 확인: ****{number[-4:]}")
    data = admin_badge.load()
    data["card_hash"] = card_hash(number)
    data.setdefault("face_profiles", {})
    admin_badge.save(data)
    print(f"\n완료! 관리자 카드 ****{number[-4:]}를 저장했어요 → {admin_badge.PATH}")
    print("키오스크에서 이 카드를 대면 바로 운영자 화면으로 들어가요.")
    print("※ 이 카드는 회원카드로 쓰지 마세요." if data.get("card_hash") else "")


if __name__ == "__main__":
    main()
