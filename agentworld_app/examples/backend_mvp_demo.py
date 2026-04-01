from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agentworld_app import run_backend_mvp_demo


if __name__ == "__main__":
    result = run_backend_mvp_demo()

    print("=== AgentWorld Backend MVP Demo ===")
    print("\n--- Project ---")
    print(result.project)

    print("\n--- Replies ---")
    for index, reply in enumerate(result.replies, start=1):
        print(f"[Reply {index}] {reply}\n")

    print("--- Canon ---")
    for entry in result.canon_entries:
        print(f"- {entry['status']:<8} {entry['category']:<10} {entry['title']}: {entry['content']}")

    print("\n--- Artifacts ---")
    for artifact in result.artifacts:
        print(f"- {artifact['kind']:<14} v{artifact['version']}: {artifact['title']}")

    print("\n--- Trace ---")
    print(result.trace)
