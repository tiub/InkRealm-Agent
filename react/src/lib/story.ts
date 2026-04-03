import type {
  ArtifactRecord,
  CanonEntry,
  ChapterRecord,
  CharacterProfile,
  ForeshadowEntry,
  ProjectSnapshot,
  Room,
} from "./types";

export function formatDate(value?: string | null): string {
  if (!value) {
    return "刚刚";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("zh-CN", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function artifactMap(artifacts: ArtifactRecord[]): Map<string, ArtifactRecord> {
  return new Map(artifacts.map((artifact) => [artifact.artifact_id, artifact]));
}

export function roomByChainId(rooms: Room[]): Map<string, Room> {
  const mapped = new Map<string, Room>();
  for (const room of rooms) {
    const aliases = new Set([room.chain_id, ...(room.chain_aliases ?? [])].filter(Boolean));
    for (const chainId of aliases) {
      mapped.set(chainId, room);
    }
  }
  return mapped;
}

export function latestArtifactByKind(artifacts: ArtifactRecord[], kind: string): ArtifactRecord | null {
  return artifacts
    .filter((artifact) => artifact.kind === kind)
    .sort(compareArtifacts)[0] ?? null;
}

function compareArtifacts(left: ArtifactRecord, right: ArtifactRecord): number {
  if (right.version !== left.version) {
    return right.version - left.version;
  }
  return new Date(right.created_at).getTime() - new Date(left.created_at).getTime();
}

function latestArtifactForChapter(
  artifacts: ArtifactRecord[],
  kind: "chapter_plan" | "director_notes",
  chapterNumber: number
): ArtifactRecord | null {
  return (
    artifacts
      .filter((artifact) => artifact.kind === kind && artifact.chapter_number === chapterNumber)
      .sort(compareArtifacts)[0] ?? null
  );
}

function latestGenericArtifact(
  artifacts: ArtifactRecord[],
  kind: "chapter_plan" | "director_notes"
): ArtifactRecord | null {
  return (
    artifacts
      .filter((artifact) => artifact.kind === kind && (artifact.chapter_number === null || artifact.chapter_number === undefined))
      .sort(compareArtifacts)[0] ?? null
  );
}

export interface NextChapterPreparationArtifact {
  kind: "outline" | "chapter_plan" | "director_notes";
  artifact: ArtifactRecord | null;
  usesFallback: boolean;
}

export interface NextChapterPreparationSummary {
  targetChapterNumber: number;
  draftedExists: boolean;
  items: NextChapterPreparationArtifact[];
}

export function resolveNextChapterPreparation(snapshot: Pick<ProjectSnapshot, "artifacts" | "chapters" | "workflow">): NextChapterPreparationSummary {
  const targetChapterNumber = snapshot.workflow.chapter_gate.target_chapter_number;
  const draftedExists = snapshot.chapters.some((chapter) => chapter.status === "drafted");
  const outline = latestArtifactByKind(snapshot.artifacts, "outline");
  const chapterPlan = latestArtifactForChapter(snapshot.artifacts, "chapter_plan", targetChapterNumber);
  const directorNotes = latestArtifactForChapter(snapshot.artifacts, "director_notes", targetChapterNumber);

  const chapterPlanFallback = chapterPlan ?? (!draftedExists ? latestGenericArtifact(snapshot.artifacts, "chapter_plan") : null);
  const directorNotesFallback =
    directorNotes ?? (!draftedExists ? latestGenericArtifact(snapshot.artifacts, "director_notes") : null);

  return {
    targetChapterNumber,
    draftedExists,
    items: [
      {
        kind: "outline",
        artifact: outline,
        usesFallback: false,
      },
      {
        kind: "chapter_plan",
        artifact: chapterPlanFallback,
        usesFallback: Boolean(chapterPlanFallback && !chapterPlan),
      },
      {
        kind: "director_notes",
        artifact: directorNotesFallback,
        usesFallback: Boolean(directorNotesFallback && !directorNotes),
      },
    ],
  };
}

export function groupCanonByCategory(entries: CanonEntry[]): Record<string, CanonEntry[]> {
  return entries.reduce<Record<string, CanonEntry[]>>((accumulator, entry) => {
    const key = entry.category || "未分类";
    accumulator[key] ??= [];
    accumulator[key].push(entry);
    return accumulator;
  }, {});
}

function readMetadataText(metadata: Record<string, unknown> | undefined, key: string): string | null {
  const value = metadata?.[key];
  if (typeof value === "string" && value.trim()) {
    return value.trim();
  }
  return null;
}

function matchLabeledLine(content: string, labels: string[]): string | null {
  for (const label of labels) {
    const regex = new RegExp(`${label}[：:]\\s*([^\\n]+)`);
    const match = content.match(regex);
    if (match?.[1]?.trim()) {
      return match[1].trim();
    }
  }
  return null;
}

function latestChapterArtifactByKind(
  chapter: ChapterRecord,
  artifacts: ArtifactRecord[],
  kind: string
): ArtifactRecord | null {
  return (
    artifacts
      .filter(
        (artifact) =>
          artifact.kind === kind &&
          artifact.chapter_number === chapter.chapter_number &&
          (artifact.volume_number ?? chapter.volume_number) === chapter.volume_number
      )
      .sort((left, right) => {
        if (right.version !== left.version) {
          return right.version - left.version;
        }
        return new Date(right.created_at).getTime() - new Date(left.created_at).getTime();
      })[0] ?? null
  );
}

export function looksLikeScriptContent(content: string): boolean {
  const lines = content
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .slice(0, 40);
  if (lines.length < 3) {
    return false;
  }
  const cueCount = lines.filter(
    (line) =>
      /^(场次|场景|镜头|内景|外景|转场|旁白|字幕|动作|切换)[：:\s]/.test(line) ||
      /^[\u4e00-\u9fa5A-Za-z0-9·]{1,12}[：:]/.test(line) ||
      /^[【\[].+[】\]]$/.test(line)
  ).length;
  const sceneHeadingCount = lines.filter((line) => /^(?:【[^】]+】|\[[^\]]+\])$/.test(line)).length;
  const dialogueLeadCount = lines.filter((line) => /^[「“‘"]/u.test(line)).length;
  return (
    cueCount >= Math.max(2, Math.ceil(lines.length * 0.35)) ||
    (sceneHeadingCount >= 2 && dialogueLeadCount >= 2) ||
    (sceneHeadingCount >= 1 && cueCount >= 3)
  );
}

export function extractSceneMeta(
  chapter: ChapterRecord,
  brief: ArtifactRecord | null,
  draft: ArtifactRecord | null,
  script: ArtifactRecord | null = null
) {
  const briefContent = brief?.content ?? "";
  const draftContent = draft?.content ?? "";
  const scriptContent = script?.content ?? "";
  return {
    volume: readMetadataText(chapter.metadata, "volume") ?? `第 ${chapter.volume_number} 卷`,
    time:
      readMetadataText(chapter.metadata, "time") ??
      matchLabeledLine(briefContent, ["时间", "时点", "时间线"]) ??
      matchLabeledLine(draftContent, ["时间", "时点", "时间线"]) ??
      matchLabeledLine(scriptContent, ["时间", "时点", "时间线"]) ??
      "待补充",
    location:
      readMetadataText(chapter.metadata, "location") ??
      matchLabeledLine(briefContent, ["地点", "场景", "地理"]) ??
      matchLabeledLine(draftContent, ["地点", "场景", "地理"]) ??
      matchLabeledLine(scriptContent, ["地点", "场景", "地理"]) ??
      "待补充",
    focus:
      matchLabeledLine(briefContent, ["主线冲突", "核心冲突", "章节目标"]) ??
      matchLabeledLine(scriptContent, ["主线冲突", "核心冲突", "章节目标"]) ??
      readMetadataText(chapter.metadata, "focus") ??
      "待补充",
  };
}

export function findChapterArtifacts(chapter: ChapterRecord, artifacts: ArtifactRecord[]) {
  const byId = artifactMap(artifacts);
  const brief = chapter.brief_artifact_id ? byId.get(chapter.brief_artifact_id) ?? null : null;
  const draft = chapter.draft_artifact_id ? byId.get(chapter.draft_artifact_id) ?? null : null;
  const scriptArtifactId =
    typeof chapter.metadata?.script_artifact_id === "string" ? chapter.metadata.script_artifact_id : null;
  const explicitScript = scriptArtifactId ? byId.get(scriptArtifactId) ?? null : null;
  const script = explicitScript ?? latestChapterArtifactByKind(chapter, artifacts, "chapter_script");
  const draftLooksLikeScript = looksLikeScriptContent(draft?.content ?? "");
  const novelDraft = draftLooksLikeScript ? null : draft;
  const scriptDraft = script ?? (draftLooksLikeScript ? draft : null);
  return { brief, draft, novelDraft, scriptDraft, draftLooksLikeScript };
}

export function findChapterForeshadows(chapter: ChapterRecord, foreshadows: ForeshadowEntry[]) {
  return foreshadows.filter((entry) => entry.source_chapter_id === chapter.chapter_id);
}

export function findChapterCharacters(
  chapter: ChapterRecord,
  artifacts: ArtifactRecord[],
  characters: CharacterProfile[]
): CharacterProfile[] {
  const { brief, draft, scriptDraft } = findChapterArtifacts(chapter, artifacts);
  const haystack = `${brief?.content ?? ""}\n${draft?.content ?? ""}\n${scriptDraft?.content ?? ""}`;
  if (!haystack.trim()) {
    return [];
  }
  return characters.filter((character) => haystack.includes(character.name));
}

export function buildCharacterLinks(snapshot: ProjectSnapshot, targetCharacterId: string) {
  const target = snapshot.characters.find((character) => character.character_id === targetCharacterId);
  if (!target) {
    return [];
  }

  const drafts = snapshot.chapters.map((chapter) => ({
    chapter,
    characters: findChapterCharacters(chapter, snapshot.artifacts, snapshot.characters),
  }));

  const relations = new Map<string, { character: CharacterProfile; count: number; chapters: number[] }>();

  for (const draft of drafts) {
    const includesTarget = draft.characters.some((character) => character.character_id === targetCharacterId);
    if (!includesTarget) {
      continue;
    }

    for (const character of draft.characters) {
      if (character.character_id === targetCharacterId) {
        continue;
      }
      const current = relations.get(character.character_id) ?? {
        character,
        count: 0,
        chapters: [],
      };
      current.count += 1;
      current.chapters.push(draft.chapter.chapter_number);
      relations.set(character.character_id, current);
    }
  }

  return Array.from(relations.values()).sort((left, right) => right.count - left.count);
}

export function chapterLabel(chapter: ChapterRecord): string {
  return `第 ${chapter.chapter_number} 章`;
}

export function artifactDisplayName(kind: string): string {
  const mapping: Record<string, string> = {
    outline: "故事大纲",
    chapter_plan: "章节计划",
    director_notes: "导演笔记",
    chapter_brief: "章节 brief",
    chapter_script: "剧本稿",
    chapter_draft: "章节草稿",
  };
  return mapping[kind] ?? kind;
}

export function canonStatusLabel(status: string): string {
  if (status === "approved") {
    return "已确认";
  }
  if (status === "proposed") {
    return "待确认";
  }
  return status;
}
