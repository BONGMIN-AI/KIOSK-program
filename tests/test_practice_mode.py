"""반복 연습에서 공개 D1 조회·출력이 차단되는지 확인한다."""

import pytest


def test_practice_mode_blocks_public_sync_and_ticket_requests(monkeypatch, tmp_path):
    from gui.cloud_sync import sync_config
    from domain.tickets import public_ticket_request

    (tmp_path / "public_site_url.txt").write_text("https://example.test", encoding="utf-8")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "cloud_sync_token.txt").write_text("test-token", encoding="utf-8")
    monkeypatch.setenv("COFFEE_SPOON_PRACTICE", "1")

    assert sync_config(tmp_path) is None
    with pytest.raises(ValueError, match="연습 모드"):
        public_ticket_request("/api/kiosk/tickets/printed", "90000001")
