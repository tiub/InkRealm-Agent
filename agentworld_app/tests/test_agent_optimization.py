from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent))

from agentflow import InfoPacket, PacketType
from agentflow.manager import InfoManager
from agentflow.plugins.memory_plugin import MemoryPlugin
from agentworld_app.app import AgentWorldBackend
from agentworld_app.config import AppConfig
from agentworld_app.runtime.agents import resolve_agent_prompt
from agentworld_app.runtime.product_processors import OptimizeProjectAgentProcessor, ReviewProjectAgentProcessor
from agentworld_app.runtime.prompt_patches import PROMPT_PATCH_METADATA_KEY, PROMPT_PATCH_SOURCE_METADATA_KEY


def _save_tool_exchange(
    manager: InfoManager,
    *,
    owner_sender: str,
    tool_name: str,
    response_content: dict,
    suffix: str,
    timestamp: datetime,
) -> None:
    call_packet = InfoPacket(
        id=f"{tool_name}-call-{suffix}",
        sender_id=owner_sender,
        parent_id=None,
        chain_id=f"chain-{suffix}",
        content={"tool_name": tool_name, "arguments": {}},
        type=PacketType.CALL,
        timestamp=timestamp,
        _metadata={"requester": owner_sender, "tool_name": tool_name},
    )
    response_packet = call_packet.create_child(
        sender_id=f"{tool_name}_processor",
        content=response_content,
        packet_type=PacketType.RESPONSE,
        timestamp=timestamp + timedelta(milliseconds=1),
    )
    manager.save(call_packet)
    manager.save(response_packet)


def test_review_and_optimize_processors_capture_owner_governance_signals(tmp_path: Path) -> None:
    backend = AgentWorldBackend(AppConfig.from_data_dir(tmp_path / "agentworld-data"))
    try:
        project = backend.create_project(
            title="楚汉重构",
            genre="历史架空",
            premise="需要更稳定的世界观治理和跨频道协作。",
        )
        owner = backend.services.agent_registry_service.get_agent_by_name(project.project_id, "world_spirit_agent")
        assert owner is not None

        manager = InfoManager()
        review_processor = ReviewProjectAgentProcessor(services=backend.services, project_id=project.project_id)
        review_processor.add_plugin(MemoryPlugin(manager=manager, max_history=200))
        optimize_processor = OptimizeProjectAgentProcessor(services=backend.services, project_id=project.project_id)
        optimize_processor.add_plugin(MemoryPlugin(manager=manager, max_history=200))

        owner_sender = "world_spirit_agent_testsender"
        started_at = datetime(2026, 4, 1, 12, 0, 0)
        _save_tool_exchange(
            manager,
            owner_sender=owner_sender,
            tool_name="list_project_agents",
            response_content={"agents": []},
            suffix="01",
            timestamp=started_at,
        )
        _save_tool_exchange(
            manager,
            owner_sender=owner_sender,
            tool_name="ensure_specialist_agent",
            response_content={"created_agents": [{}], "invited_agents": [{}], "already_member_agents": []},
            suffix="02",
            timestamp=started_at + timedelta(seconds=1),
        )
        _save_tool_exchange(
            manager,
            owner_sender=owner_sender,
            tool_name="review_acceptance_result",
            response_content={"review_passed": False, "review_reason": "Still missing upstream canon support."},
            suffix="03",
            timestamp=started_at + timedelta(seconds=2),
        )
        _save_tool_exchange(
            manager,
            owner_sender=owner_sender,
            tool_name="advance_story_stage",
            response_content={"allowed": False, "from_stage": "stage1_world", "to_stage": "stage2_outline"},
            suffix="04",
            timestamp=started_at + timedelta(seconds=3),
        )

        backend.services.rollback_request_service.create_request(
            project_id=project.project_id,
            source_room_stage="stage2_outline",
            target_room_stage="stage1_world",
            severity="hard",
            reason="Outline work found a missing world rule.",
            expected_fix="Confirm the world rule before outline work continues.",
        )

        review_packet = InfoPacket(
            id="review-project-agent-test",
            sender_id="acceptance_reviewer_agent_testsender",
            parent_id=None,
            chain_id="chain-review",
            content={
                "arguments": {
                    "agent_id": owner.agent_id,
                    "score": 78,
                    "strengths": "Keeps canon boundaries visible.",
                    "weaknesses": "Does not always staff early enough.",
                    "recommendations": "Check available collaborators before answering multi-domain requests.",
                }
            },
            type=PacketType.CALL,
            timestamp=started_at + timedelta(seconds=5),
        )
        review_response = review_processor.core_process(review_packet)
        evaluation_payload = review_response.content["evaluation"]
        governance_signals = evaluation_payload["metadata"]["governance_signals"]

        assert governance_signals["tool_calls"]["list_project_agents"] == 1
        assert governance_signals["tool_calls"]["ensure_specialist_agent"] == 1
        assert governance_signals["tool_calls"]["create_project_agent"] == 0
        assert governance_signals["tool_calls"]["invite_agent_to_room"] == 0
        assert governance_signals["negative_outcomes"]["review_rejected"] == 1
        assert governance_signals["negative_outcomes"]["stage_advance_blocked"] == 1
        assert governance_signals["negative_outcomes"]["rollback_received_total"] == 1
        assert governance_signals["negative_outcomes"]["rollback_received_open"] == 1
        assert governance_signals["target_room_stages"] == ["stage1_world"]

        optimize_packet = InfoPacket(
            id="optimize-project-agent-test",
            sender_id="acceptance_reviewer_agent_testsender",
            parent_id=None,
            chain_id="chain-optimize",
            content={
                "arguments": {
                    "agent_id": owner.agent_id,
                    "extra_guidance": "Keep staffing decisions explicit in the room conversation.",
                }
            },
            type=PacketType.CALL,
            timestamp=started_at + timedelta(seconds=6),
        )
        optimize_response = optimize_processor.core_process(optimize_packet)
        optimized_agent = optimize_response.content["agent"]

        assert optimized_agent is not None
        assert optimized_agent["system_prompt"] is None
        assert optimized_agent["metadata"][PROMPT_PATCH_SOURCE_METADATA_KEY] == "agent_optimizer_agent"
        prompt_patch = optimized_agent["metadata"][PROMPT_PATCH_METADATA_KEY]
        assert "[Project Prompt Patch]" in prompt_patch
        assert "list_project_agents: 1" in prompt_patch
        assert "ensure_specialist_agent: 1" in prompt_patch
        assert "review rejections: 1" in prompt_patch
        assert "rollback requests received: 1" in prompt_patch

        refreshed_owner = backend.services.agent_registry_service.get_agent(owner.agent_id)
        assert refreshed_owner is not None
        resolved_prompt = resolve_agent_prompt(refreshed_owner)
        assert "approve_canon" in resolved_prompt
        assert "[Project Prompt Patch]" in resolved_prompt
        assert "Keep staffing decisions explicit in the room conversation." in resolved_prompt
    finally:
        backend.close()
