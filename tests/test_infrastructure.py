import os
import time

from telegram_notifier.domain.models import AppState, Item
from telegram_notifier.infrastructure.file_system import (
    char_budget, chunk_file, read_log_snapshot, scan_project)
from telegram_notifier.infrastructure.ollama_client import parse_json_loose
from telegram_notifier.infrastructure.state_repository import StateRepository
from telegram_notifier.infrastructure.telegram_client import split_message


def test_state_repository_roundtrip_and_corruption(tmp_path):
    repo = StateRepository(tmp_path)
    assert repo.load().items == []
    repo.save(AppState(items=[Item(name="a", telegram_chat="1")]))
    assert repo.load().items[0].name == "a"
    repo.path.write_text("{broken")
    try:
        repo.load()
        assert False
    except Exception:
        assert repo.path.with_suffix(".corrupt").exists()


def test_log_snapshot_keeps_latest_lines_within_budget(tmp_path):
    log = tmp_path / "app.log"
    log.write_text("\n".join(f"line {i}" for i in range(5000)))
    snap = read_log_snapshot(str(tmp_path), 1000)
    assert len(snap.text) <= 1100
    assert "line 4999" in snap.text and "line 0\n" not in snap.text


def test_log_signature_changes_on_append(tmp_path):
    log = tmp_path / "a.log"
    log.write_text("x\n")
    s1 = read_log_snapshot(str(tmp_path), 1000).signature
    time.sleep(0.01)
    log.write_text("x\ny\n")
    assert read_log_snapshot(str(tmp_path), 1000).signature != s1


def test_chunking_respects_budget_and_skips_junk(tmp_path):
    (tmp_path / "big.py").write_text("\n".join(f"x{i} = {i}" for i in range(2000)))
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "bad.js").write_text("x")
    (tmp_path / "img.png").write_bytes(b"\x00\x01")
    (tmp_path / "package-lock.json").write_text("{}")
    (tmp_path / "Makefile").write_text("all:\n\techo hi\n")      # no extension: still analysed
    scan = scan_project(str(tmp_path))
    files = [f for f in scan.files if f.name == "big.py"]
    assert sorted(f.name for f in scan.files) == ["Makefile", "big.py"]
    assert {r for _, r in scan.skipped} == {"noise", "binary"}
    chunks = chunk_file(str(tmp_path), files[0], 1500)
    assert len(chunks) > 1 and all(len(c.text) <= 1500 for c in chunks)
    assert "".join(c.text for c in chunks) == files[0].read_text()
    assert char_budget(4096) < 4096 * 3


def test_split_message_limit():
    text = "\n".join("a" * 100 for _ in range(200))
    parts = split_message(text, 1000)
    assert all(len(p) <= 1000 for p in parts) and len(parts) > 1


def test_parse_json_loose():
    assert parse_json_loose('ok ```json\n{"findings": []}\n```') == {"findings": []}


def test_telegram_error_classification():
    from telegram_notifier.infrastructure.http import HttpError
    from telegram_notifier.infrastructure.telegram_client import TelegramClient
    c = TelegramClient("1111:abc")
    cls = lambda m, st=400: c._classify(HttpError(m, st)).code
    assert cls('HTTP 403: {"description":"Forbidden: bot can\'t send messages to bots"}', 403) == "to_bot"
    assert cls('HTTP 400: Bad Request: chat not found') == "chat_not_found"
    assert cls('HTTP 403: Forbidden: bot can\'t initiate conversation with a user', 403) == "cannot_initiate"
    assert cls('HTTP 409: Conflict: can\'t use getUpdates method while webhook is active', 409) == "webhook"
    assert c.bot_id == "1111"


def test_detect_chats_against_realistic_telegram_payload():
    import json, threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from telegram_notifier.infrastructure.telegram_client import TelegramClient

    payload = {"ok": True, "result": [
        {"update_id": 1, "my_chat_member": {"chat": {"id": 6104728301, "first_name": "Demo", "type": "private"}}},
        {"update_id": 2, "message": {"message_id": 5, "from": {"id": 6104728301, "is_bot": False},
                                     "chat": {"id": 6104728301, "first_name": "Demo", "username": "usuario_demo",
                                              "type": "private"}, "text": "/start",
                                     "entities": [{"type": "bot_command", "offset": 0, "length": 6}]}}]}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps(payload if self.path.endswith("/getUpdates") else {"ok": True, "result": {"url": ""}}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(body)
        def log_message(self, *a): pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        c = TelegramClient("111:abc")
        c.API = f"http://127.0.0.1:{srv.server_port}"
        chats, n = c.detect_chats()
        assert chats == [("6104728301", "usuario_demo")] and n == 2
        assert c.webhook_url() == ""
    finally:
        srv.shutdown()
