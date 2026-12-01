"""사전 등록한 한 장의 카드가 결제 즉시 한 회원에게만 배정되는지 확인."""
import pytest

from core.storage import MemoryVault
from domain import seed
from domain.cart import add_item
from domain.customers import find_by_card
from domain.member_cards import INVENTORY, next_preloaded_card, preload_card, requests_of
from domain.orders import complete_order


def make_vault():
    vault = MemoryVault()
    seed.run(vault)
    return vault


def buy_card(vault, customer_id):
    cart = add_item({}, "M001", 1, None, vault.read("menu"))
    return complete_order(vault, cart, 10000, customer_id=customer_id, card_kind="new")


def test_preloaded_card_is_issued_on_payment_and_cannot_be_issued_twice():
    vault = make_vault()
    uid = "A1B2C3D4"
    preload_card(vault, uid)
    first = buy_card(vault, "C0002")
    assert find_by_card(vault, uid)["id"] == "C0002"
    assert find_by_card(vault, uid)["extra"]["card_only_login"] is True
    assert list(requests_of(vault).values())[0]["status"] == "issued"
    assert next(iter(vault.read(INVENTORY).values()))["status"] == "issued"
    assert uid not in str(vault.read(INVENTORY))

    before = (vault.read("orders"), vault.read("menu"), vault.read("customers"))
    with pytest.raises(ValueError, match="재고가 없어요"):
        buy_card(vault, "C0003")
    assert (vault.read("orders"), vault.read("menu"), vault.read("customers")) == before
    assert first["card_kind"] == "new"
    assert first["card_stamp"]["earned"] == 2


def test_duplicate_card_preload_is_rejected():
    vault = make_vault()
    preload_card(vault, "A1B2C3D4")
    with pytest.raises(ValueError, match="이미 등록된"):
        preload_card(vault, "a1b2c3d4")


def test_card_only_purchase_allows_first_tag_login():
    vault = make_vault()
    uid = "CARDONLY1"
    preload_card(vault, uid)

    order = complete_order(vault, {}, 10000, customer_id="C0002", card_kind="new")

    assert order["card_kind"] == "new"
    assert find_by_card(vault, uid)["id"] == "C0002"
    assert find_by_card(vault, uid)["extra"]["card_only_login"] is True
    assert next_preloaded_card(vault) is None


def test_preloaded_cards_are_issued_in_sequence():
    vault = make_vault()
    first_uid, second_uid = "A1B2C3D4", "DEMO0002"
    preload_card(vault, first_uid)
    preload_card(vault, second_uid)
    assert next_preloaded_card(vault)["sequence"] == 1

    buy_card(vault, "C0002")
    assert find_by_card(vault, first_uid)["id"] == "C0002"
    assert next_preloaded_card(vault)["sequence"] == 2

    buy_card(vault, "C0003")
    assert find_by_card(vault, second_uid)["id"] == "C0003"
    assert next_preloaded_card(vault) is None
