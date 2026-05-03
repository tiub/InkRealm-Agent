from __future__ import annotations

from pydantic import BaseModel, Field


class CreateProjectRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    genre: str = Field(min_length=1, max_length=80)
    premise: str = Field(min_length=1, max_length=2000)


class CreateRoomRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    owner_agent_id: str | None = Field(default=None, max_length=120)
    stage: str | None = Field(default=None, max_length=120)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    chain_id: str | None = None
    room_stage: str | None = Field(default=None, max_length=120)
    post_id: str | None = Field(default=None, max_length=120)
    acceptance_item_id: str | None = Field(default=None, max_length=120)
    timeout: float | None = Field(default=None, ge=1.0, le=300.0)


class TruncateChatHistoryRequest(BaseModel):
    packet_id: str = Field(min_length=1, max_length=160)
    chain_id: str | None = Field(default=None, max_length=160)
    room_stage: str | None = Field(default=None, max_length=120)
    post_id: str | None = Field(default=None, max_length=120)
    inclusive: bool = False


class RegenerateChatReplyRequest(BaseModel):
    packet_id: str = Field(min_length=1, max_length=160)
    chain_id: str | None = Field(default=None, max_length=160)
    room_stage: str | None = Field(default=None, max_length=120)
    post_id: str | None = Field(default=None, max_length=120)
    timeout: float | None = Field(default=None, ge=1.0, le=300.0)

class InviteAgentRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=120)


class CreateAgentRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    label: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=1000)
    kind: str = Field(default="specialist", pattern="^(owner|specialist)$")
    system_prompt: str | None = Field(default=None, max_length=8000)


class ActivateRoomRequest(BaseModel):
    stage: str = Field(min_length=1, max_length=120)


class OptimizeAgentRequest(BaseModel):
    extra_guidance: str = Field(default="", max_length=4000)


class UpdateAgentExperiencePacksRequest(BaseModel):
    pack_names: list[str] = Field(default_factory=list)
    replace: bool = False
    source: str = Field(default="manual_curator", max_length=120)


class ReviewAgentExperiencePackProposalRequest(BaseModel):
    decision: str = Field(pattern="^(apply|reject)$")
    pack_names: list[str] = Field(default_factory=list)
    note: str = Field(default="", max_length=4000)
    source: str = Field(default="manual_curator", max_length=120)


class ReviewAgentBasePromptProposalRequest(BaseModel):
    decision: str = Field(pattern="^(apply|reject)$")
    prompt_lines: list[str] = Field(default_factory=list)
    note: str = Field(default="", max_length=4000)
    source: str = Field(default="manual_curator", max_length=120)


class AutoRunRequest(BaseModel):
    max_steps: int = Field(default=4, ge=1, le=12)
    stop_stage: str = Field(default="draft_available", max_length=120)
    timeout: float | None = Field(default=None, ge=5.0, le=300.0)


class CreateAcceptanceItemRequest(BaseModel):
    room_stage: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=200)
    supplemental_content: str = Field(default="", max_length=4000)
    expected_result: str = Field(default="", max_length=4000)
    discussion_direction: str = Field(default="", max_length=4000)
    acceptance_criteria: list[str] = Field(default_factory=list)


class UpdateAcceptanceItemRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    supplemental_content: str | None = Field(default=None, max_length=4000)
    expected_result: str | None = Field(default=None, max_length=4000)
    discussion_direction: str | None = Field(default=None, max_length=4000)
    acceptance_criteria: list[str] | None = Field(default=None)


class AcceptanceReviewRequest(BaseModel):
    note: str = Field(default="", max_length=4000)


class RoomStageReviewRequest(BaseModel):
    note: str = Field(default="", max_length=4000)


class ReviewPolicyRequest(BaseModel):
    granularity: str = Field(default="per_item", pattern="^(per_item|per_room)$")
    trigger: str = Field(default="manual", pattern="^(manual|auto)$")


class ReorderAcceptanceItemsRequest(BaseModel):
    room_stage: str = Field(min_length=1, max_length=120)
    item_ids: list[str] = Field(default_factory=list)


class ReorderRoomsRequest(BaseModel):
    room_ids: list[str] = Field(default_factory=list)


class RejectAcceptanceItemRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=4000)


class CreateRollbackRequest(BaseModel):
    source_room_stage: str = Field(min_length=1, max_length=120)
    target_room_stage: str = Field(min_length=1, max_length=120)
    severity: str = Field(pattern="^(soft|hard)$")
    reason: str = Field(min_length=1, max_length=4000)
    expected_fix: str = Field(default="", max_length=4000)
    source_acceptance_item_id: str | None = Field(default=None, max_length=120)
    target_acceptance_item_id: str | None = Field(default=None, max_length=120)
    source_chain_id: str | None = Field(default=None, max_length=120)
    source_packet_id: str | None = Field(default=None, max_length=120)


class ResolveRollbackRequest(BaseModel):
    resolution_note: str = Field(default="", max_length=4000)


class CreateChannelPostRequest(BaseModel):
    room_stage: str = Field(min_length=1, max_length=120)
    domain: str = Field(
        pattern="^(world_rule|character|main_plot|chapter|foreshadow|constraint_message)$"
    )
    title: str = Field(min_length=1, max_length=200)
    proposer_name: str = Field(default="user", max_length=120)
    motivation: str = Field(default="", max_length=4000)
    impact_scope: str = Field(default="", max_length=4000)
    alternatives: str = Field(default="", max_length=4000)
    risks: str = Field(default="", max_length=4000)
    existing_coverage: str = Field(default="", max_length=4000)
    status: str = Field(default="proposed", pattern="^(proposed|discussing)$")


class ChannelPostReviewRequest(BaseModel):
    note: str = Field(default="", max_length=4000)


class MaterialImpactInput(BaseModel):
    target_type: str = Field(pattern="^(canon|artifact|chapter|channel_post)$")
    target_id: str = Field(min_length=1, max_length=120)
    impact_action: str = Field(pattern="^(review_needed|rewrite_target|add_rationale_patch)$")
    note: str = Field(default="", max_length=4000)


class ChannelPostPublishRequest(BaseModel):
    material_title: str = Field(min_length=1, max_length=200)
    material_content: str = Field(min_length=1, max_length=12000)
    impacts: list[MaterialImpactInput] = Field(default_factory=list)


class CreateChannelPostObjectionRequest(BaseModel):
    proposer_name: str = Field(default="user", max_length=120)
    motivation: str = Field(min_length=1, max_length=4000)
    title: str | None = Field(default=None, max_length=200)
    impact_scope: str = Field(default="", max_length=4000)
    alternatives: str = Field(default="", max_length=4000)
    risks: str = Field(default="", max_length=4000)
    existing_coverage: str = Field(default="", max_length=4000)


class CloseChannelPostRequest(BaseModel):
    resolution_note: str = Field(default="", max_length=4000)


class ResolveMaterialImpactRequest(BaseModel):
    resolution_note: str = Field(default="", max_length=4000)
