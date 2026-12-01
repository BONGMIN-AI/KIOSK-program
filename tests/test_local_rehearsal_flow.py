"""카메라와 공개 서버 없이 조민기의 현장 가입·카드 재로그인을 확인한다."""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pytest


def test_signup_card_stamp_and_immediate_relogin(monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from domain.customers import find_by_card
    from domain.member_cards import INVENTORY, preload_card
    from face import FakeFace
    from gui.main import KioskWindow, demo_vault

    monkeypatch.setenv("COFFEE_SPOON_PRACTICE", "1")
    app = QApplication.instance() or QApplication([])
    vault = demo_vault(random_members=True)
    vault.write(INVENTORY, {})
    rehearsal_card = "A1B2C3D4"
    preload_card(vault, rehearsal_card)
    window = KioskWindow(vault=vault, face_factory=lambda _: FakeFace())
    window.show()
    app.processEvents()
    try:
        router = window.router
        router.show_screen("dine")
        router.screens["dine"].choose(False)
        router.open_action("signup")
        signup = router.screens["signup"]
        for field, value in (
            (signup.name, "조민기"),
            (signup.login_id, "mingi_rehearsal"),
            (signup.password, "1234"),
            (signup.password_again, "1234"),
            (signup.phone, "01077779999"),
        ):
            field.setText(value)
        signup.privacy.setChecked(True)
        signup.card_request.setChecked(True)
        signup.submit()
        assert router.current_name == "menu"
        assert router.session.card_kind == "new"

        customer_id = router.session.customer["id"]
        menu = router.screens["menu"]
        assert not menu.card_only_check.isChecked()

        menu.show_category("승차권")
        panel = menu.ticket_panel
        panel.buy_choice.click()
        panel.origin_field.setText("진천")
        panel.dest_field.setText("청주")
        panel.day_buttons[1].click()
        panel.search()
        assert panel.page_name() == "timetable"
        assert panel.time_title.text().startswith("진천 → 청주")
        next(button for button in panel.time_buttons if button.isEnabled()).click()
        panel.time_next.click()
        next(button for button in panel.seat_buttons.values() if button.isEnabled()).click()
        panel.seat_next.click()
        panel.with_drinks_button.click()
        assert len(router.session.tickets) == 1

        router.session.add("M001", None, 1)
        router.show_screen("cash")
        router.session.insert(50000)
        order = router.session.pay()
        assert order["card_kind"] == "new"
        assert order["card_stamp"]["earned"] == 2
        assert order["tickets"][0]["origin"] == "진천"
        assert order["tickets"][0]["destination"] == "청주"
        assert find_by_card(vault, rehearsal_card)["id"] == customer_id

        router.show_screen("idle")
        router.card_scanned(rehearsal_card)
        assert router.choosing_dine()
        router.choose_dine(False)
        assert router.current_name == "menu"
        assert router.session.customer["id"] == customer_id
        assert vault.read("customers")[customer_id]["extra"]["card_only_login"] is True
        menu = router.screens["menu"]
        assert menu.card_only_check.isChecked()
        menu.card_only_check.setChecked(False)
        assert vault.read("customers")[customer_id]["extra"]["card_only_login"] is False
        menu.card_only_check.setChecked(True)
        assert vault.read("customers")[customer_id]["extra"]["card_only_login"] is True
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_existing_member_local_menu_and_allergy_warning(monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from face import FakeFace
    from gui.main import KioskWindow, demo_vault

    monkeypatch.setenv("COFFEE_SPOON_PRACTICE", "1")
    app = QApplication.instance() or QApplication([])
    vault = demo_vault(random_members=True)
    window = KioskWindow(vault=vault, face_factory=lambda _: FakeFace())
    window.show()
    app.processEvents()
    try:
        router = window.router
        router.start_member_order(vault.read("customers")["C0201"])
        menu = router.screens["menu"]
        assert menu.category == "My Menu"
        assert len(router.session.likes()) == 2
        assert [(route["origin"], route["destination"])
                for route in router.session.saved_routes()] == [("천안", "서울경부")]
        assert router.session.allergy_warning("M003") == ["우유"]
        menu.show_category("커피")
        menu.open_option("M003")
        menu.popup.add_to_cart()
        assert menu.popup.warning.isVisible()
        assert "우유" in menu.popup.warning_text.text()
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
