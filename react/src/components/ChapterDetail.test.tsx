// @vitest-environment jsdom

import "@/test/setup";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { generateNextChapter, novelizeChapter } from "@/lib/api";
import type { ProjectSnapshot } from "@/lib/types";

import ChapterDetail from "./ChapterDetail";

vi.mock("@/lib/api", () => ({
  generateNextChapter: vi.fn(),
  novelizeChapter: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

function createSnapshot(canGenerateChapter: boolean): ProjectSnapshot {
  return {
    project: {
      project_id: "project-1",
      title: "Project One",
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
      canon: { approved: 1, proposed: 0, total: 1 },
      artifacts: [],
      chapters: [
        {
          chapter_id: "chapter-1",
          project_id: "project-1",
          volume_number: 1,
          chapter_number: 1,
          title: "Chapter 1",
          status: "drafted",
          brief_artifact_id: null,
          draft_artifact_id: null,
          metadata: {},
          created_at: "2026-04-03T08:00:00Z",
          updated_at: "2026-04-03T10:00:00Z",
        },
      ],
      characters: [],
      foreshadows: [],
      agent_health: [],
      consistency: {
        open_foreshadows: 0,
        characters: 0,
        chapters: 1,
        drafted_chapters: 1,
        next_chapter_number: 2,
        warning_count: 0,
        warnings: [],
      },
      rooms: [],
    },
    workflow: {
      stage: "stage2_outline",
      approved_canon: 1,
      proposed_canon: 0,
      artifacts: [],
      recommended_action: "continue",
      next_chapter_number: 2,
      stage_gate: {
        allowed: true,
        rules_passed: true,
        quality_passed: true,
        threshold: 70,
        checks: [],
        missing_items: [],
      },
      chapter_gate: {
        allowed: canGenerateChapter,
        required: ["outline", "chapter_plan", "director_notes"],
        missing: canGenerateChapter ? [] : ["chapter_plan"],
        target_chapter_number: 2,
        fallback_used: false,
        blocking_message: canGenerateChapter ? null : "细纲频道还有未完成项，暂时不能生成下一章。",
      },
      room_gate_summary: {
        total: 3,
        completed: canGenerateChapter ? 3 : 2,
        all_passed: canGenerateChapter,
        passed_stages: canGenerateChapter ? ["stage1_world", "stage2_outline", "stage3_director"] : ["stage1_world", "stage3_director"],
        pending_stages: canGenerateChapter ? [] : ["stage2_outline"],
      },
      blocking_room_stages: canGenerateChapter ? [] : ["stage2_outline"],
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
        total_rooms: 3,
        completed_rooms: canGenerateChapter ? 3 : 2,
        all_rooms_completed: canGenerateChapter,
        all_rooms_ready_for_target_chapter: canGenerateChapter,
        pending_room_stages: canGenerateChapter ? [] : ["stage2_outline"],
        pending_room_stages_for_target_chapter: canGenerateChapter ? [] : ["stage2_outline"],
        ready_room_stages_for_target_chapter: canGenerateChapter
          ? ["stage1_world", "stage2_outline", "stage3_director"]
          : ["stage1_world", "stage3_director"],
        current_room_stage: canGenerateChapter ? null : "stage2_outline",
        current_item_id: canGenerateChapter ? null : "acc-stage2-quality",
        room_order: ["stage1_world", "stage2_outline", "stage3_director"],
        target_chapter_number: 2,
      },
      can_confirm: true,
      can_generate_outline: true,
      can_generate_chapter: canGenerateChapter,
    },
    room_workflows: {},
    acceptance_items_by_room: {
      stage1_world: [],
      stage2_outline: [],
      stage3_director: [],
    },
    acceptance_summary_by_room: {
      stage1_world: {
        room_stage: "stage1_world",
        room_title: "大纲频道",
        total: 0,
        pending: 0,
        discussing: 0,
        review_pending: 0,
        completed: 0,
        archived: 0,
        open_items: 0,
        stage_gate_allowed: true,
        is_completed: true,
      },
      stage2_outline: {
        room_stage: "stage2_outline",
        room_title: "细纲频道",
        total: 1,
        pending: canGenerateChapter ? 0 : 1,
        discussing: 0,
        review_pending: 0,
        completed: canGenerateChapter ? 1 : 0,
        archived: 0,
        open_items: canGenerateChapter ? 0 : 1,
        stage_gate_allowed: canGenerateChapter,
        is_completed: canGenerateChapter,
        current_item_id: canGenerateChapter ? null : "acc-stage2-quality",
      },
      stage3_director: {
        room_stage: "stage3_director",
        room_title: "章节频道",
        total: 0,
        pending: 0,
        discussing: 0,
        review_pending: 0,
        completed: 0,
        archived: 0,
        open_items: 0,
        stage_gate_allowed: true,
        is_completed: true,
      },
    },
    project_acceptance_summary: {
      total_rooms: 3,
      completed_rooms: canGenerateChapter ? 3 : 2,
      all_rooms_completed: canGenerateChapter,
      all_rooms_ready_for_target_chapter: canGenerateChapter,
      pending_room_stages: canGenerateChapter ? [] : ["stage2_outline"],
      pending_room_stages_for_target_chapter: canGenerateChapter ? [] : ["stage2_outline"],
      ready_room_stages_for_target_chapter: canGenerateChapter
        ? ["stage1_world", "stage2_outline", "stage3_director"]
        : ["stage1_world", "stage3_director"],
      current_room_stage: canGenerateChapter ? null : "stage2_outline",
      current_item_id: canGenerateChapter ? null : "acc-stage2-quality",
      room_order: ["stage1_world", "stage2_outline", "stage3_director"],
      target_chapter_number: 2,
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
    chapters: [
      {
        chapter_id: "chapter-1",
        project_id: "project-1",
        volume_number: 1,
        chapter_number: 1,
        title: "Chapter 1",
        status: "drafted",
        brief_artifact_id: null,
        draft_artifact_id: null,
        metadata: {},
        created_at: "2026-04-03T08:00:00Z",
        updated_at: "2026-04-03T10:00:00Z",
      },
    ],
    characters: [],
    foreshadows: [],
    trace: "",
  };
}

function renderChapterDetail(snapshot: ProjectSnapshot) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <ChapterDetail
        projectId="project-1"
        snapshot={snapshot}
        activeChapterId="chapter-1"
        onChapterChange={vi.fn()}
        onSnapshotChange={vi.fn()}
      />
    </QueryClientProvider>
  );
}

describe("ChapterDetail next chapter gating", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(generateNextChapter).mockResolvedValue(createSnapshot(true) as never);
    vi.mocked(novelizeChapter).mockResolvedValue(createSnapshot(true) as never);
  });

  it("hides next chapter action and shows blocking message when workflow blocks generation", async () => {
    renderChapterDetail(createSnapshot(false));

    expect(screen.queryByRole("button", { name: "下一章" })).toBeNull();
    expect(screen.getByText("细纲频道还有未完成项，暂时不能生成下一章。")).toBeTruthy();
  });

  it("shows next chapter action and triggers generation when workflow allows it", async () => {
    const user = userEvent.setup();
    renderChapterDetail(createSnapshot(true));

    const button = screen.getByRole("button", { name: "下一章" });
    expect(button).toBeTruthy();

    await user.click(button);
    expect(generateNextChapter).toHaveBeenCalledWith("project-1");
  });
});
