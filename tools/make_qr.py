"""키오스크 옆에 붙일 모바일 주문 QR 안내지를 만든다.

사용: python tools/make_qr.py [저장할 폴더]      → QR_모바일주문.png · QR_안내지.html
QR에는 공개 HTTPS 주소가 들어간다. 키오스크 PC와 같은 와이파이에 있을 필요가 없다.
QR 그림은 segno 또는 qrcode가 그린다.
"""
import base64
import os
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "release"
    out.mkdir(parents=True, exist_ok=True)
    public_url_file = ROOT / "public_site_url.txt"
    url = (os.environ.get("KIOSK_PUBLIC_URL") or
           (public_url_file.read_text(encoding="utf-8").strip() if public_url_file.exists() else ""))
    if not url.startswith("https://"):
        raise SystemExit("공개 HTTPS 주소가 없습니다. public_site_url.txt 또는 KIOSK_PUBLIC_URL을 설정하세요")
    url = url.rstrip("/") + "/"
    display_name = urlsplit(url).hostname.split(".")[0]
    png = out / "QR_모바일주문.png"
    try:
        import segno
        segno.make(url, error="m").save(str(png), scale=12, border=2, dark="#3C1B03")
    except ImportError:
        import qrcode
        from qrcode.constants import ERROR_CORRECT_M
        code = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=12, border=2)
        code.add_data(url)
        code.make(fit=True)
        code.make_image(fill_color="#3C1B03", back_color="white").save(png)
    shutil.copy2(png, ROOT / "gui" / "assets" / "mobile_order_qr.png")
    logo = ROOT / "gui" / "assets" / "logo_main.png"
    logo_tag = (f'<img class="logo" src="data:image/png;base64,{base64.b64encode(logo.read_bytes()).decode()}">'
                if logo.exists() else "")
    qr = base64.b64encode(png.read_bytes()).decode()
    (out / "QR_안내지.html").write_text(f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>QR 안내지</title><style>
body {{ margin:0; background:#F7EEE3; font-family:"Noto Sans KR","Malgun Gothic",sans-serif; color:#3C1B03; }}
.sign {{ width:420px; margin:30px auto; background:#fff; border-radius:28px; padding:30px 30px 24px; text-align:center;
        box-shadow:0 6px 24px rgba(60,27,3,.12); }}
.logo {{ width:110px; }} h1 {{ font-size:28px; margin:8px 0 4px; }} p {{ margin:4px 0; color:#7A6252; font-size:17px; }}
.qr {{ width:300px; margin:16px 0 8px; }} .url {{ font-size:14px; color:#B66B2E; }}
@media print {{ body {{ background:#fff; }} .sign {{ box-shadow:none; }} }}
</style></head><body><div class="sign">{logo_tag}<h1>휴대폰으로 주문하기</h1>
<p>QR을 찍고 메뉴를 고른 뒤 카드결제 버튼을 누르세요</p><p>카드결제는 시연용이며 실제 청구는 없습니다</p>
<img class="qr" src="data:image/png;base64,{qr}"><div class="url">{display_name}</div></div></body></html>""",
                                       encoding="utf-8")
    print(f"QR 주소: {url}")
    print(f"만들었어요: {png}  ·  {out / 'QR_안내지.html'}")


if __name__ == "__main__":
    main()
