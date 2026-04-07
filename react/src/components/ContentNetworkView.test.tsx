// @vitest-environment jsdom

import "@/test/setup";

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { ContentBlock, ContentDocument, ContentRelation, ContentScope, ProjectSnapshot } from "@/lib/types";

import ContentNetworkView from "./ContentNetworkView";

function makeScope(scopeId: string, dimension: string, scopeKey: string, scopeValue: string, sortOrder = 0): ContentScope {
  return {
    scope_id: scopeId,
    project_id: "project-1",
    target_type: "document",
    target_id: "doc",
    dimension,
    scope_key: scopeKey,
    scope_value: scopeValue,
    sort_order: sortOrder,
    created_at: "2026-04-07T10:00:00Z",
  };
}

function makeBlock(blockId: string, title: string, rawContent: string, orderIndex: number, payload: Record<string, unknown> = {}): ContentBlock {
  return {
    block_id: blockId,
    document_id: "doc",
    revision_id: "rev",
    block_type: "state",
    block_subtype: "character_state_block",
    title,
    order_index: orderIndex,
    raw_content: rawContent,
    structured_payload: payload,
    parent_block_id: null,
    created_at: "2026-04-07T10:00:00Z",
  };
}

function makeDocument(overrides: Partial<ContentDocument> & Pick<ContentDocument, "document_id" | "family" | "doc_type" | "title">): ContentDocument {
  return {
    document_id: overrides.document_id,
    project_id: "project-1",
    family: overrides.family,
    doc_type: overrides.doc_type,
    title: overrides.title,
    status: "active",
    current_revision_id: `${overrides.document_id}-rev-1`,
    source_mode: "native",
    created_by: "agent",
    created_at: "2026-04-07T10:00:00Z",
    updated_at: "2026-04-07T10:00:00Z",
    current_revision: {
      revision_id: `${overrides.document_id}-rev-1`,
      document_id: overrides.document_id,
      version: 1,
      raw_content: `${overrides.title} full text`,
      summary: `${overrides.title} summary`,
      created_by: "agent",
      created_at: "2026-04-07T10:00:00Z",
    },
    revisions: [],
    blocks: [],
    scopes: [],
    relations: [],
    ...overrides,
  };
}

function makeSnapshot(): ProjectSnapshot {
  const entityA = makeDocument({
    document_id: "entity-character",
    family: "entity_doc",
    doc_type: "character_profile",
    title: "沈砚",
    scopes: [
      makeScope("scope-entity-character", "entity_scope", "entity_title", "沈砚"),
      makeScope("scope-entity-level", "hierarchy_scope", "level", "chapter"),
    ],
  });
  const entityB = makeDocument({
    document_id: "entity-rule",
    family: "entity_doc",
    doc_type: "rule_profile",
    title: "夜禁法令",
    scopes: [makeScope("scope-rule", "geo_scope", "location", "边城")],
  });
  const stateA = makeDocument({
    document_id: "state-open",
    family: "state_doc",
    doc_type: "state_sheet",
    title: "第一章开章状态",
    scopes: [
      makeScope("scope-state-1", "chapter_scope", "chapter_number", "1"),
      makeScope("scope-state-entity-1", "entity_scope", "character_name", "沈砚"),
    ],
    blocks: [
      makeBlock("block-header-1", "状态头", "chapter_open / chapter_open", -1, {
        checkpoint: "chapter_open",
        sheet_kind: "chapter_open",
      }),
      makeBlock("block-state-1", "沈砚状态", "沈砚此时保持警惕。", 1),
    ],
  });
  const stateB = makeDocument({
    document_id: "state-close",
    family: "state_doc",
    doc_type: "state_sheet",
    title: "第二章收章状态",
    scopes: [
      makeScope("scope-state-2", "chapter_scope", "chapter_number", "2"),
      makeScope("scope-state-entity-2", "entity_scope", "character_name", "沈砚"),
    ],
    blocks: [
      makeBlock("block-header-2", "状态头", "chapter_close / chapter_close", -1, {
        checkpoint: "chapter_close",
        sheet_kind: "chapter_close",
      }),
      makeBlock("block-state-2", "沈砚伤势", "沈砚右肩负伤，但仍坚持推进。", 1),
    ],
  });
  const production = makeDocument({
    document_id: "prod-outline",
    family: "production_doc",
    doc_type: "outline",
    title: "总大纲",
  });
  const consensus = makeDocument({
    document_id: "consensus-1",
    family: "consensus_doc",
    doc_type: "shared_decision",
    title: "共享剧情结论",
  });
  const relations: ContentRelation[] = [
    {
      relation_id: "rel-1",
      project_id: "project-1",
      source_target_type: "document",
      source_id: "state-close",
      relation_type: "updates",
      target_target_type: "document",
      target_id: "entity-character",
      metadata: {},
      created_at: "2026-04-07T10:00:00Z",
    },
  ];

  return {
    project: {
      project_id: "project-1",
      title: "内容网络测试",
      genre: "Fantasy",
      premise: "test",
      status: "active",
      created_at: "2026-04-07T10:00:00Z",
      updated_at: "2026-04-07T10:00:00Z",
    },
    chain_id: "chain-1",
    current_post: null,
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
      recommended_action: "continue",
      next_chapter_number: 1,
      stage_gate: { allowed: false, rules_passed: false, quality_passed: false, threshold: 0, checks: [], missing_items: [] },
      chapter_gate: { allowed: false, required: [], missing: [], target_chapter_number: 1, fallback_used: false },
      can_confirm: false,
      can_generate_outline: false,
      can_generate_chapter: false,
    },
    room_workflows: {},
    acceptance_items_by_room: {},
    acceptance_summary_by_room: {},
    project_acceptance_summary: {
      total_rooms: 0,
      completed_rooms: 0,
      all_rooms_completed: false,
      pending_room_stages: [],
      current_room_stage: null,
      current_item_id: null,
      room_order: [],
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
    content_documents: [entityA, entityB, stateA, stateB, production, consensus],
    content_blocks: [...(stateA.blocks ?? []), ...(stateB.blocks ?? [])],
    content_relations: relations,
    content_scope_index: { targets: {}, by_dimension: {} },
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

describe("ContentNetworkView", () => {
  it("filters entity documents by search", async () => {
    const user = userEvent.setup();
    render(<ContentNetworkView snapshot={makeSnapshot()} />);

    expect(screen.getByRole("button", { name: /content-document-entity-character/i })).toBeTruthy();
    expect(screen.getByRole("button", { name: /content-document-entity-rule/i })).toBeTruthy();

    await user.type(screen.getByLabelText("content-filter-search"), "沈砚");

    expect(screen.getByRole("button", { name: /content-document-entity-character/i })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /content-document-entity-rule/i })).toBeNull();
  });

  it("filters state sheets by chapter and shows the selected slice detail", async () => {
    const user = userEvent.setup();
    render(<ContentNetworkView snapshot={makeSnapshot()} />);

    await user.click(screen.getByRole("button", { name: "content-family-state_doc" }));
    await user.selectOptions(screen.getByLabelText("state-filter-chapter"), "2");

    expect(screen.getByRole("button", { name: /content-document-state-close/i })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /content-document-state-open/i })).toBeNull();
    expect(screen.getAllByText("第二章收章状态").length).toBeGreaterThan(0);
    expect(screen.getByText("沈砚伤势")).toBeTruthy();
    expect(screen.getByText("沈砚右肩负伤，但仍坚持推进。")).toBeTruthy();
  });
});
