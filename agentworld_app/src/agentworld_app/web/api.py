from __future__ import annotations

import ast
import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from ..config import AppConfig
from .schemas import (
    AcceptanceReviewRequest,
    ActivateRoomRequest,
    AutoRunRequest,
    ChatRequest,
    ChannelPostPublishRequest,
    CloseChannelPostRequest,
    ChannelPostReviewRequest,
    CreateChannelPostObjectionRequest,
    CreateChannelPostRequest,
    CreateAcceptanceItemRequest,
    CreateAgentRequest,
    CreateProjectRequest,
    CreateRollbackRequest,
    CreateRoomRequest,
    InviteAgentRequest,
    OptimizeAgentRequest,
    RegenerateChatReplyRequest,
    RejectAcceptanceItemRequest,
    ReorderAcceptanceItemsRequest,
    ReorderRoomsRequest,
    RoomStageReviewRequest,
    ReviewPolicyRequest,
    ReviewAgentBasePromptProposalRequest,
    ReviewAgentExperiencePackProposalRequest,
    ResolveMaterialImpactRequest,
    ResolveRollbackRequest,
    TruncateChatHistoryRequest,
    UpdateAgentExperiencePacksRequest,
    UpdateAcceptanceItemRequest,
)
from .studio import AgentWorldStudio


def _static_dir() -> Path:
    return Path(__file__).resolve().parent / "static"


def create_app(config: AppConfig | None = None) -> FastAPI:
    app_config = config or AppConfig.from_data_dir(Path.cwd() / ".agentworld-data")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.studio = AgentWorldStudio(app_config)
        try:
            yield
        finally:
            app.state.studio.close()

    app = FastAPI(
        title="AgentWorld App",
        version="0.1.0",
        description="A novel creation experience built on top of AgentFlow SDK.",
        lifespan=lifespan,
    )

    static_dir = _static_dir()
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    def studio(request: Request) -> AgentWorldStudio:
        return request.app.state.studio

    def _parse_error_payload(value: object) -> dict | None:
        if isinstance(value, dict):
            return value
        if not isinstance(value, str):
            return None
        text = value.strip()
        if not text or not (text.startswith("{") and text.endswith("}")):
            return None
        try:
            parsed = ast.literal_eval(text)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
        return None

    def _error_response(status_code: int, exc: Exception) -> JSONResponse:
        payload = None
        if getattr(exc, "args", None):
            payload = _parse_error_payload(exc.args[0])
        if payload is None:
            payload = _parse_error_payload(str(exc))
        if payload is None:
            return JSONResponse(status_code=status_code, content={"detail": str(exc)})
        error_message = str(payload.get("error") or payload.get("message") or str(exc)).strip() or str(exc)
        response_payload = dict(payload)
        response_payload["detail"] = error_message
        response_payload.setdefault("error", error_message)
        response_payload.setdefault("message", error_message)
        return JSONResponse(status_code=status_code, content=response_payload)

    def stream_chat_job(request: Request, initial_job: dict) -> StreamingResponse:
        def to_sse(event: str, data: dict) -> str:
            return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

        def signature_for(event_payload: dict) -> str:
            preview = event_payload.get("preview") or {}
            return json.dumps(
                {
                    "status": event_payload.get("status"),
                    "error": event_payload.get("error"),
                    "conversation_len": len(preview.get("conversation", [])),
                    "activity_len": len(preview.get("activity", [])),
                    "stream_preview": preview.get("stream_preview", []),
                },
                ensure_ascii=False,
                sort_keys=True,
            )

        def build_terminal_error_payload(exc: Exception) -> dict:
            try:
                payload = studio(request).get_chat_job_stream_payload(initial_job["job_id"], include_snapshot=True)
            except Exception:
                payload = {
                    "job_id": initial_job.get("job_id"),
                    "project_id": initial_job.get("project_id"),
                    "chain_id": initial_job.get("chain_id"),
                    "status": "failed",
                    "error": str(exc),
                    "message": initial_job.get("payload", {}).get("message", ""),
                    "created_at": initial_job.get("created_at"),
                    "updated_at": initial_job.get("updated_at"),
                }
            payload["status"] = "failed"
            payload["error"] = str(exc) or payload.get("error") or "Streaming failed."
            return payload

        async def event_generator():
            try:
                yield to_sse(
                    "job",
                    studio(request).get_chat_job_stream_payload(initial_job["job_id"], include_snapshot=False),
                )
                last_signature = None
                while True:
                    job = studio(request).get_chat_job_stream_payload(initial_job["job_id"], include_snapshot=False)
                    signature = signature_for(job)
                    if signature != last_signature:
                        yield to_sse("update", job)
                        last_signature = signature

                    if job["status"] == "completed":
                        yield to_sse(
                            "complete",
                            studio(request).get_chat_job_stream_payload(initial_job["job_id"], include_snapshot=True),
                        )
                        break
                    if job["status"] == "failed":
                        yield to_sse(
                            "error",
                            studio(request).get_chat_job_stream_payload(initial_job["job_id"], include_snapshot=True),
                        )
                        break

                    await asyncio.sleep(0.35)
            except Exception as exc:
                yield to_sse("error", build_terminal_error_payload(exc))

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(static_dir / "index.html")

    @app.get("/api/health")
    async def health(request: Request) -> dict:
        return studio(request).get_status()

    @app.post("/api/runtime/reload")
    async def reload_runtime(request: Request) -> dict:
        return studio(request).reload_runtime()

    @app.get("/api/projects")
    async def list_projects(request: Request) -> dict:
        return {"projects": studio(request).list_projects()}

    @app.post("/api/projects")
    async def create_project(request: Request, payload: CreateProjectRequest) -> dict:
        snapshot = studio(request).create_project(
            title=payload.title,
            genre=payload.genre,
            premise=payload.premise,
        )
        return {"snapshot": snapshot}

    @app.delete("/api/projects/{project_id}")
    async def delete_project(request: Request, project_id: str) -> dict:
        try:
            return studio(request).delete_project(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/projects/{project_id}")
    async def get_project_snapshot(
        request: Request,
        project_id: str,
        room_stage: str | None = None,
        post_id: str | None = None,
    ) -> dict:
        try:
            snapshot = studio(request).get_snapshot(
                project_id,
                room_stage=room_stage,
                post_id=post_id,
                persist_active_room=room_stage is None and post_id is None,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"snapshot": snapshot}

    @app.get("/api/projects/{project_id}/agents")
    async def get_project_agents(request: Request, project_id: str) -> dict:
        try:
            agents = studio(request).list_project_agents(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"agents": agents}

    @app.get("/api/projects/{project_id}/agents/{agent_id}/evaluations")
    async def get_project_agent_evaluations(request: Request, project_id: str, agent_id: str) -> dict:
        try:
            evaluations = studio(request).list_agent_evaluations(project_id, agent_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"evaluations": evaluations}

    @app.post("/api/projects/{project_id}/agents/{agent_id}/optimize")
    async def optimize_project_agent(
        request: Request,
        project_id: str,
        agent_id: str,
        payload: OptimizeAgentRequest,
    ) -> dict:
        try:
            return studio(request).optimize_agent(project_id, agent_id, extra_guidance=payload.extra_guidance)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/runtime/experience-packs")
    async def list_runtime_experience_packs(request: Request) -> dict:
        return {"experience_packs": studio(request).list_experience_packs()}

    @app.post("/api/projects/{project_id}/agents/{agent_id}/experience-packs")
    async def update_project_agent_experience_packs(
        request: Request,
        project_id: str,
        agent_id: str,
        payload: UpdateAgentExperiencePacksRequest,
    ) -> dict:
        try:
            return studio(request).update_agent_experience_packs(
                project_id=project_id,
                agent_id=agent_id,
                pack_names=payload.pack_names,
                replace=payload.replace,
                source=payload.source,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/agents/{agent_id}/experience-pack-proposals/{proposal_id}/review")
    async def review_project_agent_experience_pack_proposal(
        request: Request,
        project_id: str,
        agent_id: str,
        proposal_id: str,
        payload: ReviewAgentExperiencePackProposalRequest,
    ) -> dict:
        try:
            return studio(request).review_agent_experience_pack_proposal(
                project_id=project_id,
                agent_id=agent_id,
                proposal_id=proposal_id,
                decision=payload.decision,
                pack_names=payload.pack_names,
                note=payload.note,
                source=payload.source,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/agents/{agent_id}/base-prompt-proposals/{proposal_id}/review")
    async def review_project_agent_base_prompt_proposal(
        request: Request,
        project_id: str,
        agent_id: str,
        proposal_id: str,
        payload: ReviewAgentBasePromptProposalRequest,
    ) -> dict:
        try:
            return studio(request).review_agent_base_prompt_proposal(
                project_id=project_id,
                agent_id=agent_id,
                proposal_id=proposal_id,
                decision=payload.decision,
                prompt_lines=payload.prompt_lines,
                note=payload.note,
                source=payload.source,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/agents")
    async def create_project_agent(request: Request, project_id: str, payload: CreateAgentRequest) -> dict:
        try:
            return studio(request).create_agent(
                project_id=project_id,
                name=payload.name,
                label=payload.label,
                description=payload.description,
                kind=payload.kind,
                system_prompt=payload.system_prompt,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/projects/{project_id}/rooms")
    async def get_project_rooms(request: Request, project_id: str) -> dict:
        try:
            rooms = studio(request).list_project_rooms(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"rooms": rooms}

    @app.post("/api/projects/{project_id}/rooms")
    async def create_project_room(request: Request, project_id: str, payload: CreateRoomRequest) -> dict:
        try:
            return studio(request).create_room(
                project_id=project_id,
                title=payload.title,
                description=payload.description,
                owner_agent_id=payload.owner_agent_id,
                stage=payload.stage,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/rooms/reorder")
    async def reorder_project_rooms(request: Request, project_id: str, payload: ReorderRoomsRequest) -> dict:
        try:
            return studio(request).reorder_rooms(project_id, payload.room_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/channel-posts")
    async def create_channel_post(request: Request, project_id: str, payload: CreateChannelPostRequest) -> dict:
        try:
            return studio(request).create_channel_post(
                project_id=project_id,
                room_stage=payload.room_stage,
                domain=payload.domain,
                title=payload.title,
                proposer_name=payload.proposer_name,
                motivation=payload.motivation,
                impact_scope=payload.impact_scope,
                alternatives=payload.alternatives,
                risks=payload.risks,
                existing_coverage=payload.existing_coverage,
                status=payload.status,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/channel-posts/{post_id}/review-request")
    async def request_channel_post_review(
        request: Request,
        project_id: str,
        post_id: str,
        payload: ChannelPostReviewRequest,
    ) -> dict:
        try:
            return studio(request).request_channel_post_review(
                project_id=project_id,
                post_id=post_id,
                note=payload.note,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/channel-posts/{post_id}/publish")
    async def publish_channel_post(
        request: Request,
        project_id: str,
        post_id: str,
        payload: ChannelPostPublishRequest,
    ) -> dict:
        try:
            return studio(request).publish_channel_post(
                project_id=project_id,
                post_id=post_id,
                material_title=payload.material_title,
                material_content=payload.material_content,
                impacts=[impact.model_dump() for impact in payload.impacts],
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/channel-posts/{post_id}/objections")
    async def create_channel_post_objection(
        request: Request,
        project_id: str,
        post_id: str,
        payload: CreateChannelPostObjectionRequest,
    ) -> dict:
        try:
            return studio(request).create_channel_post_objection(
                project_id=project_id,
                post_id=post_id,
                proposer_name=payload.proposer_name,
                motivation=payload.motivation,
                title=payload.title,
                impact_scope=payload.impact_scope,
                alternatives=payload.alternatives,
                risks=payload.risks,
                existing_coverage=payload.existing_coverage,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/channel-posts/{post_id}/close")
    async def close_channel_post(
        request: Request,
        project_id: str,
        post_id: str,
        payload: CloseChannelPostRequest,
    ) -> dict:
        try:
            return studio(request).close_channel_post(
                project_id=project_id,
                post_id=post_id,
                resolution_note=payload.resolution_note,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/public-materials/{material_id}/impacts/{impact_id}/resolve")
    async def resolve_material_impact(
        request: Request,
        project_id: str,
        material_id: str,
        impact_id: str,
        payload: ResolveMaterialImpactRequest,
    ) -> dict:
        try:
            return studio(request).resolve_material_impact(
                project_id=project_id,
                material_id=material_id,
                impact_id=impact_id,
                resolution_note=payload.resolution_note,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/projects/{project_id}/rollback-requests")
    async def list_rollback_requests(request: Request, project_id: str) -> dict:
        try:
            return studio(request).list_rollback_requests(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/rollback-requests")
    async def create_rollback_request(request: Request, project_id: str, payload: CreateRollbackRequest) -> dict:
        try:
            return studio(request).create_rollback_request(
                project_id=project_id,
                source_room_stage=payload.source_room_stage,
                target_room_stage=payload.target_room_stage,
                severity=payload.severity,
                reason=payload.reason,
                expected_fix=payload.expected_fix,
                source_acceptance_item_id=payload.source_acceptance_item_id,
                target_acceptance_item_id=payload.target_acceptance_item_id,
                source_chain_id=payload.source_chain_id,
                source_packet_id=payload.source_packet_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/rollback-requests/{rollback_id}/resolve")
    async def resolve_rollback_request(
        request: Request,
        project_id: str,
        rollback_id: str,
        payload: ResolveRollbackRequest,
    ) -> dict:
        try:
            return studio(request).resolve_rollback_request(
                project_id=project_id,
                rollback_id=rollback_id,
                resolution_note=payload.resolution_note,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/acceptance-items")
    async def create_acceptance_item(request: Request, project_id: str, payload: CreateAcceptanceItemRequest) -> dict:
        try:
            return studio(request).create_acceptance_item(
                project_id=project_id,
                room_stage=payload.room_stage,
                title=payload.title,
                supplemental_content=payload.supplemental_content,
                expected_result=payload.expected_result,
                discussion_direction=payload.discussion_direction,
                acceptance_criteria=payload.acceptance_criteria,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/acceptance-items/{item_id}/review-request", response_model=None)
    async def request_acceptance_item_review(
        request: Request,
        project_id: str,
        item_id: str,
        payload: AcceptanceReviewRequest,
    ) -> dict | JSONResponse:
        try:
            return studio(request).request_acceptance_review(
                project_id=project_id,
                item_id=item_id,
                note=payload.note,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except TimeoutError as exc:
            return _error_response(504, exc)
        except RuntimeError as exc:
            return _error_response(500, exc)

    @app.post("/api/projects/{project_id}/rooms/{room_stage}/review-request", response_model=None)
    async def request_room_stage_review(
        request: Request,
        project_id: str,
        room_stage: str,
        payload: RoomStageReviewRequest,
    ) -> dict | JSONResponse:
        try:
            return studio(request).request_room_stage_review(
                project_id=project_id,
                room_stage=room_stage,
                note=payload.note,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except TimeoutError as exc:
            return _error_response(504, exc)
        except RuntimeError as exc:
            return _error_response(500, exc)

    @app.post("/api/projects/{project_id}/review-policy")
    async def update_project_review_policy(
        request: Request,
        project_id: str,
        payload: ReviewPolicyRequest,
    ) -> dict:
        try:
            return studio(request).update_review_policy(
                project_id=project_id,
                granularity=payload.granularity,
                trigger=payload.trigger,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.patch("/api/projects/{project_id}/acceptance-items/{item_id}")
    async def update_acceptance_item(
        request: Request,
        project_id: str,
        item_id: str,
        payload: UpdateAcceptanceItemRequest,
    ) -> dict:
        try:
            return studio(request).update_acceptance_item(
                project_id=project_id,
                item_id=item_id,
                title=payload.title,
                supplemental_content=payload.supplemental_content,
                expected_result=payload.expected_result,
                discussion_direction=payload.discussion_direction,
                acceptance_criteria=payload.acceptance_criteria,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/acceptance-items/reorder")
    async def reorder_acceptance_items(
        request: Request,
        project_id: str,
        payload: ReorderAcceptanceItemsRequest,
    ) -> dict:
        try:
            return studio(request).reorder_acceptance_items(project_id, payload.room_stage, payload.item_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/acceptance-items/{item_id}/reopen")
    async def reopen_acceptance_item(request: Request, project_id: str, item_id: str) -> dict:
        try:
            return studio(request).reopen_acceptance_item(project_id, item_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/acceptance-items/{item_id}/reject")
    async def reject_acceptance_item(
        request: Request,
        project_id: str,
        item_id: str,
        payload: RejectAcceptanceItemRequest,
    ) -> dict:
        try:
            return studio(request).reject_acceptance_item(project_id, item_id, reason=payload.reason)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/acceptance-items/{item_id}/archive")
    async def archive_acceptance_item(request: Request, project_id: str, item_id: str) -> dict:
        try:
            return studio(request).archive_acceptance_item(project_id, item_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/acceptance-items/{item_id}/restore")
    async def restore_acceptance_item(request: Request, project_id: str, item_id: str) -> dict:
        try:
            return studio(request).restore_acceptance_item(project_id, item_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.delete("/api/projects/{project_id}/acceptance-items/{item_id}")
    async def delete_acceptance_item(request: Request, project_id: str, item_id: str) -> dict:
        try:
            return studio(request).delete_acceptance_item(project_id, item_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/activate-room")
    async def activate_room(request: Request, project_id: str, payload: ActivateRoomRequest) -> dict:
        try:
            return studio(request).activate_room(project_id, payload.stage)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/rooms/{stage}/invite")
    async def invite_agent_to_room(request: Request, project_id: str, stage: str, payload: InviteAgentRequest) -> dict:
        try:
            return studio(request).invite_agent_to_room(project_id, stage, payload.agent_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/projects/{project_id}/canon")
    async def get_project_canon(request: Request, project_id: str) -> dict:
        try:
            snapshot = studio(request).get_snapshot(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"canon_entries": snapshot["canon_entries"]}

    @app.post("/api/projects/{project_id}/canon/{canon_id}/cancel")
    async def cancel_project_canon(request: Request, project_id: str, canon_id: str) -> dict:
        try:
            return studio(request).cancel_canon_entry(project_id, canon_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/projects/{project_id}/artifacts/{artifact_id}/provenance")
    async def get_artifact_provenance(request: Request, project_id: str, artifact_id: str) -> dict:
        try:
            provenance = studio(request).get_artifact_provenance(project_id, artifact_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"provenance": provenance}

    @app.get("/api/projects/{project_id}/artifacts")
    async def get_project_artifacts(request: Request, project_id: str) -> dict:
        try:
            snapshot = studio(request).get_snapshot(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"artifacts": snapshot["artifacts"]}

    @app.get("/api/projects/{project_id}/chapters")
    async def get_project_chapters(request: Request, project_id: str) -> dict:
        try:
            chapters = studio(request).list_project_chapters(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"chapters": chapters}

    @app.get("/api/projects/{project_id}/characters")
    async def get_project_characters(request: Request, project_id: str) -> dict:
        try:
            characters = studio(request).list_project_characters(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"characters": characters}

    @app.get("/api/projects/{project_id}/foreshadows")
    async def get_project_foreshadows(request: Request, project_id: str) -> dict:
        try:
            foreshadows = studio(request).list_project_foreshadows(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"foreshadows": foreshadows}

    @app.get("/api/projects/{project_id}/story-review")
    async def review_project_story(request: Request, project_id: str) -> dict:
        try:
            return studio(request).review_story(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/next-chapter", response_model=None)
    async def generate_next_chapter(request: Request, project_id: str) -> dict | JSONResponse:
        try:
            return studio(request).generate_next_chapter(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except TimeoutError as exc:
            return _error_response(504, exc)
        except RuntimeError as exc:
            return _error_response(500, exc)

    @app.post("/api/projects/{project_id}/chapters/{chapter_id}/novelize", response_model=None)
    async def novelize_chapter(request: Request, project_id: str, chapter_id: str) -> dict | JSONResponse:
        try:
            return studio(request).novelize_chapter(project_id, chapter_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except TimeoutError as exc:
            return _error_response(504, exc)
        except RuntimeError as exc:
            return _error_response(500, exc)

    @app.post("/api/projects/{project_id}/auto-run", response_model=None)
    async def auto_run_project(request: Request, project_id: str, payload: AutoRunRequest) -> dict | JSONResponse:
        try:
            return studio(request).auto_run_project(
                project_id=project_id,
                max_steps=payload.max_steps,
                stop_stage=payload.stop_stage,
                timeout=payload.timeout or 120.0,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except TimeoutError as exc:
            return _error_response(504, exc)
        except RuntimeError as exc:
            return _error_response(500, exc)

    @app.post("/api/projects/{project_id}/auto-run-jobs")
    async def create_auto_run_job(request: Request, project_id: str, payload: AutoRunRequest) -> dict:
        try:
            return studio(request).create_auto_run_job(
                project_id=project_id,
                max_steps=payload.max_steps,
                stop_stage=payload.stop_stage,
                timeout=payload.timeout or 120.0,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/projects/{project_id}/auto-run-jobs")
    async def list_auto_run_jobs(request: Request, project_id: str) -> dict:
        try:
            return studio(request).list_auto_run_jobs(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/auto-run-jobs/{job_id}")
    async def get_auto_run_job(request: Request, job_id: str) -> dict:
        try:
            return studio(request).get_auto_run_job(job_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/auto-run-jobs/{job_id}/pause")
    async def pause_auto_run_job(request: Request, job_id: str) -> dict:
        try:
            return studio(request).pause_auto_run_job(job_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/projects/{project_id}/trace")
    async def get_project_trace(request: Request, project_id: str) -> dict:
        try:
            snapshot = studio(request).get_snapshot(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"trace": snapshot["trace"], "chain_id": snapshot["chain_id"]}

    @app.post("/api/projects/{project_id}/chat", response_model=None)
    async def chat(request: Request, project_id: str, payload: ChatRequest) -> dict | JSONResponse:
        try:
            result = studio(request).send_message(
                project_id=project_id,
                message=payload.message,
                chain_id=payload.chain_id,
                room_stage=payload.room_stage,
                post_id=payload.post_id,
                acceptance_item_id=payload.acceptance_item_id,
                timeout=payload.timeout or 60.0,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except TimeoutError as exc:
            return _error_response(504, exc)
        except RuntimeError as exc:
            return _error_response(500, exc)
        return result

    @app.post("/api/projects/{project_id}/chat-history/truncate")
    async def truncate_chat_history(
        request: Request,
        project_id: str,
        payload: TruncateChatHistoryRequest,
    ) -> dict:
        try:
            return studio(request).truncate_chat_history(
                project_id=project_id,
                packet_id=payload.packet_id,
                chain_id=payload.chain_id,
                room_stage=payload.room_stage,
                post_id=payload.post_id,
                inclusive=payload.inclusive,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/chat-regenerate", response_model=None)
    async def regenerate_chat_reply(
        request: Request,
        project_id: str,
        payload: RegenerateChatReplyRequest,
    ) -> dict | JSONResponse:
        try:
            return studio(request).regenerate_chat_reply(
                project_id=project_id,
                packet_id=payload.packet_id,
                chain_id=payload.chain_id,
                room_stage=payload.room_stage,
                post_id=payload.post_id,
                timeout=payload.timeout or 60.0,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except TimeoutError as exc:
            return _error_response(504, exc)
        except RuntimeError as exc:
            return _error_response(500, exc)

    @app.post("/api/projects/{project_id}/chat-jobs")
    async def create_chat_job(request: Request, project_id: str, payload: ChatRequest) -> dict:
        try:
            return studio(request).create_chat_job(
                project_id=project_id,
                message=payload.message,
                chain_id=payload.chain_id,
                room_stage=payload.room_stage,
                post_id=payload.post_id,
                acceptance_item_id=payload.acceptance_item_id,
                timeout=payload.timeout or 60.0,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/chat-stream")
    async def chat_stream(request: Request, project_id: str, payload: ChatRequest) -> StreamingResponse:
        try:
            initial_job = studio(request).create_chat_job(
                project_id=project_id,
                message=payload.message,
                chain_id=payload.chain_id,
                room_stage=payload.room_stage,
                post_id=payload.post_id,
                acceptance_item_id=payload.acceptance_item_id,
                timeout=payload.timeout or 60.0,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return stream_chat_job(request, initial_job)

    @app.post("/api/projects/{project_id}/chat-regenerate-stream")
    async def chat_regenerate_stream(
        request: Request,
        project_id: str,
        payload: RegenerateChatReplyRequest,
    ) -> StreamingResponse:
        try:
            initial_job = studio(request).create_regenerate_job(
                project_id=project_id,
                packet_id=payload.packet_id,
                chain_id=payload.chain_id,
                room_stage=payload.room_stage,
                post_id=payload.post_id,
                timeout=payload.timeout or 60.0,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return stream_chat_job(request, initial_job)

    @app.get("/api/chat-jobs/{job_id}")
    async def get_chat_job(request: Request, job_id: str) -> dict:
        try:
            return studio(request).get_chat_job(job_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return app
