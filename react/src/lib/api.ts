import type {
  AgentExperiencePack,
  AutoRunResponse,
  AutoRunJobResponse,
  ChatInput,
  ChatJobResponse,
  CloseChannelPostInput,
  CreateChannelPostInput,
  CreateChannelPostObjectionInput,
  CreateAcceptanceItemInput,
  CreateAgentInput,
  CreateProjectInput,
  CreateRoomInput,
  HealthStatus,
  NovelProject,
  PublishChannelPostInput,
  ProjectSnapshot,
  RegenerateChatReplyInput,
  ReviewPolicy,
  StoryReviewResponse,
  TruncateChatHistoryInput,
  UpdateAcceptanceItemInput,
} from "./types";

type StreamHandlers = {
  onJob?: (payload: ChatJobResponse) => void;
  onUpdate?: (payload: ChatJobResponse) => void;
  onComplete?: (payload: ChatJobResponse) => void;
  onError?: (payload: ChatJobResponse) => void;
};

async function parseError(response: Response): Promise<string> {
  try {
    const payload = await response.json();
    if (typeof payload?.detail === "string") {
      return payload.detail;
    }
    if (typeof payload?.error === "string") {
      return payload.error;
    }
  } catch {
    // Ignore JSON parsing failures and fall back to status text.
  }
  return `${response.status} ${response.statusText}`.trim();
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }

  return response.json() as Promise<T>;
}

export function listProjects(): Promise<{ projects: NovelProject[] }> {
  return request<{ projects: NovelProject[] }>("/api/projects");
}

export function fetchHealth(): Promise<HealthStatus> {
  return request<HealthStatus>("/api/health");
}

export async function createProject(input: CreateProjectInput): Promise<ProjectSnapshot> {
  const response = await request<{ snapshot: ProjectSnapshot }>("/api/projects", {
    method: "POST",
    body: JSON.stringify(input),
  });
  return response.snapshot;
}

export async function deleteProject(projectId: string): Promise<{ project_id: string; title: string; deleted: boolean }> {
  return request<{ project_id: string; title: string; deleted: boolean }>(`/api/projects/${projectId}`, {
    method: "DELETE",
  });
}

export async function fetchProjectSnapshot(
  projectId: string,
  roomStage?: string | null,
  postId?: string | null
): Promise<ProjectSnapshot> {
  const params = new URLSearchParams();
  if (roomStage) {
    params.set("room_stage", roomStage);
  }
  if (postId) {
    params.set("post_id", postId);
  }
  const query = params.size ? `?${params.toString()}` : "";
  const response = await request<{ snapshot: ProjectSnapshot }>(`/api/projects/${projectId}${query}`);
  return response.snapshot;
}

export async function reloadRuntime(): Promise<HealthStatus> {
  return request<HealthStatus>("/api/runtime/reload", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export async function listExperiencePacks(): Promise<AgentExperiencePack[]> {
  const response = await request<{ experience_packs: AgentExperiencePack[] }>("/api/runtime/experience-packs");
  return response.experience_packs;
}

export async function activateRoom(projectId: string, stage: string): Promise<ProjectSnapshot> {
  const response = await request<{ stage: string; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/activate-room`,
    {
      method: "POST",
      body: JSON.stringify({ stage }),
    }
  );
  return response.snapshot;
}

export async function createRoom(projectId: string, input: CreateRoomInput): Promise<ProjectSnapshot> {
  const response = await request<{ room: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/rooms`,
    {
      method: "POST",
      body: JSON.stringify(input),
    }
  );
  return response.snapshot;
}

export async function reorderRooms(projectId: string, roomIds: string[]): Promise<ProjectSnapshot> {
  const response = await request<{ rooms: unknown[]; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/rooms/reorder`,
    {
      method: "POST",
      body: JSON.stringify({ room_ids: roomIds }),
    }
  );
  return response.snapshot;
}

export async function createAgent(projectId: string, input: CreateAgentInput): Promise<ProjectSnapshot> {
  const response = await request<{ agent: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/agents`,
    {
      method: "POST",
      body: JSON.stringify(input),
    }
  );
  return response.snapshot;
}

export async function createChannelPost(projectId: string, input: CreateChannelPostInput): Promise<ProjectSnapshot> {
  const response = await request<{ post: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/channel-posts`,
    {
      method: "POST",
      body: JSON.stringify({
        room_stage: input.room_stage,
        domain: input.domain,
        title: input.title,
        proposer_name: input.proposer_name ?? "user",
        motivation: input.motivation ?? "",
        impact_scope: input.impact_scope ?? "",
        alternatives: input.alternatives ?? "",
        risks: input.risks ?? "",
        existing_coverage: input.existing_coverage ?? "",
        status: input.status ?? "proposed",
      }),
    }
  );
  return response.snapshot;
}

export async function requestChannelPostReview(projectId: string, postId: string, note = ""): Promise<ProjectSnapshot> {
  const response = await request<{ post: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/channel-posts/${postId}/review-request`,
    {
      method: "POST",
      body: JSON.stringify({ note }),
    }
  );
  return response.snapshot;
}

export async function publishChannelPost(
  projectId: string,
  postId: string,
  input: PublishChannelPostInput
): Promise<ProjectSnapshot> {
  const response = await request<{ post: unknown; material: unknown; revision: unknown; impacts: unknown[]; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/channel-posts/${postId}/publish`,
    {
      method: "POST",
      body: JSON.stringify({
        material_title: input.material_title,
        material_content: input.material_content,
        impacts: input.impacts ?? [],
      }),
    }
  );
  return response.snapshot;
}

export async function createChannelPostObjection(
  projectId: string,
  postId: string,
  input: CreateChannelPostObjectionInput
): Promise<ProjectSnapshot> {
  const response = await request<{ post: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/channel-posts/${postId}/objections`,
    {
      method: "POST",
      body: JSON.stringify({
        proposer_name: input.proposer_name ?? "user",
        motivation: input.motivation,
        title: input.title ?? null,
        impact_scope: input.impact_scope ?? "",
        alternatives: input.alternatives ?? "",
        risks: input.risks ?? "",
        existing_coverage: input.existing_coverage ?? "",
      }),
    }
  );
  return response.snapshot;
}

export async function closeChannelPost(
  projectId: string,
  postId: string,
  input?: CloseChannelPostInput
): Promise<ProjectSnapshot> {
  const response = await request<{ post: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/channel-posts/${postId}/close`,
    {
      method: "POST",
      body: JSON.stringify({
        resolution_note: input?.resolution_note ?? "",
      }),
    }
  );
  return response.snapshot;
}

export async function truncateChatHistory(
  projectId: string,
  input: TruncateChatHistoryInput
): Promise<{
  project_id: string;
  chain_id: string;
  post_id?: string | null;
  packet_id: string;
  deleted_packet_count: number;
  snapshot: ProjectSnapshot;
}> {
  return request<{
    project_id: string;
    chain_id: string;
    post_id?: string | null;
    packet_id: string;
    deleted_packet_count: number;
    snapshot: ProjectSnapshot;
  }>(`/api/projects/${projectId}/chat-history/truncate`, {
    method: "POST",
    body: JSON.stringify({
      packet_id: input.packet_id,
      chain_id: input.chain_id ?? null,
      room_stage: input.room_stage ?? null,
      post_id: input.post_id ?? null,
      inclusive: input.inclusive ?? false,
    }),
  });
}

export async function regenerateChatReply(
  projectId: string,
  input: RegenerateChatReplyInput
): Promise<{
  project_id: string;
  chain_id: string;
  post_id?: string | null;
  acceptance_item_id?: string | null;
  regenerated_from_packet_id: string;
  reply: string;
  snapshot: ProjectSnapshot;
}> {
  return request<{
    project_id: string;
    chain_id: string;
    post_id?: string | null;
    acceptance_item_id?: string | null;
    regenerated_from_packet_id: string;
    reply: string;
    snapshot: ProjectSnapshot;
  }>(`/api/projects/${projectId}/chat-regenerate`, {
    method: "POST",
    body: JSON.stringify({
      packet_id: input.packet_id,
      chain_id: input.chain_id ?? null,
      room_stage: input.room_stage ?? null,
      post_id: input.post_id ?? null,
      timeout: input.timeout ?? null,
    }),
  });
}

export async function resolveMaterialImpact(
  projectId: string,
  materialId: string,
  impactId: string,
  resolutionNote = ""
): Promise<ProjectSnapshot> {
  const response = await request<{ impact: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/public-materials/${materialId}/impacts/${impactId}/resolve`,
    {
      method: "POST",
      body: JSON.stringify({ resolution_note: resolutionNote }),
    }
  );
  return response.snapshot;
}

export async function updateAgentExperiencePacks(
  projectId: string,
  agentId: string,
  input: {
    packNames: string[];
    replace?: boolean;
    source?: string;
  }
): Promise<ProjectSnapshot> {
  const response = await request<{ agent: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/agents/${agentId}/experience-packs`,
    {
      method: "POST",
      body: JSON.stringify({
        pack_names: input.packNames,
        replace: input.replace ?? true,
        source: input.source ?? "manual_curator",
      }),
    }
  );
  return response.snapshot;
}

export async function reviewAgentExperiencePackProposal(
  projectId: string,
  agentId: string,
  proposalId: string,
  input: {
    decision: "apply" | "reject";
    packNames?: string[];
    note?: string;
    source?: string;
  }
): Promise<ProjectSnapshot> {
  const response = await request<{ agent: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/agents/${agentId}/experience-pack-proposals/${proposalId}/review`,
    {
      method: "POST",
      body: JSON.stringify({
        decision: input.decision,
        pack_names: input.packNames ?? [],
        note: input.note ?? "",
        source: input.source ?? "manual_curator",
      }),
    }
  );
  return response.snapshot;
}

export async function reviewAgentBasePromptProposal(
  projectId: string,
  agentId: string,
  proposalId: string,
  input: {
    decision: "apply" | "reject";
    promptLines?: string[];
    note?: string;
    source?: string;
  }
): Promise<ProjectSnapshot> {
  const response = await request<{ agent: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/agents/${agentId}/base-prompt-proposals/${proposalId}/review`,
    {
      method: "POST",
      body: JSON.stringify({
        decision: input.decision,
        prompt_lines: input.promptLines ?? [],
        note: input.note ?? "",
        source: input.source ?? "manual_curator",
      }),
    }
  );
  return response.snapshot;
}

export async function createAcceptanceItem(projectId: string, input: CreateAcceptanceItemInput): Promise<ProjectSnapshot> {
  const response = await request<{ item: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/acceptance-items`,
    {
      method: "POST",
      body: JSON.stringify(input),
    }
  );
  return response.snapshot;
}

export async function updateAcceptanceItem(
  projectId: string,
  itemId: string,
  input: UpdateAcceptanceItemInput
): Promise<ProjectSnapshot> {
  const response = await request<{ item: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/acceptance-items/${itemId}`,
    {
      method: "PATCH",
      body: JSON.stringify(input),
    }
  );
  return response.snapshot;
}

export async function requestAcceptanceReview(
  projectId: string,
  itemId: string,
  note = ""
): Promise<ProjectSnapshot> {
  const response = await request<{ item: unknown; reply: string; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/acceptance-items/${itemId}/review-request`,
    {
      method: "POST",
      body: JSON.stringify({ note }),
    }
  );
  return response.snapshot;
}

export async function requestRoomStageReview(
  projectId: string,
  roomStage: string,
  note = ""
): Promise<ProjectSnapshot> {
  const response = await request<{ room_stage: string; reply: string; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/rooms/${roomStage}/review-request`,
    {
      method: "POST",
      body: JSON.stringify({ note }),
    }
  );
  return response.snapshot;
}

export async function updateReviewPolicy(
  projectId: string,
  input: {
    granularity?: ReviewPolicy["granularity"];
    trigger?: ReviewPolicy["trigger"];
  }
): Promise<ProjectSnapshot> {
  const response = await request<{ review_policy: ReviewPolicy; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/review-policy`,
    {
      method: "POST",
      body: JSON.stringify({
        granularity: input.granularity ?? "per_item",
        trigger: input.trigger ?? "manual",
      }),
    }
  );
  return response.snapshot;
}

export async function reorderAcceptanceItems(
  projectId: string,
  roomStage: string,
  itemIds: string[]
): Promise<ProjectSnapshot> {
  const response = await request<{ items: unknown[]; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/acceptance-items/reorder`,
    {
      method: "POST",
      body: JSON.stringify({ room_stage: roomStage, item_ids: itemIds }),
    }
  );
  return response.snapshot;
}

export async function reopenAcceptanceItem(projectId: string, itemId: string): Promise<ProjectSnapshot> {
  const response = await request<{ item: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/acceptance-items/${itemId}/reopen`,
    {
      method: "POST",
      body: JSON.stringify({}),
    }
  );
  return response.snapshot;
}

export async function archiveAcceptanceItem(projectId: string, itemId: string): Promise<ProjectSnapshot> {
  const response = await request<{ item: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/acceptance-items/${itemId}/archive`,
    {
      method: "POST",
      body: JSON.stringify({}),
    }
  );
  return response.snapshot;
}

export async function restoreAcceptanceItem(projectId: string, itemId: string): Promise<ProjectSnapshot> {
  const response = await request<{ item: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/acceptance-items/${itemId}/restore`,
    {
      method: "POST",
      body: JSON.stringify({}),
    }
  );
  return response.snapshot;
}

export async function deleteAcceptanceItem(projectId: string, itemId: string): Promise<ProjectSnapshot> {
  const response = await request<{ deleted: boolean; item_id: string; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/acceptance-items/${itemId}`,
    {
      method: "DELETE",
    }
  );
  return response.snapshot;
}

export async function inviteAgentToRoom(projectId: string, stage: string, agentId: string): Promise<ProjectSnapshot> {
  const response = await request<{ agent: unknown; stage: string; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/rooms/${stage}/invite`,
    {
      method: "POST",
      body: JSON.stringify({ agent_id: agentId }),
    }
  );
  return response.snapshot;
}

export async function cancelCanonEntry(projectId: string, canonId: string): Promise<ProjectSnapshot> {
  const response = await request<{ canon_entry: unknown; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/canon/${canonId}/cancel`,
    {
      method: "POST",
      body: JSON.stringify({}),
    }
  );
  return response.snapshot;
}

export async function reviewStory(projectId: string): Promise<StoryReviewResponse> {
  return request<StoryReviewResponse>(`/api/projects/${projectId}/story-review`);
}

export async function generateNextChapter(projectId: string): Promise<ProjectSnapshot> {
  const response = await request<{ snapshot: ProjectSnapshot } | { project_id: string; chain_id: string; reply: string; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/next-chapter`,
    {
      method: "POST",
    }
  );
  return response.snapshot;
}

export async function novelizeChapter(projectId: string, chapterId: string): Promise<ProjectSnapshot> {
  const response = await request<{ snapshot: ProjectSnapshot } | { project_id: string; chain_id: string; reply: string; snapshot: ProjectSnapshot }>(
    `/api/projects/${projectId}/chapters/${chapterId}/novelize`,
    {
      method: "POST",
    }
  );
  return response.snapshot;
}

export async function autoRunProject(
  projectId: string,
  input?: { max_steps?: number; stop_stage?: string; timeout?: number }
): Promise<AutoRunResponse> {
  return request<AutoRunResponse>(`/api/projects/${projectId}/auto-run`, {
    method: "POST",
    body: JSON.stringify(input ?? {}),
  });
}

export async function createAutoRunJob(
  projectId: string,
  input?: { max_steps?: number; stop_stage?: string; timeout?: number }
): Promise<AutoRunJobResponse> {
  return request<AutoRunJobResponse>(`/api/projects/${projectId}/auto-run-jobs`, {
    method: "POST",
    body: JSON.stringify(input ?? {}),
  });
}

export async function getAutoRunJob(jobId: string): Promise<AutoRunJobResponse> {
  return request<AutoRunJobResponse>(`/api/auto-run-jobs/${jobId}`);
}

export async function listAutoRunJobs(projectId: string): Promise<{ job: AutoRunJobResponse | null }> {
  return request<{ job: AutoRunJobResponse | null }>(`/api/projects/${projectId}/auto-run-jobs`);
}

export async function pauseAutoRunJob(jobId: string): Promise<AutoRunJobResponse> {
  return request<AutoRunJobResponse>(`/api/auto-run-jobs/${jobId}/pause`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

function dispatchStreamEvent(eventName: string, payload: ChatJobResponse, handlers: StreamHandlers) {
  if (eventName === "job") {
    handlers.onJob?.(payload);
    return;
  }
  if (eventName === "update") {
    handlers.onUpdate?.(payload);
    return;
  }
  if (eventName === "complete") {
    handlers.onComplete?.(payload);
    return;
  }
  if (eventName === "error") {
    handlers.onError?.(payload);
  }
}

function parseEventBlock(block: string): { event: string; data: string } | null {
  const lines = block
    .split(/\r?\n/)
    .map((line) => line.trimEnd())
    .filter(Boolean);

  if (!lines.length) {
    return null;
  }

  let event = "message";
  const dataLines: string[] = [];

  for (const line of lines) {
    if (line.startsWith("event:")) {
      event = line.slice("event:".length).trim();
      continue;
    }
    if (line.startsWith("data:")) {
      dataLines.push(line.slice("data:".length).trim());
    }
  }

  if (!dataLines.length) {
    return null;
  }

  return {
    event,
    data: dataLines.join("\n"),
  };
}

async function streamRequest(path: string, body: unknown, handlers: StreamHandlers): Promise<void> {
  const response = await fetch(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }

  const reader = response.body?.getReader();
  if (!reader) {
    throw new Error("Streaming is not available in this browser.");
  }

  const decoder = new TextDecoder();
  let buffer = "";
  let terminalEventSeen = false;

  while (true) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });

    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop() ?? "";

    for (const block of blocks) {
      const parsed = parseEventBlock(block);
      if (!parsed) {
        continue;
      }
      const payload = JSON.parse(parsed.data) as ChatJobResponse;
      dispatchStreamEvent(parsed.event, payload, handlers);
      if (parsed.event === "complete" || parsed.event === "error") {
        terminalEventSeen = true;
        break;
      }
    }

    if (terminalEventSeen) {
      try {
        await reader.cancel();
      } catch {
        // The stream may already be closed by the server.
      }
      break;
    }

    if (done) {
      break;
    }
  }

  const tail = terminalEventSeen ? null : parseEventBlock(buffer);
  if (tail) {
    const payload = JSON.parse(tail.data) as ChatJobResponse;
    dispatchStreamEvent(tail.event, payload, handlers);
    if (tail.event === "complete" || tail.event === "error") {
      terminalEventSeen = true;
    }
  }

  if (!terminalEventSeen) {
    throw new Error("Stream ended without terminal event.");
  }
}

export async function streamChat(projectId: string, input: ChatInput, handlers: StreamHandlers): Promise<void> {
  return streamRequest(`/api/projects/${projectId}/chat-stream`, input, handlers);
}

export async function streamRegenerateChatReply(
  projectId: string,
  input: RegenerateChatReplyInput,
  handlers: StreamHandlers
): Promise<void> {
  return streamRequest(`/api/projects/${projectId}/chat-regenerate-stream`, input, handlers);
}
