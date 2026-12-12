import yaml  # noqa: F401  (PyYAML only needed for tests)

from telegram_notifier.services.demo_service import export_demo_compose


def test_export_demo_compose(tmp_path):
    path = export_demo_compose(tmp_path / "d")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert {"seed-project", "fake-app"} <= set(data["services"])
    assert (tmp_path / "d/demo/logs").is_dir() and (tmp_path / "d/demo/project").is_dir()
