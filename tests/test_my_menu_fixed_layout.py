"""My Menu fits the kiosk screen; the card login setting lives in the title popup."""
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication
import pytest

from face import FakeFace
from gui.main import KioskWindow, demo_vault


@pytest.mark.parametrize("width,height", [(1920, 1080), (1600, 900), (1280, 720)])
def test_my_menu_is_fixed_and_card_option_is_in_title_popup(width, height):
    app = QApplication.instance() or QApplication([])
    window = KioskWindow(vault=demo_vault(random_members=True),
                         face_factory=lambda _: FakeFace())
    window.resize(width, height)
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
        menu.caffeine_amount.setText("300mg")
        menu.caffeine_message.setText("월요일에 가장 많은 카페인을 섭취했어요!")
        menu.alert_title.setText("카페인 알리미 꺼짐")
        menu.alert_text.setText("오른쪽 위 톱니바퀴로 이번 주 제한을 정할 수 있어요")
        app.processEvents()
        labels = (menu.caffeine_summary, menu.caffeine_amount, menu.caffeine_message,
                  menu.alert_title, menu.alert_text)
        card = menu.caffeine_amount.parentWidget()
        spans = [(item.mapTo(card, QPoint(0, 0)).y(),
                  item.mapTo(card, QPoint(0, item.height())).y()) for item in labels]
        assert all(top >= previous_bottom for (_, previous_bottom), (top, _) in zip(spans, spans[1:]))
        assert all(bottom <= card.height() for _, bottom in spans)
        assert all(item.height() >= item.fontMetrics().height() for item in labels)
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
