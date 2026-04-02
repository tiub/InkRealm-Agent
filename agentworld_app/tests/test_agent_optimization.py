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
from agentworld_app.domain.base_prompt_review import BASE_PROMPT_REVIEWS_METADATA_KEY
from agentworld_app.domain.experience_pack_review import EXPERIENCE_PACK_REVIEWS_METADATA_KEY
from agentworld_app.runtime.agents import resolve_agent_prompt
from agentworld_app.runtime.base_prompt_supplements import BASE_PROMPT_SUPPLEMENT_METADATA_KEY
from agentworld_app.runtime.optimizer_reports import OPTIMIZER_REPORT_METADATA_KEY, OPTIMIZER_REPORT_SOURCE_METADATA_KEY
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

        backend.services.agent_evaluation_service.review_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
            score=72,
            strengths="Still keeps canon boundaries visible.",
            weaknesses="Still delays collaboration on multi-domain requests.",
            recommendations="Check existing collaborators before answering alone and make staffing decisions explicit.",
            metadata={"governance_signals": governance_signals},
        )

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
        assert optimized_agent["metadata"][PROMPT_PATCH_SOURCE_METADATA_KEY] == "agent_optimizer_layer"
        assert optimized_agent["metadata"][OPTIMIZER_REPORT_SOURCE_METADATA_KEY] == "agent_optimizer_layer"
        prompt_patch = optimized_agent["metadata"][PROMPT_PATCH_METADATA_KEY]
        optimizer_report = optimized_agent["metadata"][OPTIMIZER_REPORT_METADATA_KEY]
        layer_proposals = optimizer_report["layer_proposals"]
        project_patch_proposal = next(item for item in layer_proposals if item["layer"] == "project_patch")
        code_proposal = next(item for item in layer_proposals if item["layer"] == "code")
        human_proposal = next(item for item in layer_proposals if item["layer"] == "human")
        assert "[Project Prompt Patch]" in prompt_patch
        assert "Active agent optimization rules:" in prompt_patch
        assert "Keep staffing decisions explicit in the room conversation." in prompt_patch
        assert optimizer_report["optimizer_type"] == "independent_rule_layer_v1"
        assert optimizer_report["low_score_summary"]["low_score_count"] == 2
        assert optimizer_report["low_score_summary"]["repeated_family_count"] >= 1
        assert optimizer_report["recommendations_by_target"]["code"]
        assert optimizer_report["recommendations_by_target"]["human"]
        assert optimizer_report["issue_families"][0]["repeat_count"] >= 2
        assert optimizer_report["execution_summary"]["executor_type"] == "selective_auto_apply_v1"
        assert optimizer_report["execution_summary"]["applied_layers"] == ["project_patch"]
        assert project_patch_proposal["status"] == "applied"
        assert code_proposal["status"] == "review_required"
        assert human_proposal["status"] == "review_required"

        refreshed_owner = backend.services.agent_registry_service.get_agent(owner.agent_id)
        assert refreshed_owner is not None
        resolved_prompt = resolve_agent_prompt(refreshed_owner)
        assert "approve_canon" in resolved_prompt
        assert "[Project Prompt Patch]" in resolved_prompt
        assert "Keep staffing decisions explicit in the room conversation." in resolved_prompt
    finally:
        backend.close()


def test_optimize_agent_routes_prompt_family_to_base_prompt_review(tmp_path: Path) -> None:
    backend = AgentWorldBackend(AppConfig.from_data_dir(tmp_path / "agentworld-data"))
    try:
        project = backend.create_project(
            title="Prompt Routing Check",
            genre="Test",
            premise="Verify that repeated prompt issues are routed to the base prompt review layer.",
        )
        owner = backend.services.agent_registry_service.get_agent_by_name(project.project_id, "world_spirit_agent")
        assert owner is not None

        backend.services.agent_evaluation_service.review_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
            score=74,
            strengths="Keeps the room active.",
            weaknesses="The current prompt still blurs role boundaries.",
            recommendations="Review the system prompt and tighten the stable instruction order.",
        )
        backend.services.agent_evaluation_service.review_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
            score=70,
            strengths="Still keeps the room active.",
            weaknesses="The prompt wording still lets the owner drift across role boundaries.",
            recommendations="Audit the base prompt instead of only appending more temporary instructions.",
        )

        optimized = backend.services.agent_evaluation_service.optimize_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
        )
        assert optimized is not None

        optimizer_report = optimized.metadata[OPTIMIZER_REPORT_METADATA_KEY]
        base_prompt_proposal = next(
            item for item in optimizer_report["layer_proposals"] if item["layer"] == "base_prompt_review"
        )
        assert base_prompt_proposal["status"] == "review_required"
        assert base_prompt_proposal["mode"] == "review_required"
        assert base_prompt_proposal["review_status"] == "pending_review"
        assert base_prompt_proposal["review_proposal_id"]
        assert base_prompt_proposal["candidate_prompt_lines"]
        staged_reviews = optimized.metadata[BASE_PROMPT_REVIEWS_METADATA_KEY]
        assert len(staged_reviews) == 1
        assert staged_reviews[0]["status"] == "pending_review"
        assert staged_reviews[0]["suggested_prompt_lines"]
        assert optimizer_report["execution_summary"]["applied_layers"] == ["project_patch"]
    finally:
        backend.close()


def test_base_prompt_review_apply_updates_agent_and_report(tmp_path: Path) -> None:
    backend = AgentWorldBackend(AppConfig.from_data_dir(tmp_path / "agentworld-data"))
    try:
        project = backend.create_project(
            title="Base Prompt Review",
            genre="Test",
            premise="Verify curator review can apply a base-prompt supplement.",
        )
        owner = backend.services.agent_registry_service.get_agent_by_name(project.project_id, "world_spirit_agent")
        assert owner is not None

        backend.services.agent_evaluation_service.review_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
            score=74,
            strengths="Keeps the room active.",
            weaknesses="The current prompt still blurs role boundaries.",
            recommendations="Review the system prompt and tighten the stable instruction order.",
        )
        backend.services.agent_evaluation_service.review_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
            score=70,
            strengths="Still keeps the room active.",
            weaknesses="The prompt wording still lets the owner drift across role boundaries.",
            recommendations="Audit the base prompt instead of only appending more temporary instructions.",
        )

        optimized = backend.services.agent_evaluation_service.optimize_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
        )
        assert optimized is not None
        proposal = optimized.metadata[BASE_PROMPT_REVIEWS_METADATA_KEY][0]

        reviewed = backend.services.agent_evaluation_service.review_base_prompt_proposal(
            project_id=project.project_id,
            agent_id=owner.agent_id,
            proposal_id=proposal["proposal_id"],
            decision="apply",
            prompt_lines=["Keep the stable role contract explicit before applying project-level adjustments."],
            note="Approved a stable base-layer reminder for prompt order.",
            source="base_prompt_curator",
        )
        assert reviewed is not None

        assert reviewed.metadata[BASE_PROMPT_SUPPLEMENT_METADATA_KEY]
        assert reviewed.metadata[BASE_PROMPT_REVIEWS_METADATA_KEY][0]["status"] == "applied"
        assert reviewed.metadata[BASE_PROMPT_REVIEWS_METADATA_KEY][0]["applied_prompt_lines"] == [
            "Keep the stable role contract explicit before applying project-level adjustments."
        ]
        optimizer_report = reviewed.metadata[OPTIMIZER_REPORT_METADATA_KEY]
        base_prompt_proposal = next(
            item for item in optimizer_report["layer_proposals"] if item["layer"] == "base_prompt_review"
        )
        assert base_prompt_proposal["status"] == "applied"
        assert base_prompt_proposal["review_status"] == "applied"
        assert "base_prompt_review" in optimizer_report["execution_summary"]["applied_layers"]
        assert "base_prompt_review" not in optimizer_report["execution_summary"]["review_required_layers"]
        resolved_prompt = resolve_agent_prompt(reviewed)
        assert "[Base Prompt Supplement]" in resolved_prompt
        assert "Keep the stable role contract explicit before applying project-level adjustments." in resolved_prompt
    finally:
        backend.close()


def test_optimize_agent_routes_knowledge_family_to_experience_pack(tmp_path: Path) -> None:
    backend = AgentWorldBackend(AppConfig.from_data_dir(tmp_path / "agentworld-data"))
    try:
        project = backend.create_project(
            title="Knowledge Routing Check",
            genre="Test",
            premise="Verify that repeated methodology gaps are routed to the experience-pack layer.",
        )
        owner = backend.services.agent_registry_service.get_agent_by_name(project.project_id, "world_spirit_agent")
        assert owner is not None

        backend.services.agent_evaluation_service.review_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
            score=73,
            strengths="Keeps the room aligned.",
            weaknesses="Still lacks a clear methodology checklist for these tasks.",
            recommendations="Add reusable knowledge and checklist guidance before the next run.",
        )
        backend.services.agent_evaluation_service.review_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
            score=69,
            strengths="Still keeps the room aligned.",
            weaknesses="The task still misses reusable experience and method prompts.",
            recommendations="Extract the repeated heuristic into a durable knowledge pack instead of another one-off note.",
        )

        optimized = backend.services.agent_evaluation_service.optimize_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
        )
        assert optimized is not None

        optimizer_report = optimized.metadata[OPTIMIZER_REPORT_METADATA_KEY]
        experience_proposal = next(
            item for item in optimizer_report["layer_proposals"] if item["layer"] == "experience_pack"
        )
        assert experience_proposal["status"] == "review_required"
        assert experience_proposal["mode"] == "review_required"
        assert experience_proposal["review_status"] == "pending_review"
        assert experience_proposal["review_proposal_id"]
        assert "structured_methodology_checklist" in experience_proposal["suggested_pack_names"]
        staged_reviews = optimized.metadata[EXPERIENCE_PACK_REVIEWS_METADATA_KEY]
        assert len(staged_reviews) == 1
        assert staged_reviews[0]["status"] == "pending_review"
        assert staged_reviews[0]["suggested_pack_names"] == ["structured_methodology_checklist"]
        assert optimizer_report["execution_summary"]["applied_layers"] == ["project_patch"]
    finally:
        backend.close()


def test_experience_pack_review_apply_updates_agent_and_report(tmp_path: Path) -> None:
    backend = AgentWorldBackend(AppConfig.from_data_dir(tmp_path / "agentworld-data"))
    try:
        project = backend.create_project(
            title="Experience Pack Review",
            genre="Test",
            premise="Verify curator review can apply a suggested experience pack.",
        )
        owner = backend.services.agent_registry_service.get_agent_by_name(project.project_id, "world_spirit_agent")
        assert owner is not None

        backend.services.agent_evaluation_service.review_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
            score=73,
            strengths="Keeps the room aligned.",
            weaknesses="Still lacks a clear methodology checklist for these tasks.",
            recommendations="Add reusable knowledge and checklist guidance before the next run.",
        )
        backend.services.agent_evaluation_service.review_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
            score=69,
            strengths="Still keeps the room aligned.",
            weaknesses="The task still misses reusable experience and method prompts.",
            recommendations="Extract the repeated heuristic into a durable knowledge pack instead of another one-off note.",
        )

        optimized = backend.services.agent_evaluation_service.optimize_agent(
            project_id=project.project_id,
            agent_id=owner.agent_id,
        )
        assert optimized is not None
        proposal = optimized.metadata[EXPERIENCE_PACK_REVIEWS_METADATA_KEY][0]

        reviewed = backend.services.agent_evaluation_service.review_experience_pack_proposal(
            project_id=project.project_id,
            agent_id=owner.agent_id,
            proposal_id=proposal["proposal_id"],
            decision="apply",
            pack_names=["structured_methodology_checklist"],
            note="Approved the suggested reusable checklist.",
            source="experience_pack_curator",
        )
        assert reviewed is not None

        assert reviewed.metadata["experience_pack_refs"] == ["structured_methodology_checklist"]
        assert reviewed.metadata["experience_pack_source"] == "experience_pack_curator"
        assert reviewed.metadata[EXPERIENCE_PACK_REVIEWS_METADATA_KEY][0]["status"] == "applied"
        assert reviewed.metadata[EXPERIENCE_PACK_REVIEWS_METADATA_KEY][0]["applied_pack_names"] == [
            "structured_methodology_checklist"
        ]
        optimizer_report = reviewed.metadata[OPTIMIZER_REPORT_METADATA_KEY]
        experience_proposal = next(
            item for item in optimizer_report["layer_proposals"] if item["layer"] == "experience_pack"
        )
        assert experience_proposal["status"] == "applied"
        assert experience_proposal["review_status"] == "applied"
        assert "experience_pack" in optimizer_report["execution_summary"]["applied_layers"]
        assert "experience_pack" not in optimizer_report["execution_summary"]["review_required_layers"]
        resolved_prompt = resolve_agent_prompt(reviewed)
        assert "Structured Methodology Checklist" in resolved_prompt
    finally:
        backend.close()
