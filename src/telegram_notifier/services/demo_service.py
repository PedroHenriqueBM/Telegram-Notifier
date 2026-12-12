"""Exports the demo Docker Compose environment so the app can be demonstrated."""
from __future__ import annotations

from pathlib import Path

from ..resources import resource_path


def export_demo_compose(target_dir: Path) -> Path:
    """Write docker-compose.yml (+ empty demo folders) into ``target_dir``."""
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "demo" / "logs").mkdir(parents=True, exist_ok=True)
    (target_dir / "demo" / "project").mkdir(parents=True, exist_ok=True)
    dest = target_dir / "docker-compose.yml"
    dest.write_text(resource_path("docker/docker-compose.yml").read_text(encoding="utf-8"),
                    encoding="utf-8")
    return dest
