from telegram_notifier.domain.models import AppState, Item, Severity


def make(**kw):
    base = dict(name="x", telegram_chat="1")
    base.update(kw)
    return Item(**base)


def test_log_only_is_valid():
    i = make(log_folder="/l", log_rules="r")
    assert i.validate() == [] and i.monitors_logs and not i.can_analyze_project


def test_project_only_without_frequency_is_manual():
    i = make(project_folder="/p", static_rules="r")
    assert i.validate() == [] and i.can_analyze_project and not i.has_scheduled_report


def test_frequency_requires_project_and_rules():
    i = make(log_folder="/l", log_rules="r", report_frequency_minutes=10)
    assert "err.freq_needs_project" in i.validate()


def test_half_declared_pairs_are_rejected():
    assert "err.log_pair" in make(log_folder="/l").validate()
    assert "err.static_pair" in make(static_rules="r").validate()


def test_nothing_declared_and_missing_basics():
    assert "err.nothing_to_monitor" in make().validate()
    assert "err.users_required" in make(telegram_chat="").validate()
    assert "err.name_required" in make(name=" ").validate()


def test_state_roundtrip():
    st = AppState(items=[make(project_folder="/p", static_rules="r", report_frequency_minutes=5)])
    again = AppState.from_dict(st.to_dict())
    assert again.items[0].report_frequency_minutes == 5 and again.items[0].id == st.items[0].id


def test_severity_parse_fallback():
    assert Severity.parse("HIGH") is Severity.HIGH
    assert Severity.parse("???") is Severity.MEDIUM


def test_only_one_numeric_recipient():
    assert "err.user_invalid" in make(telegram_chat="1,2", log_folder="/l", log_rules="r").validate()
    assert "err.user_invalid" in make(telegram_chat="@someone", log_folder="/l", log_rules="r").validate()


def test_legacy_recipient_list_is_migrated_to_the_detected_chat():
    old = {"settings": {"default_chat": "555"},
           "items": [{"name": "a", "telegram_users": ["@name"]}, {"name": "b", "telegram_users": ["7", "8"]}]}
    assert [i.telegram_chat for i in AppState.from_dict(old).items] == ["555", "7"]
