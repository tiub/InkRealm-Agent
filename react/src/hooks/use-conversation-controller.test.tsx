// @vitest-environment jsdom

import "@/test/setup";

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import {
  streamRegenerateChatReply,
  streamChat,
  truncateChatHistory,
} from "@/lib/api";
import type { ProjectSnapshot } from "@/lib/types";

import { useConversationController } from "./use-conversation-controller";

vi.mock("@/lib/api", () => ({
  streamRegenerateChatReply: vi.fn(),
  streamChat: vi.fn(),
  truncateChatHistory: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    info: vi.fn(),
  },
}));

function createSnapshot(label: string): ProjectSnapshot {
  return {
    project: {
      project_id: "project-1",
      title: label,
      genre: "Fantasy",
      premise: "Premise",
      status: "active",
      created_at: "2026-04-03T08:00:00Z",
      updated_at: "2026-04-03T10:00:00Z",
    },
    chain_id: "chain-1",
    current_post: null,
    provider: "openai",
    model: "gpt-test",
    provider_source: "test",
    conversation: [],
    summary: {
      project: null,
      canon: {
        approved: 0,
        proposed: 0,
        total: 0,
      },
      artifacts: [],
      chapters: [],
      characters: [],
      foreshadows: [],
      agent_health: [],
      consistency: {
        open_foreshadows: 0,
        characters: 0,
        chapters: 0,
        drafted_chapters: 0,
        next_chapter_number: 1,
        warning_count: 0,
        warnings: [],
      },
      rooms: [],
    },
    workflow: {
      stage: "stage1_world",
      approved_canon: 0,
      proposed_canon: 0,
      artifacts: [],
      recommended_action: "continue",
      next_chapter_number: 1,
      stage_gate: {
        allowed: true,
        rules_passed: true,
        quality_passed: true,
        threshold: 0,
        checks: [],
        missing_items: [],
      },
      chapter_gate: {
        allowed: true,
        required: [],
        missing: [],
        target_chapter_number: 1,
        fallback_used: false,
      },
      room_gate_summary: {
        total: 1,
        completed: 0,
        all_passed: false,
        passed_stages: [],
        pending_stages: ["stage1_world"],
      },
      blocking_room_stages: [],
      rollback_summary: {
        total: 0,
        open_total: 0,
        open_hard: 0,
        open_soft: 0,
        blocking_room_stages: [],
        blocking_target_room_stage: null,
      },
      rollback_blocking_room_stages: [],
      acceptance_summary: {
        total_rooms: 1,
        completed_rooms: 0,
        all_rooms_completed: false,
        pending_room_stages: ["stage1_world"],
        current_room_stage: "stage1_world",
        current_item_id: null,
        room_order: ["stage1_world"],
      },
      can_confirm: true,
      can_generate_outline: true,
      can_generate_chapter: true,
    },
    room_workflows: {},
    acceptance_items_by_room: { stage1_world: [] },
    acceptance_summary_by_room: {},
    project_acceptance_summary: {
      total_rooms: 1,
      completed_rooms: 0,
      all_rooms_completed: false,
      pending_room_stages: ["stage1_world"],
      current_room_stage: "stage1_world",
      current_item_id: null,
      room_order: ["stage1_world"],
    },
    rollback_requests: [],
    rollback_summary: {
      total: 0,
      open_total: 0,
      open_hard: 0,
      open_soft: 0,
      blocking_room_stages: [],
      blocking_target_room_stage: null,
    },
    channel_posts_by_room: {},
    public_materials: [],
    material_impacts: [],
    activity: [],
    stream_preview: [],
    current_room: null,
    rooms: [],
    room_members: [],
    invitable_agents: [],
    available_agents: [],
    canon_entries: [],
    artifacts: [],
    chapters: [],
    characters: [],
    foreshadows: [],
    trace: "",
  };
}

function Harness({
  roomStage,
  chainId,
  postId = null,
  fetchLatestSnapshot,
  onSnapshotChange,
}: {
  roomStage: string;
  chainId: string;
  postId?: string | null;
  fetchLatestSnapshot: () => Promise<ProjectSnapshot>;
  onSnapshotChange: (snapshot: ProjectSnapshot) => void;
}) {
  const controller = useConversationController({
    projectId: "project-1",
    roomStage,
    postId,
    chainId,
    fetchLatestSnapshot,
    onSnapshotChange,
  });

  return (
    <div>
      <input
        aria-label="draft"
        value={controller.draft}
        onChange={(event) => controller.setDraft(event.target.value)}
      />
      <div aria-label="status">{controller.status}</div>
      <button onClick={() => void controller.send()} type="button">
        send
      </button>
      <button onClick={() => void controller.rollback({ packetId: "packet-1" })} type="button">
        rollback
      </button>
      <button onClick={() => void controller.regenerate({ packetId: "packet-1" })} type="button">
        regenerate
      </button>
    </div>
  );
}

describe("useConversationController", () => {
  it("sends successfully on a room chain", async () => {
    const user = userEvent.setup();
    const syncedSnapshot = createSnapshot("room-send-stream");
    const refreshedSnapshot = createSnapshot("room-send-refreshed");
    const onSnapshotChange = vi.fn();
    const fetchLatestSnapshot = vi.fn().mockResolvedValue(refreshedSnapshot);

    vi.mocked(streamChat).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onComplete?.({ snapshot: syncedSnapshot } as never);
    });

    render(
      <Harness
        roomStage="stage1_world"
        chainId="chain-room"
        fetchLatestSnapshot={fetchLatestSnapshot}
        onSnapshotChange={onSnapshotChange}
      />
    );

    await user.type(screen.getByRole("textbox", { name: "draft" }), "hello room");
    await user.click(screen.getByRole("button", { name: "send" }));

    await waitFor(() => {
      expect(streamChat).toHaveBeenCalledWith(
        "project-1",
        expect.objectContaining({
          message: "hello room",
          room_stage: "stage1_world",
          chain_id: "chain-room",
          post_id: undefined,
        }),
        expect.any(Object)
      );
    });
    expect(onSnapshotChange).toHaveBeenCalledWith(syncedSnapshot);
    expect(onSnapshotChange).toHaveBeenCalledWith(refreshedSnapshot);
    expect(fetchLatestSnapshot).toHaveBeenCalled();
    expect((screen.getByRole("textbox", { name: "draft" }) as HTMLInputElement).value).toBe("");
    expect(screen.getByLabelText("status").textContent).toBe("idle");
  });

  it("sends successfully on a post chain", async () => {
    const user = userEvent.setup();
    const syncedSnapshot = createSnapshot("post-send-stream");
    const refreshedSnapshot = createSnapshot("post-send-refreshed");
    const onSnapshotChange = vi.fn();

    vi.mocked(streamChat).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onComplete?.({ snapshot: syncedSnapshot } as never);
    });

    render(
      <Harness
        roomStage="stage1_world"
        chainId="chain-post"
        postId="post-1"
        fetchLatestSnapshot={vi.fn().mockResolvedValue(refreshedSnapshot)}
        onSnapshotChange={onSnapshotChange}
      />
    );

    await user.type(screen.getByRole("textbox", { name: "draft" }), "hello post");
    await user.click(screen.getByRole("button", { name: "send" }));

    await waitFor(() => {
      expect(streamChat).toHaveBeenCalledWith(
        "project-1",
        expect.objectContaining({
          message: "hello post",
          room_stage: "stage1_world",
          chain_id: "chain-post",
          post_id: "post-1",
        }),
        expect.any(Object)
      );
    });
    expect(onSnapshotChange).toHaveBeenCalledWith(syncedSnapshot);
    expect(onSnapshotChange).toHaveBeenCalledWith(refreshedSnapshot);
  });

  it("returns to idle as soon as a complete event arrives even if the stream promise is still pending", async () => {
    const user = userEvent.setup();
    const syncedSnapshot = createSnapshot("stream-complete-before-close");
    const onSnapshotChange = vi.fn();

    vi.mocked(streamChat).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onComplete?.({ snapshot: syncedSnapshot } as never);
      await new Promise(() => {
        // Keep the mocked stream open to emulate a server connection that lingers after completion.
      });
    });

    render(
      <Harness
        roomStage="stage1_world"
        chainId="chain-room"
        fetchLatestSnapshot={vi.fn()}
        onSnapshotChange={onSnapshotChange}
      />
    );

    await user.type(screen.getByRole("textbox", { name: "draft" }), "hello lingering stream");
    await user.click(screen.getByRole("button", { name: "send" }));

    await waitFor(() => {
      expect(onSnapshotChange).toHaveBeenCalledWith(syncedSnapshot);
      expect(screen.getByLabelText("status").textContent).toBe("idle");
    });
  });

  it("keeps the richer completion snapshot when the immediate refresh is older", async () => {
    const user = userEvent.setup();
    const completionSnapshot = {
      ...createSnapshot("completion-snapshot"),
      conversation: [
        {
          role: "user" as const,
          content: "hello",
          label: "User",
          sender: "user",
          packet_id: "packet-user",
          chain_id: "chain-room",
          acceptance_item_id: null,
          timestamp: "2026-04-03T08:00:00Z",
        },
        {
          role: "assistant" as const,
          content: "final persisted reply",
          label: "Owner",
          sender: "owner_agent",
          packet_id: "packet-assistant",
          chain_id: "chain-room",
          acceptance_item_id: null,
          timestamp: "2026-04-03T08:01:00Z",
        },
      ],
      stream_preview: [],
    };
    const staleRefreshSnapshot = {
      ...createSnapshot("stale-refresh"),
      conversation: [
        {
          role: "user" as const,
          content: "hello",
          label: "User",
          sender: "user",
          packet_id: "packet-user",
          chain_id: "chain-room",
          acceptance_item_id: null,
          timestamp: "2026-04-03T08:00:00Z",
        },
      ],
      stream_preview: [
        {
          sender: "owner_agent",
          label: "Owner",
          content: "final persisted",
          updated_at: "2026-04-03T08:01:02Z",
          acceptance_item_id: null,
        },
      ],
    };
    const onSnapshotChange = vi.fn();
    const fetchLatestSnapshot = vi.fn().mockResolvedValue(staleRefreshSnapshot);

    vi.mocked(streamChat).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onComplete?.({ snapshot: completionSnapshot } as never);
    });

    render(
      <Harness
        roomStage="stage1_world"
        chainId="chain-room"
        fetchLatestSnapshot={fetchLatestSnapshot}
        onSnapshotChange={onSnapshotChange}
      />
    );

    await user.type(screen.getByRole("textbox", { name: "draft" }), "hello");
    await user.click(screen.getByRole("button", { name: "send" }));

    await waitFor(() => {
      expect(fetchLatestSnapshot).toHaveBeenCalled();
      expect(onSnapshotChange).toHaveBeenLastCalledWith(completionSnapshot);
    });
    expect(screen.getByLabelText("status").textContent).toBe("idle");
  });

  it("keeps the draft cleared when the message persisted but the stream reported an error", async () => {
    const user = userEvent.setup();
    const syncedSnapshot = createSnapshot("persisted-error");
    const onSnapshotChange = vi.fn();

    vi.mocked(streamChat).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onError?.({ error: "stream failed", snapshot: syncedSnapshot } as never);
    });

    render(
      <Harness
        roomStage="stage1_world"
        chainId="chain-room"
        fetchLatestSnapshot={vi.fn().mockResolvedValue(syncedSnapshot)}
        onSnapshotChange={onSnapshotChange}
      />
    );

    await user.type(screen.getByRole("textbox", { name: "draft" }), "persist me");
    await user.click(screen.getByRole("button", { name: "send" }));

    await waitFor(() => {
      expect(onSnapshotChange).toHaveBeenCalledWith(syncedSnapshot);
    });
    expect((screen.getByRole("textbox", { name: "draft" }) as HTMLInputElement).value).toBe("");
    expect(screen.getByLabelText("status").textContent).toBe("sync_failed_but_persisted");
  });

  it("restores the draft when the stream closes without a terminal event", async () => {
    const user = userEvent.setup();

    vi.mocked(streamChat).mockRejectedValue(new Error("Stream ended without terminal event."));

    render(
      <Harness
        roomStage="stage1_world"
        chainId="chain-room"
        fetchLatestSnapshot={vi.fn()}
        onSnapshotChange={vi.fn()}
      />
    );

    await user.type(screen.getByRole("textbox", { name: "draft" }), "retry me");
    await user.click(screen.getByRole("button", { name: "send" }));

    await waitFor(() => {
      expect(screen.getByLabelText("status").textContent).toBe("failed_not_persisted");
    });
    expect((screen.getByRole("textbox", { name: "draft" }) as HTMLInputElement).value).toBe("retry me");
  });

  it("rolls back only against the active chain context", async () => {
    const user = userEvent.setup();
    const refreshedSnapshot = createSnapshot("rolled-back");
    const onSnapshotChange = vi.fn();
    const fetchLatestSnapshot = vi.fn().mockResolvedValue(refreshedSnapshot);

    vi.mocked(truncateChatHistory).mockResolvedValue({
      project_id: "project-1",
      chain_id: "chain-post",
      post_id: "post-1",
      packet_id: "packet-1",
      deleted_packet_count: 2,
      snapshot: createSnapshot("rollback-response"),
    });

    render(
      <Harness
        roomStage="stage1_world"
        chainId="chain-post"
        postId="post-1"
        fetchLatestSnapshot={fetchLatestSnapshot}
        onSnapshotChange={onSnapshotChange}
      />
    );

    await user.click(screen.getByRole("button", { name: "rollback" }));

    await waitFor(() => {
      expect(truncateChatHistory).toHaveBeenCalledWith(
        "project-1",
        expect.objectContaining({
          packet_id: "packet-1",
          chain_id: "chain-post",
          room_stage: "stage1_world",
          post_id: "post-1",
        })
      );
    });
    expect(fetchLatestSnapshot).toHaveBeenCalled();
    expect(onSnapshotChange).toHaveBeenCalledWith(refreshedSnapshot);
  });

  it("regenerates only against the active chain context", async () => {
    const user = userEvent.setup();
    const truncatedSnapshot = createSnapshot("regen-truncated");
    const streamedSnapshot = createSnapshot("regen-streamed");
    const refreshedSnapshot = createSnapshot("regenerated");
    const onSnapshotChange = vi.fn();
    const fetchLatestSnapshot = vi.fn().mockResolvedValue(refreshedSnapshot);

    vi.mocked(truncateChatHistory).mockResolvedValue({
      project_id: "project-1",
      chain_id: "chain-room",
      packet_id: "packet-1",
      deleted_packet_count: 1,
      snapshot: truncatedSnapshot,
    } as never);
    vi.mocked(streamRegenerateChatReply).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onUpdate?.({ preview: { ...streamedSnapshot, snapshot: undefined } } as never);
      handlers.onComplete?.({
        project_id: "project-1",
        chain_id: "chain-room",
        message: "",
        status: "completed",
        error: null,
        created_at: "2026-04-03T08:00:00Z",
        updated_at: "2026-04-03T08:01:00Z",
        result: null,
        snapshot: streamedSnapshot,
      } as never);
    });

    render(
      <Harness
        roomStage="stage1_world"
        chainId="chain-room"
        fetchLatestSnapshot={fetchLatestSnapshot}
        onSnapshotChange={onSnapshotChange}
      />
    );

    await user.click(screen.getByRole("button", { name: "regenerate" }));

    await waitFor(() => {
      expect(truncateChatHistory).toHaveBeenCalledWith(
        "project-1",
        expect.objectContaining({
          packet_id: "packet-1",
          chain_id: "chain-room",
          room_stage: "stage1_world",
        })
      );
      expect(streamRegenerateChatReply).toHaveBeenCalledWith(
        "project-1",
        expect.objectContaining({
          packet_id: "packet-1",
          chain_id: "chain-room",
          room_stage: "stage1_world",
        }),
        expect.any(Object)
      );
    });
    expect(onSnapshotChange).toHaveBeenCalledWith(truncatedSnapshot);
    expect(onSnapshotChange).toHaveBeenCalledWith(streamedSnapshot);
    expect(fetchLatestSnapshot).toHaveBeenCalled();
    expect(onSnapshotChange).toHaveBeenCalledWith(refreshedSnapshot);
  });
});
