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
    .sort((left, right) => right.version - left.version)[0] ?? null;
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

export function extractSceneMeta(chapter: ChapterRecord, brief: ArtifactRecord | null, draft: ArtifactRecord | null) {
  const briefContent = brief?.content ?? "";
  const draftContent = draft?.content ?? "";
  return {
    volume: readMetadataText(chapter.metadata, "volume") ?? `第 ${chapter.volume_number} 卷`,
    time:
      readMetadataText(chapter.metadata, "time") ??
      matchLabeledLine(briefContent, ["时间", "时点", "时间线"]) ??
      matchLabeledLine(draftContent, ["时间", "时点", "时间线"]) ??
      "待补充",
    location:
      readMetadataText(chapter.metadata, "location") ??
      matchLabeledLine(briefContent, ["地点", "场景", "地理"]) ??
      matchLabeledLine(draftContent, ["地点", "场景", "地理"]) ??
      "待补充",
    focus:
      matchLabeledLine(briefContent, ["主线冲突", "核心冲突", "章节目标"]) ??
      readMetadataText(chapter.metadata, "focus") ??
      "待补充",
  };
}

export function findChapterArtifacts(chapter: ChapterRecord, artifacts: ArtifactRecord[]) {
  const byId = artifactMap(artifacts);
  const brief = chapter.brief_artifact_id ? byId.get(chapter.brief_artifact_id) ?? null : null;
  const draft = chapter.draft_artifact_id ? byId.get(chapter.draft_artifact_id) ?? null : null;
  return { brief, draft };
}

export function findChapterForeshadows(chapter: ChapterRecord, foreshadows: ForeshadowEntry[]) {
  return foreshadows.filter((entry) => entry.source_chapter_id === chapter.chapter_id);
}

export function findChapterCharacters(
  chapter: ChapterRecord,
  artifacts: ArtifactRecord[],
  characters: CharacterProfile[]
): CharacterProfile[] {
  const { brief, draft } = findChapterArtifacts(chapter, artifacts);
  const haystack = `${brief?.content ?? ""}\n${draft?.content ?? ""}`;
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
    chapter_brief: "章节 brief",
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
