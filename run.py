"""PyInstaller / dev entry point."""
import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).parent / "src"))

from telegram_notifier.__main__ import main

if __name__ == "__main__":
    main()
