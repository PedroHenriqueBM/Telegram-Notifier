import json
from pathlib import Path

from telegram_notifier.i18n import Translator

LOC = Path(__file__).parent.parent / "src/telegram_notifier/i18n/locales"


def test_locales_have_same_keys():
    en = json.loads((LOC / "en.json").read_text(encoding="utf-8"))
    pt = json.loads((LOC / "pt.json").read_text(encoding="utf-8"))
    assert set(en) == set(pt)


def test_switch_and_fallback():
    tr = Translator("pt")
    assert tr.t("tb.new") != Translator("en").t("tb.new")
    assert tr.t("missing.key") == "missing.key"
    assert Translator("xx").language == "en"


def test_every_ready_made_prompt_is_translated():
    from telegram_notifier.domain.presets import LOG_PRESETS, STATIC_PRESETS
    for lang in ("pt", "en"):
        tr = Translator(lang)
        for kind, ids in (("log", LOG_PRESETS), ("static", STATIC_PRESETS)):
            for pid in ids:
                for part in ("name", "text"):
                    key = f"preset.{kind}.{pid}.{part}"
                    assert tr.t(key) != key
