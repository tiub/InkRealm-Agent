import { useMutation } from "@tanstack/react-query";
import {
  BookOpenText,
  CalendarClock,
  CircleAlert,
  Compass,
  GitBranch,
  LoaderCircle,
  MapPinned,
  ScrollText,
  Sparkles,
  Users,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { generateNextChapter, novelizeChapter } from "@/lib/api";
import {
  buildCharacterLinks,
  chapterLabel,
  extractSceneMeta,
  findChapterArtifacts,
  findChapterCharacters,
  findChapterForeshadows,
  formatDate,
} from "@/lib/story";
import type { ProjectSnapshot } from "@/lib/types";
import CharacterDetailPanel from "./CharacterDetailPanel";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./ui/tabs";

interface ChapterDetailProps {
  projectId: string;
  snapshot: ProjectSnapshot;
  activeChapterId: string | null;
  onChapterChange: (chapterId: string) => void;
  onSnapshotChange: (snapshot: ProjectSnapshot) => void;
}

const ChapterDetail = ({
  projectId,
  snapshot,
  activeChapterId,
  onChapterChange,
  onSnapshotChange,
}: ChapterDetailProps) => {
  const [selectedCharacterId, setSelectedCharacterId] = useState<string | null>(null);
  const [detailTab, setDetailTab] = useState<"novel" | "script" | "status">("novel");

  const chapterMutation = useMutation({
    mutationFn: () => generateNextChapter(projectId),
    onSuccess: (nextSnapshot) => {
      onSnapshotChange(nextSnapshot);
      toast.success("新章节已经生成并写入项目");
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });
  const novelizeMutation = useMutation({
    mutationFn: () => novelizeChapter(projectId, activeChapter.chapter_id),
    onSuccess: (nextSnapshot) => {
      onSnapshotChange(nextSnapshot);
      toast.success("已生成小说正文，并保留剧本稿。");
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });

  const chapters = useMemo(
    () => [...snapshot.chapters].sort((left, right) => left.chapter_number - right.chapter_number),
    [snapshot.chapters]
  );

  useEffect(() => {
    if (!chapters.length) {
      return;
    }
    if (activeChapterId && chapters.some((chapter) => chapter.chapter_id === activeChapterId)) {
      return;
    }
    onChapterChange(chapters[0].chapter_id);
  }, [activeChapterId, chapters, onChapterChange]);

  const activeChapter =
    chapters.find((chapter) => chapter.chapter_id === activeChapterId) ?? chapters[0] ?? null;

  if (!activeChapter) {
    return (
      <div className="panel-border rounded-[28px] bg-white p-8">
        <div className="rounded-[24px] border border-dashed border-border px-6 py-16 text-center text-sm text-muted-foreground">
          还没有章节，先去频道讨论推进大纲，或直接生成第一章。
        </div>
      </div>
    );
  }

  const { brief, draft, novelDraft, scriptDraft, draftLooksLikeScript } = findChapterArtifacts(
    activeChapter,
    snapshot.artifacts
  );
  const sceneMeta = extractSceneMeta(activeChapter, brief, draft, scriptDraft);
  const chapterCharacters = findChapterCharacters(activeChapter, snapshot.artifacts, snapshot.characters);
  const chapterForeshadows = findChapterForeshadows(activeChapter, snapshot.foreshadows);
  const selectedCharacter =
    snapshot.characters.find((item) => item.character_id === selectedCharacterId) ?? null;
  const selectedCharacterLinks = selectedCharacterId
    ? buildCharacterLinks(snapshot, selectedCharacterId)
    : [];
  const scriptDerivedFromDraft = Boolean(scriptDraft && draft && scriptDraft.artifact_id === draft.artifact_id);
  const showNovelTab = Boolean(novelDraft) || !scriptDraft;
  const showScriptTab = Boolean(scriptDraft);
  const tabGridClass =
    showNovelTab && showScriptTab ? "max-w-[460px] grid-cols-3" : "max-w-[320px] grid-cols-2";

  useEffect(() => {
    if (detailTab === "novel" && !showNovelTab) {
      if (showScriptTab) {
        setDetailTab("script");
        return;
      }
      setDetailTab("status");
      return;
    }
    if (detailTab === "script" && !showScriptTab) {
      setDetailTab(showNovelTab ? "novel" : "status");
    }
  }, [detailTab, showNovelTab, showScriptTab]);

  const showNextChapterAction = snapshot.workflow.can_generate_chapter;
  const nextChapterBlockingMessage =
    snapshot.workflow.chapter_gate.blocking_message ??
    (showNextChapterAction ? null : "当前还有阶段前置未完成，暂时不能生成下一章。");

  return (
    <div className="grid h-full min-h-0 gap-5 xl:grid-cols-[248px_minmax(0,1fr)]">
      <aside className="panel-border min-h-0 overflow-hidden rounded-[28px] bg-white">
        <div className="flex items-center justify-between border-b border-border px-5 py-4">
          <div>
            <div className="text-sm font-semibold">章节列表</div>
            <div className="mt-1 text-xs text-muted-foreground">左侧选章，右侧查看正文或状态</div>
            {nextChapterBlockingMessage ? (
              <div className="mt-2 flex items-start gap-2 text-xs text-amber-700">
                <CircleAlert className="mt-0.5 size-3.5 shrink-0" />
                <span>{nextChapterBlockingMessage}</span>
              </div>
            ) : null}
          </div>
          {showNextChapterAction ? (
            <Button size="sm" onClick={() => chapterMutation.mutate()} disabled={chapterMutation.isPending}>
              {chapterMutation.isPending ? (
                <>
                  <LoaderCircle className="mr-2 size-4 animate-spin" />
                  生成中
                </>
              ) : (
                <>
                  <Sparkles className="mr-2 size-4" />
                  下一章
                </>
              )}
            </Button>
          ) : null}
        </div>
        <div className="h-[calc(100%-4.5rem)] overflow-y-auto px-3 py-3">
          <div className="space-y-2.5">
            {chapters.map((chapter) => {
              const active = chapter.chapter_id === activeChapter.chapter_id;
              return (
                <button
                  key={chapter.chapter_id}
                  className={`w-full rounded-[22px] border px-4 py-4 text-left transition ${
                    active
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-border bg-accent/35 hover:border-primary/35 hover:bg-white"
                  }`}
                  onClick={() => onChapterChange(chapter.chapter_id)}
                  type="button"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="text-xs uppercase tracking-[0.18em]">{chapterLabel(chapter)}</div>
                      <div className="mt-2 text-base font-semibold">{chapter.title}</div>
                    </div>
                    <Badge variant={active ? "secondary" : "outline"}>{chapter.status}</Badge>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </aside>

      <section className="panel-border flex min-h-0 flex-col overflow-hidden rounded-[30px] bg-white">
        <div className="border-b border-border px-6 py-5">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
            <div>
              <div className="text-xs uppercase tracking-[0.18em] text-muted-foreground">
                {chapterLabel(activeChapter)}
              </div>
              <h2 className="mt-2 font-serif text-4xl font-semibold">{activeChapter.title}</h2>
            </div>
            <div className="flex flex-wrap gap-2">
              {scriptDraft && !novelDraft ? (
                <Button variant="outline" size="sm" onClick={() => novelizeMutation.mutate()} disabled={novelizeMutation.isPending}>
                  {novelizeMutation.isPending ? (
                    <>
                      <LoaderCircle className="mr-2 size-4 animate-spin" />
                      转换中
                    </>
                  ) : (
                    <>
                      <BookOpenText className="mr-2 size-4" />
                      转成小说正文
                    </>
                  )}
                </Button>
              ) : null}
              <Badge variant="outline">{activeChapter.status}</Badge>
              <Badge variant="outline">{sceneMeta.volume}</Badge>
              <Badge variant="outline">{formatDate(activeChapter.updated_at)}</Badge>
            </div>
          </div>
        </div>

        <Tabs
          value={detailTab}
          onValueChange={(value) => setDetailTab(value as "novel" | "script" | "status")}
          className="flex min-h-0 flex-1 flex-col"
        >
          <div className="flex items-center justify-end border-b border-border px-6 py-4">
            <TabsList className={`grid w-full bg-accent/60 ${tabGridClass}`}>
              {showNovelTab ? <TabsTrigger value="novel">小说正文</TabsTrigger> : null}
              {showScriptTab ? <TabsTrigger value="script">剧本稿</TabsTrigger> : null}
              <TabsTrigger value="status">章节状态</TabsTrigger>
            </TabsList>
          </div>

          <TabsContent value="novel" className="min-h-0 flex-1 overflow-y-auto px-6 py-6">
            <div className="mx-auto w-full max-w-[68rem] space-y-5 pb-8">
              <div className="surface-gradient rounded-[30px] border border-border/80 bg-white/90 px-6 py-8 sm:px-8 lg:px-12">
                <div className="flex flex-wrap items-center gap-2 text-sm font-medium text-muted-foreground">
                  <BookOpenText className="size-4 text-primary" />
                  小说正文
                  {scriptDraft ? <Badge variant="outline">已保留剧本稿</Badge> : null}
                </div>
                {novelDraft ? (
                  <div className="story-prose mt-6 whitespace-pre-wrap text-[17px] leading-[2.15] text-foreground">
                    {novelDraft.content}
                  </div>
                ) : (
                  <div className="mt-6 rounded-[24px] border border-amber-200 bg-amber-50/80 p-5 text-sm leading-7 text-amber-900">
                    {draftLooksLikeScript || scriptDraft
                      ? "当前这一章还没有独立保存的小说正文，现有内容更接近剧本稿。后续生成会优先把剧本稿与小说正文分开保存。"
                      : "这一章还没有小说正文，可以点击“下一章”继续推进。"}
                  </div>
                )}
              </div>
            </div>
          </TabsContent>

          <TabsContent value="script" className="min-h-0 flex-1 overflow-y-auto px-6 py-6">
            <div className="mx-auto w-full max-w-[68rem] space-y-5 pb-8">
              <div className="rounded-[30px] border border-border/80 bg-[#fbf8f3] px-6 py-8 sm:px-8 lg:px-12">
                <div className="flex flex-wrap items-center gap-2 text-sm font-medium text-muted-foreground">
                  <ScrollText className="size-4 text-primary" />
                  剧本稿
                  <Badge variant="outline">{scriptDerivedFromDraft ? "从当前草稿识别" : "独立产物"}</Badge>
                </div>
                {scriptDraft ? (
                  <div className="mt-6 whitespace-pre-wrap text-[15px] leading-8 text-foreground">
                    {scriptDraft.content}
                  </div>
                ) : (
                  <div className="mt-6 rounded-[24px] border border-dashed border-border p-5 text-sm leading-7 text-muted-foreground">
                    这一章暂时还没有单独保存的剧本稿。
                  </div>
                )}
              </div>
            </div>
          </TabsContent>

          <TabsContent value="status" className="min-h-0 flex-1 overflow-y-auto px-6 py-6">
            <div className="space-y-6 pb-8">
              <div className="grid gap-4 xl:grid-cols-4">
                <div className="rounded-[24px] border border-border bg-accent/35 p-5">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <MapPinned className="size-4 text-primary" />
                    地点
                  </div>
                  <div className="mt-4 text-sm leading-7 text-muted-foreground">{sceneMeta.location}</div>
                </div>
                <div className="rounded-[24px] border border-border bg-accent/35 p-5">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <CalendarClock className="size-4 text-primary" />
                    时间
                  </div>
                  <div className="mt-4 text-sm leading-7 text-muted-foreground">{sceneMeta.time}</div>
                </div>
                <div className="rounded-[24px] border border-border bg-accent/35 p-5">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <Compass className="size-4 text-primary" />
                    章节焦点
                  </div>
                  <div className="mt-4 text-sm leading-7 text-muted-foreground">{sceneMeta.focus}</div>
                </div>
                <div className="rounded-[24px] border border-border bg-accent/35 p-5">
                  <div className="text-sm font-medium">素材状态</div>
                  <div className="mt-4 text-sm leading-7 text-muted-foreground">
                    {novelDraft ? "小说正文已生成" : scriptDraft ? "已有剧本稿" : brief ? "已有 brief" : "待补充"}
                  </div>
                </div>
              </div>

              {brief ? (
                <div className="rounded-[24px] border border-border bg-accent/30 p-5">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <ScrollText className="size-4 text-primary" />
                    章节 brief
                  </div>
                  <div className="mt-4 whitespace-pre-wrap text-sm leading-8 text-muted-foreground">
                    {brief.content}
                  </div>
                </div>
              ) : null}

              <div className="grid gap-6 xl:grid-cols-[1fr_0.95fr]">
                <section className="space-y-4">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <Users className="size-4 text-primary" />
                    出场角色状态
                  </div>
                  <div className="space-y-3">
                    {chapterCharacters.length ? (
                      chapterCharacters.map((character) => (
                        <button
                          key={character.character_id}
                          className="w-full rounded-[24px] border border-border bg-white p-5 text-left transition hover:border-primary/35"
                          onClick={() => setSelectedCharacterId(character.character_id)}
                          type="button"
                        >
                          <div className="flex items-center justify-between gap-3">
                            <div>
                              <div className="font-semibold">{character.name}</div>
                              <div className="mt-1 text-xs text-muted-foreground">{character.role}</div>
                            </div>
                            <Badge variant="outline">{character.status}</Badge>
                          </div>
                          <div className="mt-3 text-sm leading-7 text-muted-foreground">{character.summary}</div>
                        </button>
                      ))
                    ) : (
                      <div className="rounded-[24px] border border-dashed border-border p-5 text-sm text-muted-foreground">
                        暂未从 brief、剧本稿或正文中识别到角色出场记录。
                      </div>
                    )}
                  </div>
                </section>

                <section className="space-y-4">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <GitBranch className="size-4 text-primary" />
                    伏笔与推进
                  </div>
                  <div className="space-y-3">
                    {chapterForeshadows.length ? (
                      chapterForeshadows.map((entry) => (
                        <div key={entry.foreshadow_id} className="rounded-[24px] border border-border bg-white p-5">
                          <div className="flex items-center justify-between gap-3">
                            <div className="font-semibold">{entry.title}</div>
                            <Badge variant="outline">{entry.status}</Badge>
                          </div>
                          <div className="mt-3 text-sm leading-7 text-muted-foreground">
                            埋设：{entry.setup}
                          </div>
                          <div className="mt-2 text-sm leading-7 text-muted-foreground">
                            计划回收：{entry.payoff_target}
                          </div>
                        </div>
                      ))
                    ) : (
                      <div className="rounded-[24px] border border-dashed border-border p-5 text-sm text-muted-foreground">
                        这一章暂时还没有挂接伏笔记录。
                      </div>
                    )}
                  </div>
                </section>
              </div>

            </div>
          </TabsContent>
        </Tabs>
      </section>

      <CharacterDetailPanel
        open={Boolean(selectedCharacter)}
        character={selectedCharacter}
        links={selectedCharacterLinks}
        onOpenChange={(open) => {
          if (!open) {
            setSelectedCharacterId(null);
          }
        }}
      />
    </div>
  );
};

export default ChapterDetail;
