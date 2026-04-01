from __future__ import annotations

from pathlib import Path
import shutil
import uuid

import pytest


@pytest.fixture
def tmp_path() -> Path:
    """
    Workspace-local tmp path fixture.

    Some restricted environments deny access to the default pytest temp roots
    (for example `%LOCALAPPDATA%\\Temp\\pytest-of-*`). Using a local path keeps
    tests deterministic and avoids unrelated permission noise.
    """
    root = (Path(__file__).resolve().parent / ".pytest-local-tmp").resolve()
    root.mkdir(parents=True, exist_ok=True)

    case_dir = root / uuid.uuid4().hex
    case_dir.mkdir(parents=True, exist_ok=False)

    try:
        yield case_dir
    finally:
        shutil.rmtree(case_dir, ignore_errors=True)
