import { describe, expect, it } from "vitest";

import { findChapterArtifacts, looksLikeScriptContent, resolveNextChapterPreparation } from "./story";
import type { ArtifactRecord, ChapterRecord, WorkflowState } from "./types";

function createChapter(overrides: Partial<ChapterRecord> = {}): ChapterRecord {
  return {
    chapter_id: overrides.chapter_id ?? "chapter-1",
    project_id: overrides.project_id ?? "project-1",
    volume_number: overrides.volume_number ?? 1,
    chapter_number: overrides.chapter_number ?? 1,
    title: overrides.title ?? "第一章",
    status: overrides.status ?? "drafted",
    brief_artifact_id: overrides.brief_artifact_id ?? null,
    draft_artifact_id: overrides.draft_artifact_id ?? null,
    metadata: overrides.metadata ?? {},
    created_at: overrides.created_at ?? "2026-04-02T10:00:00Z",
    updated_at: overrides.updated_at ?? "2026-04-02T10:00:00Z",
  };
}

function createArtifact(overrides: Partial<ArtifactRecord> & Pick<ArtifactRecord, "artifact_id" | "kind" | "title" | "content">): ArtifactRecord {
  return {
    artifact_id: overrides.artifact_id,
    project_id: overrides.project_id ?? "project-1",
    kind: overrides.kind,
    title: overrides.title,
    content: overrides.content,
    version: overrides.version ?? 1,
    source_chain_id: overrides.source_chain_id ?? null,
    source_packet_id: overrides.source_packet_id ?? null,
    created_by: overrides.created_by ?? "chapter_writer_agent",
    chapter_number: Object.prototype.hasOwnProperty.call(overrides, "chapter_number") ? overrides.chapter_number ?? null : 1,
    volume_number: Object.prototype.hasOwnProperty.call(overrides, "volume_number") ? overrides.volume_number ?? null : 1,
    room_stage: overrides.room_stage ?? "stage3_director",
    metadata: overrides.metadata ?? {},
    created_at: overrides.created_at ?? "2026-04-02T10:00:00Z",
  };
}

function createWorkflow(overrides: Partial<WorkflowState> = {}): WorkflowState {
  return {
    stage: overrides.stage ?? "draft_available",
    approved_canon: overrides.approved_canon ?? 1,
    proposed_canon: overrides.proposed_canon ?? 0,
    artifacts: overrides.artifacts ?? [],
    recommended_action: overrides.recommended_action ?? "继续推进下一章。",
    next_chapter_number: overrides.next_chapter_number ?? 1,
    stage_gate: overrides.stage_gate ?? {
      allowed: true,
      rules_passed: true,
      quality_passed: true,
      threshold: 70,
      checks: [],
      missing_items: [],
    },
    chapter_gate: overrides.chapter_gate ?? {
      allowed: false,
      required: ["outline", "chapter_plan", "director_notes"],
      missing: [],
      target_chapter_number: 1,
      fallback_used: false,
    },
    room_gate_summary: overrides.room_gate_summary,
    blocking_room_stages: overrides.blocking_room_stages,
    rollback_summary: overrides.rollback_summary,
    rollback_blocking_room_stages: overrides.rollback_blocking_room_stages,
    acceptance_summary: overrides.acceptance_summary,
    can_confirm: overrides.can_confirm ?? false,
    can_generate_outline: overrides.can_generate_outline ?? false,
    can_generate_chapter: overrides.can_generate_chapter ?? false,
  };
}

describe("story chapter artifacts", () => {
  it("detects script-like content from speaker cues", () => {
    expect(
      looksLikeScriptContent("场景：书院门口\n项羽：先生，你真能改命吗？\n先生：先把兵法背熟。")
    ).toBe(true);
    expect(
      looksLikeScriptContent(
        "【09:11 实验室·冷灰】\n「国库又晚拨了？」安珀把护目镜推到头顶。\n我耸肩，把冷藏箱推入负压舱。\n【09:30 发布台·微光】\n「接下来，有请观察员上台。」"
      )
    ).toBe(true);
    expect(looksLikeScriptContent("晨雾尚未散尽，项羽翻身下马，先向书院门口望去。")).toBe(false);
  });

  it("separates dedicated script artifacts from novel draft artifacts", () => {
    const script = createArtifact({
      artifact_id: "artifact-script",
      kind: "chapter_script",
      title: "第一章剧本稿",
      content: "场景：书院门口\n项羽：先生，你真能改命吗？",
      version: 2,
    });
    const draft = createArtifact({
      artifact_id: "artifact-draft",
      kind: "chapter_draft",
      title: "第一章正文",
      content: "晨雾尚未散尽，项羽翻身下马，先向书院门口望去。",
      version: 3,
    });
    const chapter = createChapter({
      draft_artifact_id: draft.artifact_id,
      metadata: { script_artifact_id: script.artifact_id },
    });

    const artifacts = findChapterArtifacts(chapter, [script, draft]);

    expect(artifacts.novelDraft?.artifact_id).toBe(draft.artifact_id);
    expect(artifacts.scriptDraft?.artifact_id).toBe(script.artifact_id);
    expect(artifacts.draftLooksLikeScript).toBe(false);
  });

  it("treats an old script-style draft as script content when no dedicated script artifact exists", () => {
    const draft = createArtifact({
      artifact_id: "artifact-draft",
      kind: "chapter_draft",
      title: "第一章旧稿",
      content: "场景：夜谈\n项羽：先生，你为何而来？\n先生：为你，也为天下。",
    });
    const chapter = createChapter({
      draft_artifact_id: draft.artifact_id,
    });

    const artifacts = findChapterArtifacts(chapter, [draft]);

    expect(artifacts.novelDraft).toBeNull();
    expect(artifacts.scriptDraft?.artifact_id).toBe(draft.artifact_id);
    expect(artifacts.draftLooksLikeScript).toBe(true);
  });

  it("resolves next chapter preparation from standalone chapter artifacts", () => {
    const summary = resolveNextChapterPreparation({
      artifacts: [
        createArtifact({
          artifact_id: "artifact-outline",
          kind: "outline",
          title: "正式大纲",
          content: "世界 角色 主线",
          chapter_number: null,
          volume_number: null,
          room_stage: "stage1_world",
        }),
        createArtifact({
          artifact_id: "artifact-plan-3",
          kind: "chapter_plan",
          title: "第3章 章节计划",
          content: "章节目标 冲突 结果",
          chapter_number: 3,
          volume_number: null,
          room_stage: "stage2_outline",
        }),
      ],
      chapters: [
        createChapter({
          chapter_id: "chapter-1",
          chapter_number: 1,
        }),
        createChapter({
          chapter_id: "chapter-2",
          chapter_number: 2,
        }),
      ],
      workflow: createWorkflow({
        chapter_gate: {
          allowed: false,
          required: ["outline", "chapter_plan", "director_notes"],
          missing: ["director_notes"],
          target_chapter_number: 3,
          fallback_used: false,
        },
      }),
    });

    expect(summary.targetChapterNumber).toBe(3);
    expect(summary.items.find((item) => item.kind === "outline")?.artifact?.artifact_id).toBe("artifact-outline");
    expect(summary.items.find((item) => item.kind === "chapter_plan")?.artifact?.artifact_id).toBe("artifact-plan-3");
    expect(summary.items.find((item) => item.kind === "director_notes")?.artifact).toBeNull();
  });

  it("uses generic prep artifacts as fallback only before any drafted chapter exists", () => {
    const summary = resolveNextChapterPreparation({
      artifacts: [
        createArtifact({
          artifact_id: "artifact-plan-generic",
          kind: "chapter_plan",
          title: "通用章节计划",
          content: "章节目标 冲突 结果",
          chapter_number: null,
          volume_number: null,
          room_stage: "stage2_outline",
        }),
        createArtifact({
          artifact_id: "artifact-notes-generic",
          kind: "director_notes",
          title: "通用导演笔记",
          content: "场景 角色 重点",
          chapter_number: null,
          volume_number: null,
          room_stage: "stage3_director",
        }),
      ],
      chapters: [],
      workflow: createWorkflow({
        chapter_gate: {
          allowed: true,
          required: ["outline", "chapter_plan", "director_notes"],
          missing: [],
          target_chapter_number: 1,
          fallback_used: true,
        },
      }),
    });

    expect(summary.draftedExists).toBe(false);
    expect(summary.items.find((item) => item.kind === "chapter_plan")?.usesFallback).toBe(true);
    expect(summary.items.find((item) => item.kind === "director_notes")?.usesFallback).toBe(true);
  });
});
