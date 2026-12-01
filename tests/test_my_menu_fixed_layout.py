"""My Menu fits the kiosk screen; the card login setting lives in the title popup."""
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication

from face import FakeFace
from gui.main import KioskWindow, demo_vault


def test_my_menu_is_fixed_and_card_option_is_in_title_popup():
    app = QApplication.instance() or QApplication([])
    window = KioskWindow(vault=demo_vault(random_members=True),
                         face_factory=lambda _: FakeFace())
    window.resize(1920, 1080)
    window.show()
    app.processEvents()
    try:
        customer = next(iter(window.router.session.vault.read("customers").values()))
        window.router.start_member_order(customer)
        app.processEvents()
        menu = window.router.screens["menu"]
        menu.open_titles()
        app.processEvents()
        assert menu.card_only_check.isVisibleTo(menu.titles_sheet)
        menu.titles_sheet.hide()
        app.processEvents()
        assert menu.grid_area.verticalScrollBar().maximum() == 0
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
