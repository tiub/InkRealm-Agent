// @vitest-environment jsdom

import "@/test/setup";

import { closeChannelPost, createChannelPost, createChannelPostObjection, publishChannelPost, requestChannelPostReview, resolveMaterialImpact, streamChat } from "@/lib/api";
import type { ChannelPost, MaterialImpactLink, ProjectSnapshot, PublicMaterial, Room } from "@/lib/types";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import ChannelPostWorkspace from "./ChannelPostWorkspace";
import PublicMaterialsView from "./PublicMaterialsView";

vi.mock("@/lib/api", () => ({
  closeChannelPost: vi.fn(),
  createChannelPost: vi.fn(),
  createChannelPostObjection: vi.fn(),
  publishChannelPost: vi.fn(),
  requestChannelPostReview: vi.fn(),
  resolveMaterialImpact: vi.fn(),
  streamChat: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

function createRoom(stage: string, title: string): Room {
  return {
    room_id: `room-${stage}`,
    project_id: "project-1",
    stage,
    title,
    description: `${title} description`,
    owner_agent_id: "agent-owner",
    owner_agent_name: "world_spirit_agent",
    owner_agent_label: "World Owner",
    chain_id: `chain-${stage}`,
    chain_aliases: [`chain-${stage}`],
    latest_activity_at: "2026-04-02T10:00:00Z",
    latest_activity_preview: `${title} latest activity`,
    status: "active",
    sort_order: stage === "stage1_world" ? 0 : 10,
    created_at: "2026-04-02T08:00:00Z",
    updated_at: "2026-04-02T10:00:00Z",
  };
}

function createChannelPostFixture(
  postId: string,
  title: string,
  domain: ChannelPost["domain"],
  status: ChannelPost["status"],
  overrides: Partial<ChannelPost> = {}
): ChannelPost {
  return {
    post_id: postId,
    project_id: "project-1",
    room_id: "room-stage1_world",
    room_stage: "stage1_world",
    domain,
    title,
    proposer_name: "user",
    motivation: `${title} motivation`,
    impact_scope: "stage1_world",
    alternatives: "Keep the previous version.",
    risks: "Downstream work may diverge.",
    existing_coverage: "Not yet landed.",
    status,
    acceptance_item_id: null,
    published_material_id: null,
    parent_post_id: null,
    relation_type: "post",
    source_material_id: null,
    current_chain_id: `chain-${postId}`,
    previous_chain_id: null,
    metadata: {},
    created_at: "2026-04-02T08:00:00Z",
    updated_at: "2026-04-02T10:00:00Z",
    chain_id: `chain-${postId}`,
    chain_aliases: [`chain-${postId}`],
    latest_activity_at: "2026-04-02T10:00:00Z",
    latest_activity_preview: `${title} latest activity`,
    ...overrides,
  };
}

function createImpactFixture(
  impactId: string,
  overrides: Partial<MaterialImpactLink> = {}
): MaterialImpactLink {
  return {
    impact_id: impactId,
    project_id: "project-1",
    material_id: "material-disputed",
    revision_id: "revision-disputed",
    target_type: "channel_post",
    target_id: "post-character",
    impact_action: "review_needed",
    status: "open",
    note: "Review the dependent post after updating this material.",
    metadata: {},
    created_at: "2026-04-02T09:00:00Z",
    updated_at: "2026-04-02T10:00:00Z",
    resolved_at: null,
    ...overrides,
  };
}

function createMaterialFixture(
  materialId: string,
  title: string,
  status: PublicMaterial["status"],
  overrides: Partial<PublicMaterial> = {}
): PublicMaterial {
  return {
    material_id: materialId,
    project_id: "project-1",
    source_post_id: overrides.source_post_id ?? "post-world",
    room_stage: overrides.room_stage ?? "stage1_world",
    domain: overrides.domain ?? "world_rule",
    title,
    status,
    active_revision_id: overrides.active_revision_id ?? `revision-${materialId}`,
    current_version: overrides.current_version ?? 1,
    review_acceptance_item_id: null,
    review_result_id: null,
    metadata: {},
    created_at: "2026-04-02T08:00:00Z",
    updated_at: "2026-04-02T10:00:00Z",
    revisions: overrides.revisions ?? [
      {
        revision_id: overrides.active_revision_id ?? `revision-${materialId}`,
        material_id: materialId,
        project_id: "project-1",
        source_post_id: overrides.source_post_id ?? "post-world",
        version: overrides.current_version ?? 1,
        title,
        content: `${title} content`,
        status: status === "disputed" ? "disputed" : "active",
        review_acceptance_item_id: null,
        review_result_id: null,
        metadata: {},
        created_at: "2026-04-02T08:00:00Z",
        updated_at: "2026-04-02T10:00:00Z",
      },
    ],
    active_revision: overrides.active_revision ?? {
      revision_id: overrides.active_revision_id ?? `revision-${materialId}`,
      material_id: materialId,
      project_id: "project-1",
      source_post_id: overrides.source_post_id ?? "post-world",
      version: overrides.current_version ?? 1,
      title,
      content: `${title} content`,
      status: status === "disputed" ? "disputed" : "active",
      review_acceptance_item_id: null,
      review_result_id: null,
      metadata: {},
      created_at: "2026-04-02T08:00:00Z",
      updated_at: "2026-04-02T10:00:00Z",
    },
    impacts: overrides.impacts ?? [],
    impact_count: overrides.impact_count ?? 0,
    open_impact_count: overrides.open_impact_count ?? 0,
    ...overrides,
  };
}

function createSnapshot(overrides: Partial<ProjectSnapshot> = {}): ProjectSnapshot {
  const stage1Room = createRoom("stage1_world", "World Room");
  const stage2Room = createRoom("stage2_outline", "Outline Room");
  const worldPost = createChannelPostFixture("post-world", "World Rule Draft", "world_rule", "discussing");

  return {
    project: {
      project_id: "project-1",
      title: "Test Project",
      genre: "Fantasy",
      premise: "Used for component regression tests.",
      status: "active",
      created_at: "2026-04-02T08:00:00Z",
      updated_at: "2026-04-02T10:00:00Z",
    },
    chain_id: worldPost.current_chain_id,
    current_post: worldPost,
    provider: "test",
    model: "test-model",
    provider_source: "test",
    conversation: [],
    summary: {
      project: null,
      canon: { approved: 0, proposed: 0, total: 0 },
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
      recommended_action: "Continue the current discussion.",
      next_chapter_number: 1,
      stage_gate: {
        allowed: false,
        rules_passed: false,
        quality_passed: false,
        threshold: 0,
        checks: [],
        missing_items: [],
      },
      chapter_gate: {
        allowed: false,
        required: [],
        missing: [],
        target_chapter_number: 1,
        fallback_used: false,
      },
      can_confirm: false,
      can_generate_outline: false,
      can_generate_chapter: false,
    },
    room_workflows: {},
    acceptance_items_by_room: { stage1_world: [], stage2_outline: [] },
    acceptance_summary_by_room: {},
    project_acceptance_summary: {
      total_rooms: 2,
      completed_rooms: 0,
      all_rooms_completed: false,
      pending_room_stages: ["stage1_world", "stage2_outline"],
      current_room_stage: "stage1_world",
      current_item_id: null,
      room_order: ["stage1_world", "stage2_outline"],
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
    channel_posts_by_room: { stage1_world: [worldPost], stage2_outline: [] },
    public_materials: [],
    material_impacts: [],
    activity: [],
    stream_preview: [],
    current_room: stage1Room,
    rooms: [stage1Room, stage2Room],
    room_members: [],
    invitable_agents: [],
    available_agents: [],
    canon_entries: [],
    artifacts: [],
    chapters: [],
    characters: [],
    foreshadows: [],
    trace: "",
    ...overrides,
  } as ProjectSnapshot;
}

describe("ChannelPostWorkspace", () => {
  it("filters posts by domain and status, then selects the filtered post", async () => {
    const user = userEvent.setup();
    const onSelectPost = vi.fn();

    const characterPost = createChannelPostFixture("post-character", "Published Character Post", "character", "published");
    const reviewPost = createChannelPostFixture("post-main", "Main Plot Review", "main_plot", "review_pending");

    const snapshot = createSnapshot({
      channel_posts_by_room: {
        stage1_world: [
          createChannelPostFixture("post-world", "World Rule Draft", "world_rule", "discussing"),
          characterPost,
          reviewPost,
        ],
        stage2_outline: [],
      },
      current_post: createChannelPostFixture("post-world", "World Rule Draft", "world_rule", "discussing"),
    });

    render(
      <ChannelPostWorkspace
        projectId="project-1"
        snapshot={snapshot}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        onSelectPost={onSelectPost}
        isRoomSwitching={false}
      />
    );

    const selects = screen.getAllByRole("combobox");
    await user.selectOptions(selects[0], "character");
    await user.selectOptions(selects[1], "published");

    expect(screen.getByRole("button", { name: /Published Character Post/i })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /World Rule Draft/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /Main Plot Review/i })).toBeNull();

    await user.click(screen.getByRole("button", { name: /Published Character Post/i }));

    expect(onSelectPost).toHaveBeenCalledWith("post-character");
  });
});

describe("PublicMaterialsView", () => {
  it("filters materials by status, opens the source post, and resolves an impact", async () => {
    const user = userEvent.setup();
    const onOpenPost = vi.fn();
    const onSnapshotChange = vi.fn();
    const impact = createImpactFixture("impact-1");

    const disputedMaterial = createMaterialFixture("material-disputed", "Disputed Rule", "disputed", {
      source_post_id: "post-character",
      domain: "character",
      impacts: [impact],
      impact_count: 1,
      open_impact_count: 1,
    });
    const updatedSnapshot = createSnapshot({
      public_materials: [
        createMaterialFixture("material-active", "Active Rule", "active"),
        {
          ...disputedMaterial,
          impacts: [{ ...impact, status: "resolved", resolved_at: "2026-04-02T11:00:00Z" }],
          impact_count: 1,
          open_impact_count: 0,
        },
      ],
    });

    vi.mocked(resolveMaterialImpact).mockResolvedValue(updatedSnapshot);

    render(
      <PublicMaterialsView
        projectId="project-1"
        snapshot={createSnapshot({
          public_materials: [
            createMaterialFixture("material-active", "Active Rule", "active"),
            disputedMaterial,
          ],
          material_impacts: [impact],
        })}
        onSnapshotChange={onSnapshotChange}
        onOpenPost={onOpenPost}
      />
    );

    await user.selectOptions(screen.getByRole("combobox"), "disputed");

    expect(screen.getByRole("button", { name: /Disputed Rule/i })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Active Rule/i })).toBeNull();

    await user.click(screen.getByLabelText("open-source-post-material-disputed"));
    expect(onOpenPost).toHaveBeenCalledWith("stage1_world", "post-character");

    await user.type(screen.getByRole("textbox"), "Handled in the follow-up review.");
    await user.click(screen.getByLabelText("resolve-impact-impact-1"));

    await waitFor(() => {
      expect(resolveMaterialImpact).toHaveBeenCalledWith(
        "project-1",
        "material-disputed",
        "impact-1",
        "Handled in the follow-up review."
      );
    });
    expect(onSnapshotChange).toHaveBeenCalledWith(updatedSnapshot);
  });
});
