from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from agentflow import BaseLLM, LLMConfig


@dataclass
class AppConfig:
    data_dir: Path
    product_db_path: Path
    workspace_db_path: str = ":memory:"
    env_path: Path | None = None
    llm_factory: Callable[[str, LLMConfig], BaseLLM] | None = None

    @classmethod
    def from_data_dir(
        cls,
        data_dir: Path,
        env_path: Path | None = None,
        llm_factory: Callable[[str, LLMConfig], BaseLLM] | None = None,
    ) -> "AppConfig":
        resolved = data_dir.resolve()
        resolved.mkdir(parents=True, exist_ok=True)
        return cls(
            data_dir=resolved,
            product_db_path=resolved / "agentworld.db",
            workspace_db_path=":memory:",
            env_path=env_path.resolve() if isinstance(env_path, Path) else env_path,
            llm_factory=llm_factory,
        )


def find_default_env_path(extra_roots: Iterable[Path] | None = None) -> Path | None:
    """Find the nearest usable .env for local development.

    We intentionally search both the current working directory lineage and the
    package lineage so the app can be started from either the repo root or the
    project subdirectory.
    """
    seen: set[Path] = set()
    candidates: list[Path] = []

    for root in extra_roots or []:
        resolved_root = root.resolve()
        candidates.extend([resolved_root, *resolved_root.parents])

    for root in [Path.cwd(), Path(__file__).resolve()]:
        resolved_root = root.resolve()
        candidates.extend([resolved_root, *resolved_root.parents])

    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        env_path = candidate / ".env"
        if env_path.exists():
            return env_path.resolve()

    return None
