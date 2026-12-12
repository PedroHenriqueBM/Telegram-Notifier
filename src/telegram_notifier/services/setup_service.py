"""One-click setup: install Ollama if needed, start it and pull the model."""
from __future__ import annotations

from ..domain.errors import OllamaError
from ..domain.recommendation import Hardware, Recommendation, is_installed
from ..infrastructure import ollama_installer as installer
from ..infrastructure.ollama_client import OllamaClient


def setup_ollama(url: str, rec: Recommendation, hw: Hardware, progress: installer.Progress,
                 cancelled: installer.Cancelled = lambda: False) -> None:
    if not installer.is_local(url):
        raise OllamaError("automatic install only works with a local server URL", "install")
    have_runtime = installer.server_up(url) or installer.find_binary() is not None
    needed = rec.download_gb + (0 if have_runtime else installer.RUNTIME_DISK_GB)
    if 0 < hw.free_disk_gb < needed:
        raise OllamaError(f"{needed:.0f} GB needed, {hw.free_disk_gb:.0f} GB free", "disk")
    if not have_runtime:
        installer.install(progress, cancelled)
    progress("start", 0, 0)
    installer.ensure_running(url)
    models = [m.name for m in OllamaClient(url, rec.model, rec.context_tokens).list_models()]
    if not is_installed(rec.model, models):
        installer.pull_model(url, rec.model, progress, cancelled)
