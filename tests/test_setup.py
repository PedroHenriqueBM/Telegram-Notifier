import io
import tarfile

import pytest
import zstandard

from telegram_notifier.domain.errors import OllamaError
from telegram_notifier.domain.recommendation import Hardware, is_installed, recommend
from telegram_notifier.infrastructure import ollama_installer as installer
from telegram_notifier.services import setup_service


@pytest.mark.parametrize("ram,vram,model", [
    (3.8, 0, "llama3.2:1b"), (7.6, 0, "llama3.2"), (15.4, 0, "qwen2.5:7b"),
    (7.6, 8, "qwen2.5:7b"), (31, 12, "qwen2.5:14b"), (0, 0, "llama3.2"),
])
def test_model_follows_the_hardware(ram, vram, model):
    assert recommend(Hardware(ram, vram)).model == model


def test_installed_names_ignore_the_latest_tag():
    assert is_installed("llama3.2", ["llama3.2:latest"])
    assert not is_installed("llama3.2", ["llama3.2:1b"])


def test_checksum_lookup():
    listing = "abc123  ./OllamaSetup.exe\ndef456  ./other\n"
    assert installer.expected_sha256(listing, "OllamaSetup.exe") == "abc123"
    with pytest.raises(OllamaError):
        installer.expected_sha256(listing, "missing")


def test_extract_tar_zst(tmp_path):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        info = tarfile.TarInfo("bin/ollama")
        info.size, info.mode = 2, 0o755
        tar.addfile(info, io.BytesIO(b"hi"))
    archive = tmp_path / "a.tar.zst"
    archive.write_bytes(zstandard.ZstdCompressor().compress(raw.getvalue()))
    installer.extract_tar_zst(archive, tmp_path / "out")
    assert (tmp_path / "out/bin/ollama").read_bytes() == b"hi"


def test_setup_refuses_remote_server_and_full_disk(monkeypatch):
    rec = recommend(Hardware(8))
    with pytest.raises(OllamaError):
        setup_service.setup_ollama("http://10.0.0.5:11434", rec, Hardware(8, free_disk_gb=100), lambda *a: None)
    monkeypatch.setattr(installer, "server_up", lambda url: False)
    monkeypatch.setattr(installer, "find_binary", lambda: None)
    with pytest.raises(OllamaError) as err:
        setup_service.setup_ollama("http://localhost:11434", rec, Hardware(8, free_disk_gb=3), lambda *a: None)
    assert err.value.code == "disk"
