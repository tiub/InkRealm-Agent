from __future__ import annotations

import os
from pathlib import Path

import uvicorn

from ..config import AppConfig, find_default_env_path
from .api import create_app


def build_app():
    package_root = Path(__file__).resolve().parents[3]
    repo_root = package_root.parent
    data_dir = Path(os.getenv("AGENTWORLD_DATA_DIR", repo_root / ".agentworld-data"))
    env_path_value = os.getenv("AGENTWORLD_ENV_PATH")
    env_path = Path(env_path_value).resolve() if env_path_value else find_default_env_path([repo_root, package_root])
    return create_app(AppConfig.from_data_dir(data_dir, env_path=env_path))


app = build_app()


def main() -> None:
    uvicorn.run(
        app,
        host=os.getenv("AGENTWORLD_HOST", "127.0.0.1"),
        port=int(os.getenv("AGENTWORLD_PORT", "8010")),
        reload=False,
    )


if __name__ == "__main__":
    main()
