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


def main() -> None:
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    crash_log.install(default_state_dir())
    AppController().run()


if __name__ == "__main__":
    main()
