from __future__ import annotations

from dataclasses import dataclass

from agentflow import BuiltinProcessorConfig, MemoryPlugin, Processor, Workspace, create_builtin_processor

from ..domain.models import NovelProject
from ..domain.services import ServiceContainer
from .agents import (
    AgentRuntimeConfig,
    build_acceptance_reviewer_agent,
    build_chapter_writer_agent,
    build_director_agent,
    build_outline_agent,
    build_registered_agent,
    build_user_proxy_agent,
    build_world_spirit_agent,
    owner_tool_permissions_for,
)
from .skills import runtime_skill_roots
from .product_processors import (
    AdvanceStoryStageProcessor,
    ApproveCanonProcessor,
    CompleteAcceptanceItemProcessor,
    ConcludeDiscussionProcessor,
    ConveneDiscussionProcessor,
    CreateRollbackRequestProcessor,
    CreateProjectAgentProcessor,
    EnsureSpecialistAgentProcessor,
    InviteAgentToRoomProcessor,
    InviteSpecialistProcessor,
    ListProjectAgentsProcessor,
    ListProjectRoomsProcessor,
    LoadLatestArtifactProcessor,
    OptimizeProjectAgentProcessor,
    PublishConsensusDocProcessor,
    PublishCanonProcessor,
    PublishForeshadowProcessor,
    QueryContentDocumentsProcessor,
    QueryCanonProcessor,
    QueryCharacterProfilesProcessor,
    QueryDiscussionProcessor,
    QueryForeshadowsProcessor,
    QueryRelatedContentProcessor,
    ReadContentDocumentProcessor,
    ReviewAcceptanceResultProcessor,
    ReviewRoomStageProcessor,
    ResolveForeshadowProcessor,
    ResolveRollbackRequestProcessor,
    ReviewProjectAgentProcessor,
    ReviewStoryStateProcessor,
    SaveAcceptanceResultProcessor,
    SaveArtifactProcessor,
    SaveEntityDocProcessor,
    SaveProductionDocProcessor,
    SaveStateSheetProcessor,
    SummarizeProjectStateProcessor,
    UpsertCharacterProfileProcessor,
)


class ResultSink(Processor):
    def __init__(self, name: str = "result_sink"):
        super().__init__(name)
        self.packets = []

    def core_process(self, packet):
        self.packets.append(packet)
        return packet


@dataclass
class NovelRuntime:
    project: NovelProject
    workspace: Workspace
    sink: ResultSink
    services: ServiceContainer
    provider: str
    model: str
    provider_source: str


def build_runtime(
    project: NovelProject,
    services: ServiceContainer,
    workspace_db_path: str = ":memory:",
    agent_runtime: AgentRuntimeConfig | None = None,
) -> NovelRuntime:
    if agent_runtime is None:
        raise ValueError("build_runtime requires a resolved live AgentRuntimeConfig.")

    workspace = Workspace(f"novel_{project.project_id}", db_path=workspace_db_path)
    workspace.add_plugin_to_all(MemoryPlugin(max_history=60))

    publish_canon = PublishCanonProcessor(services=services, project_id=project.project_id)
    query_canon = QueryCanonProcessor(services=services, project_id=project.project_id)
    approve_canon = ApproveCanonProcessor(services=services, project_id=project.project_id)
    save_artifact = SaveArtifactProcessor(services=services, project_id=project.project_id)
    save_entity_doc = SaveEntityDocProcessor(services=services, project_id=project.project_id)
    save_state_sheet = SaveStateSheetProcessor(services=services, project_id=project.project_id)
    save_production_doc = SaveProductionDocProcessor(services=services, project_id=project.project_id)
    publish_consensus_doc = PublishConsensusDocProcessor(services=services, project_id=project.project_id)
    save_acceptance_result = SaveAcceptanceResultProcessor(services=services, project_id=project.project_id)
    review_acceptance_result = ReviewAcceptanceResultProcessor(services=services, project_id=project.project_id)
    review_room_stage = ReviewRoomStageProcessor(services=services, project_id=project.project_id)
    complete_acceptance_item = CompleteAcceptanceItemProcessor(services=services, project_id=project.project_id)
    create_rollback_request = CreateRollbackRequestProcessor(services=services, project_id=project.project_id)
    resolve_rollback_request = ResolveRollbackRequestProcessor(services=services, project_id=project.project_id)
    load_latest_artifact = LoadLatestArtifactProcessor(services=services, project_id=project.project_id)
    query_content_documents = QueryContentDocumentsProcessor(services=services, project_id=project.project_id)
    read_content_document = ReadContentDocumentProcessor(services=services, project_id=project.project_id)
    query_related_content = QueryRelatedContentProcessor(services=services, project_id=project.project_id)
    summarize_project_state = SummarizeProjectStateProcessor(services=services, project_id=project.project_id)
    upsert_character_profile = UpsertCharacterProfileProcessor(services=services, project_id=project.project_id)
    query_character_profiles = QueryCharacterProfilesProcessor(services=services, project_id=project.project_id)
    publish_foreshadow = PublishForeshadowProcessor(services=services, project_id=project.project_id)
    query_foreshadows = QueryForeshadowsProcessor(services=services, project_id=project.project_id)
    resolve_foreshadow = ResolveForeshadowProcessor(services=services, project_id=project.project_id)
    list_project_agents = ListProjectAgentsProcessor(services=services, project_id=project.project_id)
    create_project_agent = CreateProjectAgentProcessor(services=services, project_id=project.project_id)
    ensure_specialist_agent = EnsureSpecialistAgentProcessor(services=services, project_id=project.project_id)
    review_project_agent = ReviewProjectAgentProcessor(services=services, project_id=project.project_id)
    optimize_project_agent = OptimizeProjectAgentProcessor(services=services, project_id=project.project_id)
    invite_agent_to_room = InviteAgentToRoomProcessor(services=services, project_id=project.project_id)
    list_project_rooms = ListProjectRoomsProcessor(services=services, project_id=project.project_id)
    review_story_state = ReviewStoryStateProcessor(services=services, project_id=project.project_id)
    advance_story_stage = AdvanceStoryStageProcessor(services=services, project_id=project.project_id)
    convene_discussion = ConveneDiscussionProcessor(services=services, project_id=project.project_id)
    invite_specialist = InviteSpecialistProcessor(services=services, project_id=project.project_id)
    conclude_discussion = ConcludeDiscussionProcessor(services=services, project_id=project.project_id)
    query_discussion = QueryDiscussionProcessor(services=services, project_id=project.project_id)
    query_history = create_builtin_processor(
        BuiltinProcessorConfig(kind="query_history"),
        workspace=workspace,
    )
    list_skills = create_builtin_processor(
        BuiltinProcessorConfig(kind="list_skills", config={"skill_roots": runtime_skill_roots()}),
        workspace=workspace,
    )
    read_skill = create_builtin_processor(
        BuiltinProcessorConfig(kind="read_skill", config={"skill_roots": runtime_skill_roots()}),
        workspace=workspace,
    )

    shared_processors = [
        publish_canon,
        query_canon,
        approve_canon,
        list_skills,
        read_skill,
        save_artifact,
        save_entity_doc,
        save_state_sheet,
        save_production_doc,
        publish_consensus_doc,
        save_acceptance_result,
        review_acceptance_result,
        review_room_stage,
        complete_acceptance_item,
        create_rollback_request,
        resolve_rollback_request,
        load_latest_artifact,
        query_content_documents,
        read_content_document,
        query_related_content,
        summarize_project_state,
        upsert_character_profile,
        query_character_profiles,
        publish_foreshadow,
        query_foreshadows,
        resolve_foreshadow,
        list_project_agents,
        create_project_agent,
        ensure_specialist_agent,
        review_project_agent,
        optimize_project_agent,
        invite_agent_to_room,
        list_project_rooms,
        review_story_state,
        advance_story_stage,
        convene_discussion,
        invite_specialist,
        conclude_discussion,
        query_discussion,
        query_history,
    ]

    world_spirit_agent = build_world_spirit_agent(agent_runtime)
    outline_agent = build_outline_agent(agent_runtime)
    director_agent = build_director_agent(agent_runtime)
    chapter_writer_agent = build_chapter_writer_agent(agent_runtime)
    user_proxy_agent = build_user_proxy_agent(agent_runtime)
    acceptance_reviewer_agent = build_acceptance_reviewer_agent(agent_runtime)

    sink = ResultSink()
    for agent in [world_spirit_agent, outline_agent, director_agent, chapter_writer_agent, user_proxy_agent, acceptance_reviewer_agent]:
        agent.to(sink)

    specialist_targets = [
        read_skill,
        query_content_documents,
        read_content_document,
        query_related_content,
        query_canon,
        load_latest_artifact,
        save_entity_doc,
        save_state_sheet,
        save_production_doc,
        publish_consensus_doc,
        save_artifact,
        save_acceptance_result,
        summarize_project_state,
        query_character_profiles,
        upsert_character_profile,
        query_foreshadows,
        resolve_foreshadow,
        review_story_state,
        query_discussion,
        query_history,
    ]
    owner_targets = specialist_targets + [
        list_skills,
        review_acceptance_result,
        complete_acceptance_item,
        create_rollback_request,
        resolve_rollback_request,
        publish_canon,
        approve_canon,
        publish_foreshadow,
        list_project_agents,
        create_project_agent,
        ensure_specialist_agent,
        review_project_agent,
        optimize_project_agent,
        invite_agent_to_room,
        list_project_rooms,
        advance_story_stage,
        convene_discussion,
        invite_specialist,
        conclude_discussion,
    ]
    owner_targets_by_name = {target.name: target for target in owner_targets}

    for target in specialist_targets:
        chapter_writer_agent.register_call_target(target)
        outline_agent.register_call_target(target)
        director_agent.register_call_target(target)
        user_proxy_agent.register_call_target(target)

    for tool_name in owner_tool_permissions_for("world_spirit_agent"):
        target = owner_targets_by_name.get(tool_name)
        if target is not None:
            world_spirit_agent.register_call_target(target)
    for tool_name in owner_tool_permissions_for("outline_agent"):
        target = owner_targets_by_name.get(tool_name)
        if target is not None:
            outline_agent.register_call_target(target)
    for tool_name in owner_tool_permissions_for("director_agent"):
        target = owner_targets_by_name.get(tool_name)
        if target is not None:
            director_agent.register_call_target(target)

    for target in [
        query_content_documents,
        read_content_document,
        query_related_content,
        query_canon,
        load_latest_artifact,
        summarize_project_state,
        query_character_profiles,
        query_foreshadows,
        query_history,
        review_acceptance_result,
        review_room_stage,
    ]:
        acceptance_reviewer_agent.register_call_target(target)

    world_spirit_agent.register_call_target(outline_agent)
    world_spirit_agent.register_call_target(director_agent)
    world_spirit_agent.register_call_target(acceptance_reviewer_agent)
    outline_agent.register_call_target(director_agent)
    outline_agent.register_call_target(acceptance_reviewer_agent)
    director_agent.register_call_target(chapter_writer_agent)
    director_agent.register_call_target(acceptance_reviewer_agent)

    builtin_agents = {
        "world_spirit_agent": world_spirit_agent,
        "outline_agent": outline_agent,
        "director_agent": director_agent,
        "chapter_writer_agent": chapter_writer_agent,
        "user_proxy_agent": user_proxy_agent,
        "acceptance_reviewer_agent": acceptance_reviewer_agent,
    }

    extra_agents = []
    for profile in services.agent_registry_service.list_project_agents(project.project_id):
        if profile.kind == "meta" or profile.name in builtin_agents:
            continue
        custom_agent = build_registered_agent(profile, agent_runtime)
        for target in specialist_targets:
            custom_agent.register_call_target(target)
        if profile.kind == "owner":
            for tool_name in owner_tool_permissions_for(profile.name):
                target = owner_targets_by_name.get(tool_name)
                if target is not None:
                    custom_agent.register_call_target(target)
            custom_agent.register_call_target(outline_agent)
            custom_agent.register_call_target(director_agent)
            custom_agent.register_call_target(chapter_writer_agent)
        custom_agent.to(sink)
        extra_agents.append(custom_agent)

    for extra_agent in extra_agents:
        world_spirit_agent.register_call_target(extra_agent)
        outline_agent.register_call_target(extra_agent)
        director_agent.register_call_target(extra_agent)

    # Register shared processors only after callback targets are wired so the
    # callback wrapper runs before memory persistence. This avoids saving both
    # the raw processor response and the callback-wrapped response.
    for processor in shared_processors:
        workspace.register(processor)

    workspace.register(world_spirit_agent)
    workspace.register(outline_agent)
    workspace.register(director_agent)
    workspace.register(chapter_writer_agent)
    workspace.register(user_proxy_agent)
    workspace.register(acceptance_reviewer_agent)
    for custom_agent in extra_agents:
        workspace.register(custom_agent)

    workspace.register(sink)

    return NovelRuntime(
        project=project,
        workspace=workspace,
        sink=sink,
        services=services,
        provider=agent_runtime.llm_config.provider,
        model=agent_runtime.llm_config.model,
        provider_source=agent_runtime.mode_source,
    )
