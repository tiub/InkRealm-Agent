from __future__ import annotations

from dataclasses import dataclass, field

from ..runtime.workspace_factory import NovelRuntime


@dataclass
class ProjectSession:
    project_id: str
    runtime: NovelRuntime
    agent_signature: tuple[str, ...] = field(default_factory=tuple)
