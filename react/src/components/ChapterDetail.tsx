import { useMutation } from "@tanstack/react-query";
import {
  BookOpenText,
  CalendarClock,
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

import { generateNextChapter } from "@/lib/api";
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
import { ScrollArea } from "./ui/scroll-area";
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
  const [detailTab, setDetailTab] = useState<"content" | "status">("content");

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

  const { brief, draft } = findChapterArtifacts(activeChapter, snapshot.artifacts);
  const sceneMeta = extractSceneMeta(activeChapter, brief, draft);
  const chapterCharacters = findChapterCharacters(activeChapter, snapshot.artifacts, snapshot.characters);
  const chapterForeshadows = findChapterForeshadows(activeChapter, snapshot.foreshadows);
  const selectedCharacter =
    snapshot.characters.find((item) => item.character_id === selectedCharacterId) ?? null;
  const selectedCharacterLinks = selectedCharacterId
    ? buildCharacterLinks(snapshot, selectedCharacterId)
    : [];

  return (
    <div className="grid min-h-[74vh] gap-5 xl:grid-cols-[248px_minmax(0,1fr)]">
      <aside className="panel-border min-h-0 overflow-hidden rounded-[28px] bg-white">
        <div className="flex items-center justify-between border-b border-border px-5 py-4">
          <div>
            <div className="text-sm font-semibold">章节列表</div>
            <div className="mt-1 text-xs text-muted-foreground">左侧选章，右侧查看正文或状态</div>
          </div>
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
        </div>
        <ScrollArea className="h-[calc(74vh-4.5rem)] px-3 py-3">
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
        </ScrollArea>
      </aside>

      <section className="panel-border min-h-0 overflow-hidden rounded-[30px] bg-white">
        <div className="border-b border-border px-6 py-5">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
            <div>
              <div className="text-xs uppercase tracking-[0.18em] text-muted-foreground">
                {chapterLabel(activeChapter)}
              </div>
              <h2 className="mt-2 font-serif text-4xl font-semibold">{activeChapter.title}</h2>
            </div>
            <div className="flex flex-wrap gap-2">
              <Badge variant="outline">{activeChapter.status}</Badge>
              <Badge variant="outline">{sceneMeta.volume}</Badge>
              <Badge variant="outline">{formatDate(activeChapter.updated_at)}</Badge>
            </div>
          </div>
        </div>

        <Tabs value={detailTab} onValueChange={(value) => setDetailTab(value as "content" | "status")} className="flex h-full min-h-[64vh] flex-col">
          <div className="flex items-center justify-end border-b border-border px-6 py-4">
            <TabsList className="grid w-[280px] grid-cols-2 bg-accent/60">
              <TabsTrigger value="content">正文</TabsTrigger>
              <TabsTrigger value="status">章节状态</TabsTrigger>
            </TabsList>
          </div>

          <TabsContent value="content" className="min-h-0 flex-1">
            <ScrollArea className="h-[calc(74vh-10rem)] px-6 py-6">
              <div className="mx-auto max-w-4xl space-y-5">
                <div className="rounded-[28px] border border-border bg-white px-8 py-8">
                  <div className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
                    <BookOpenText className="size-4 text-primary" />
                    正文 / 草稿
                  </div>
                  <div className="story-prose mt-6 whitespace-pre-wrap text-[17px] leading-[2.15] text-foreground">
                    {draft?.content ?? "这一章还没有正文草稿，可以点击“下一章”继续推进。"}
                  </div>
                </div>
              </div>
            </ScrollArea>
          </TabsContent>

          <TabsContent value="status" className="min-h-0 flex-1">
            <ScrollArea className="h-[calc(74vh-10rem)] px-6 py-6">
              <div className="space-y-6">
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
                      {draft ? "草稿已生成" : brief ? "已有 brief" : "待补充"}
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
                          暂未从 brief 或草稿中识别到角色出场记录。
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
            </ScrollArea>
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
