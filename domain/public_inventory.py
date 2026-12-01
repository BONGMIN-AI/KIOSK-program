"""Worker·D1 재고 스냅샷을 키오스크 화면용 메뉴에 반영한다."""


def apply_public_stock(vault, remote_stock: dict) -> list[str]:
    if not isinstance(remote_stock, dict):
        return []
    menu = vault.read("menu", default={})
    changed = []
    for menu_id, stock in remote_stock.items():
        if menu_id not in menu or type(stock) is not int or stock < 0:
            continue
        item = menu[menu_id]
        if item.get("stock") == stock and bool(item.get("sold_out")) == (stock == 0):
            continue
        item["stock"] = stock
        item["sold_out"] = stock == 0
        changed.append(menu_id)
    if changed:
        vault.write("menu", menu)
    return changed
