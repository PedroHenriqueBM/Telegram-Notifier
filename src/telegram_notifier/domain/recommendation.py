"""Pick a base model that fits the machine (pure rules, no I/O)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Hardware:
    ram_gb: float           # 0 = unknown
    vram_gb: float = 0.0    # largest NVIDIA GPU; 0 = none detected
    free_disk_gb: float = 0.0
    cpus: int = 1


@dataclass(frozen=True)
class Recommendation:
    model: str
    download_gb: float
    context_tokens: int
    limited: bool = False   # the machine is weak: results will be poor


def recommend(hw: Hardware) -> Recommendation:
    # Thresholds sit below the nominal sizes because the OS reports less (8 GB shows as ~7.6).
    if hw.vram_gb >= 11:
        return Recommendation("qwen2.5:14b", 9.0, 8192)
    if hw.vram_gb >= 7 or hw.ram_gb >= 14.5:
        return Recommendation("qwen2.5:7b", 4.7, 8192)
    if hw.ram_gb >= 5.5 or hw.ram_gb == 0:
        return Recommendation("llama3.2", 2.0, 4096)
    return Recommendation("llama3.2:1b", 1.3, 2048, limited=True)


def is_installed(model: str, installed: list[str]) -> bool:
    wanted = model if ":" in model else f"{model}:latest"
    return any(wanted == (n if ":" in n else f"{n}:latest") for n in installed)
