import sys

from .app import AppController
from .infrastructure import crash_log
from .infrastructure.state_repository import default_state_dir


def selftest() -> int:
    """Headless-ish smoke check used on the *frozen* executable: UI libs, images and bundled resources."""
    import customtkinter as ctk

    from .i18n import Translator
    from .resources import resource_path
    from .ui.carousel import TutorialCarousel

    import zstandard  # noqa: F401 - needed to unpack Ollama on Linux

    for rel in ("docker/docker-compose.yml", "tutorial/slide1.png", "tutorial/slide5.png"):
        assert resource_path(rel).exists(), f"missing resource {rel}"
    tr = Translator("pt")
    assert tr.t("tb.new") != "tb.new"
    root = ctk.CTk()
    TutorialCarousel(root, tr).pack()
    root.update()
    root.destroy()
    print("selftest ok")
    return 0


def setup_cli(model: str) -> int:
    """Run the one-click Ollama setup without the UI: ``--setup-ollama [model]`` (auto = by hardware)."""
    from dataclasses import replace

    from .domain.models import Settings
    from .domain.recommendation import recommend
    from .infrastructure import hardware
    from .infrastructure.ollama_client import OllamaClient
    from .services.setup_service import setup_ollama

    hw = hardware.detect()
    rec = recommend(hw)
    if model != "auto":
        rec = replace(rec, model=model)
    log_dir = default_state_dir()
    log_dir.mkdir(parents=True, exist_ok=True)
    with open(log_dir / "setup-ollama.log", "w", encoding="utf-8") as log:
        def say(text: str) -> None:            # the Windows executable has no console: keep a file
            log.write(text + "\n")
            log.flush()
            if sys.stdout:
                print(text, flush=True)

        seen: list[str] = []

        def progress(stage: str, _done: int, _total: int) -> None:
            if stage not in seen:
                seen.append(stage)
                say(stage)
        say(f"{hw} -> {rec.model}")
        try:
            url = Settings().ollama_url
            setup_ollama(url, rec, hw, progress)
            say("checking that the model answers")
            OllamaClient(url, rec.model, rec.context_tokens).preflight()
        except Exception as exc:  # noqa: BLE001 - report and exit non-zero
            say(f"FAILED: {exc}")
            return 1
        say("setup ok")
    return 0


def main() -> None:
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if "--setup-ollama" in sys.argv:
        rest = sys.argv[sys.argv.index("--setup-ollama") + 1:]
        sys.exit(setup_cli(rest[0] if rest else "auto"))
    crash_log.install(default_state_dir())
    AppController().run()


if __name__ == "__main__":
    main()
