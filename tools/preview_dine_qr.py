"""매장·포장 선택 화면의 QR 배치를 오프스크린 PNG로 확인한다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication
from face import FakeFace
from gui.main import KioskWindow, demo_vault


def main():
    app = QApplication([])
    window = KioskWindow(vault=demo_vault(), face_factory=lambda vault: FakeFace())
    window.cloud_sync.stop()
    window.resize(1200, 800)
    window.show()
    window.router.show_screen("idle")
    idle = window.router.screens["idle"]
    idle.dine_choice.open_choice()
    idle.dine_choice.group.setCurrentTime(380)
    app.processEvents()
    out = Path(__file__).resolve().parents[1] / "docs" / "dine_qr_preview.png"
    window.grab().save(str(out))
    idle.dine_choice.reset()
    app.processEvents()
    window.grab().save(str(out.with_name("dine_qr_hidden_preview.png")))
    print(out)
    window.close()


if __name__ == "__main__":
    main()
