import { useMutation } from "@tanstack/react-query";
import {
  BookOpenText,
  Compass,
  GitBranch,
  MapPinned,
  ScanSearch,
  ShieldAlert,
  Sparkles,
  Users,
} from "lucide-react";
import { useDeferredValue, useMemo, useState } from "react";
import { toast } from "sonner";

import { reviewStory } from "@/lib/api";
import {
  artifactDisplayName,
  canonStatusLabel,
  chapterLabel,
  formatDate,
  groupCanonByCategory,
  latestArtifactByKind,
  resolveNextChapterPreparation,
  roomByChainId,
} from "@/lib/story";
import type { ProjectSnapshot, Room } from "@/lib/types";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { ScrollArea } from "./ui/scroll-area";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./ui/tabs";

interface ProjectOverviewProps {
  snapshot: ProjectSnapshot;
  onJumpToRoom: (stage: string) => Promise<void>;
  onJumpToChapter: (chapterId: string) => void;
  onSnapshotChange: (snapshot: ProjectSnapshot) => void;
}

const ProjectOverview = ({
  snapshot,
  onJumpToRoom,
  onJumpToChapter,
  onSnapshotChange,
}: ProjectOverviewProps) => {
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search.trim());
  const roomMap = useMemo(() => roomByChainId(snapshot.rooms), [snapshot.rooms]);
  const roomStageMap = useMemo(
    () => new Map(snapshot.rooms.map((room) => [room.stage, room])),
    [snapshot.rooms]
  );
  const latestOutline = latestArtifactByKind(snapshot.artifacts, "outline");
  const nextChapterPreparation = useMemo(() => resolveNextChapterPreparation(snapshot), [snapshot]);
  const visiblePublicMaterials = useMemo(
    () => (snapshot.public_materials ?? []).filter((material) => material.status !== "archived"),
    [snapshot.public_materials]
  );
  const groupedCanon = useMemo(() => groupCanonByCategory(snapshot.canon_entries), [snapshot.canon_entries]);
  const rankedAgents = useMemo(
    () => [...snapshot.summary.agent_health].sort((left, right) => right.quality_score - left.quality_score),
    [snapshot.summary.agent_health]
  );

  const filteredCanon = useMemo(() => {
    if (!deferredSearch) {
      return snapshot.canon_entries;
    }
    return snapshot.canon_entries.filter((entry) =>
      `${entry.title} ${entry.content} ${entry.category}`.includes(deferredSearch)
    );
  }, [deferredSearch, snapshot.canon_entries]);

  const storyReviewMutation = useMutation({
    mutationFn: () => reviewStory(snapshot.project.project_id),
    onSuccess: (result) => {
      onSnapshotChange(result.snapshot);
      toast.success("一致性复盘已完成");
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });

  const sourceRoomLabel = (room: Room) => `来源频道 ${room.title}`;

  return (
    <div className="grid min-h-[70vh] gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
      <section className="panel-border min-h-0 rounded-[28px] bg-white">
        <div className="border-b border-border px-6 py-5">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <h2 className="text-2xl font-semibold">项目概览</h2>
              <p className="mt-2 text-sm leading-7 text-muted-foreground">
                在这里看大纲、设定来源、角色和伏笔，以及当前长篇的一致性状态。
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <Button variant="outline" onClick={() => storyReviewMutation.mutate()}>
                <ShieldAlert className="mr-2 size-4" />
                运行一致性复盘
              </Button>
            </div>
          </div>
        </div>

        <Tabs defaultValue="outline" className="flex h-full min-h-[62vh] flex-col">
          <div className="border-b border-border px-6 py-4">
            <TabsList className="grid w-full grid-cols-4 bg-accent/60">
              <TabsTrigger value="outline">大纲</TabsTrigger>
              <TabsTrigger value="canon">设定与来源</TabsTrigger>
              <TabsTrigger value="cast">角色与伏笔</TabsTrigger>
              <TabsTrigger value="assets">资产与链路</TabsTrigger>
            </TabsList>
          </div>

          <TabsContent value="outline" className="min-h-0 flex-1">
            <ScrollArea className="h-[calc(70vh-10rem)] px-6 py-6">
              <div className="space-y-6">
                <div className="rounded-[24px] border border-border bg-accent/40 p-5">
                  <div className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
                    <BookOpenText className="size-4 text-primary" />
                    最新故事大纲
                  </div>
                  <div className="mt-4 rounded-[20px] bg-white p-5">
                    {latestOutline ? (
                      <>
                        <div className="flex items-center justify-between">
                          <div>
                            <div className="font-semibold">{latestOutline.title}</div>
                            <div className="mt-1 text-xs text-muted-foreground">
                              v{latestOutline.version} · {formatDate(latestOutline.created_at)}
                            </div>
                          </div>
                          {latestOutline.source_chain_id ? (
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => {
                                const sourceRoom = roomMap.get(latestOutline.source_chain_id ?? "");
                                if (sourceRoom) {
                                  onJumpToRoom(sourceRoom.stage);
                                }
                              }}
                            >
                              前往来源频道
                            </Button>
                          ) : null}
                        </div>
                        <div className="story-prose mt-5 whitespace-pre-wrap text-[15px] leading-8 text-foreground">
                          {latestOutline.content}
                        </div>
                      </>
                    ) : (
                      <div className="rounded-[20px] border border-dashed border-border p-6 text-sm leading-7 text-muted-foreground">
                        目前还没有正式大纲。你可以去阶段一或阶段二频道继续推进设定和细纲。
                      </div>
                    )}
                  </div>
                </div>

                <div className="rounded-[24px] border border-border bg-white p-5">
                  <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                    <div>
                      <div className="text-sm font-medium text-foreground">下一章筹备状态</div>
                      <div className="mt-2 text-sm leading-7 text-muted-foreground">
                        当前系统推进细纲时，直接读取频道产物里的 `outline / chapter_plan / director_notes`。
                        公共资料会被当作补充上下文，但不是当前这道门槛的硬前置。
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="outline">目标章节 第 {nextChapterPreparation.targetChapterNumber} 章</Badge>
                      <Badge variant="outline">公共资料 {visiblePublicMaterials.length} 条</Badge>
                    </div>
                  </div>

                  <div className="mt-4 grid gap-3 lg:grid-cols-3">
                    {nextChapterPreparation.items.map((item) => {
                      const sourceRoom = item.artifact?.room_stage ? roomStageMap.get(item.artifact.room_stage) : null;
                      return (
                        <div key={item.kind} className="rounded-[20px] border border-border bg-accent/20 p-4">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="text-sm font-medium text-foreground">{artifactDisplayName(item.kind)}</div>
                            <Badge variant="outline">
                              {item.artifact ? (item.usesFallback ? "使用通用回退" : "已就绪") : "缺失"}
                            </Badge>
                          </div>
                          {item.artifact ? (
                            <>
                              <div className="mt-3 text-sm font-medium text-foreground">{item.artifact.title}</div>
                              <div className="mt-2 flex flex-wrap gap-2 text-xs text-muted-foreground">
                                {sourceRoom ? (
                                  <button
                                    className="rounded-full border border-border bg-white px-2.5 py-1 transition hover:border-primary/35 hover:text-foreground"
                                    onClick={() => onJumpToRoom(sourceRoom.stage)}
                                    type="button"
                                  >
                                    来源频道 {sourceRoom.title}
                                  </button>
                                ) : null}
                                <span>{formatDate(item.artifact.created_at)}</span>
                              </div>
                              <div className="mt-3 line-clamp-4 text-sm leading-7 text-muted-foreground">
                                {item.artifact.content}
                              </div>
                            </>
                          ) : (
                            <div className="mt-3 rounded-[18px] border border-dashed border-border bg-white/80 px-3 py-4 text-sm leading-6 text-muted-foreground">
                              当前还没有这类筹备产物，因此这一层仍然不能视为完成。
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>

                  <div className="mt-4 rounded-[20px] border border-dashed border-border bg-accent/10 p-4">
                    <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">公共资料提示</div>
                    {visiblePublicMaterials.length ? (
                      <div className="mt-3 grid gap-2 md:grid-cols-2">
                        {visiblePublicMaterials.slice(0, 4).map((material) => (
                          <div key={material.material_id} className="rounded-[16px] border border-border bg-white px-3 py-3">
                            <div className="flex items-center justify-between gap-2">
                              <div className="min-w-0 truncate text-sm font-medium text-foreground">{material.title}</div>
                              <Badge variant="outline">{material.status}</Badge>
                            </div>
                            <div className="mt-1 text-xs text-muted-foreground">
                              {material.room_stage} · v{material.current_version}
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="mt-3 text-sm leading-7 text-muted-foreground">
                        当前公共资料区还是空的。这不代表频道内没有大纲或章节计划，只表示这些内容还没有经过发布流沉淀到全项目共享层。
                      </div>
                    )}
                  </div>
                </div>

                <div className="grid gap-4 md:grid-cols-3">
                  {snapshot.rooms.map((room) => (
                    <button
                      key={room.room_id}
                      className="rounded-[24px] border border-border bg-white p-5 text-left transition hover:-translate-y-0.5 hover:border-primary/40"
                      onClick={() => onJumpToRoom(room.stage)}
                      type="button"
                    >
                      <div className="text-xs uppercase tracking-[0.18em] text-muted-foreground">{room.stage}</div>
                      <div className="mt-3 font-semibold">{room.title}</div>
                      <div className="mt-2 text-sm leading-7 text-muted-foreground">{room.description}</div>
                      <div className="mt-4 inline-flex rounded-full bg-accent px-3 py-1 text-xs text-muted-foreground">
                        频道主 {room.owner_agent_label}
                      </div>
                    </button>
                  ))}
                </div>
                </div>
              </ScrollArea>
          </TabsContent>

          <TabsContent value="canon" className="min-h-0 flex-1">
            <div className="flex h-full min-h-0 flex-col">
              <div className="px-6 pt-5">
              <Input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="搜索设定标题、分类或内容"
              />
              </div>
              <ScrollArea className="min-h-0 flex-1 px-6 py-6">
              <div className="space-y-6">
                {Object.entries(groupedCanon).map(([category]) => {
                  const items = filteredCanon.filter((entry) => entry.category === category);
                  if (!items.length) {
                    return null;
                  }
                  return (
                    <section key={category} className="space-y-3">
                      <div className="flex items-center gap-2 text-sm font-medium">
                        <Compass className="size-4 text-primary" />
                        {category}
                      </div>
                      <div className="space-y-3">
                        {items.map((entry) => {
                          const sourceRoom = roomMap.get(entry.source_chain_id ?? "");
                          return (
                            <div key={entry.canon_id} className="rounded-[24px] border border-border bg-white p-5">
                              <div className="flex flex-wrap items-center gap-2">
                                <Badge variant="outline">{canonStatusLabel(entry.status)}</Badge>
                                <Badge variant="outline">v{entry.version}</Badge>
                                {sourceRoom ? (
                                  <Button
                                    variant="outline"
                                    size="sm"
                                    title={`${sourceRoom.title} · ${sourceRoom.stage}`}
                                    onClick={() => onJumpToRoom(sourceRoom.stage)}
                                  >
                                    {sourceRoomLabel(sourceRoom)}
                                  </Button>
                                ) : entry.source_chain_id ? (
                                  <Badge variant="outline">来源链 {entry.source_chain_id}</Badge>
                                ) : null}
                              </div>
                              <div className="mt-3 text-lg font-semibold">{entry.title}</div>
                              <div className="mt-3 text-sm leading-7 text-muted-foreground">{entry.content}</div>
                            </div>
                          );
                        })}
                      </div>
                    </section>
                  );
                })}
              </div>
            </ScrollArea>
            </div>
          </TabsContent>

          <TabsContent value="cast" className="min-h-0 flex-1">
            <ScrollArea className="h-[calc(70vh-10rem)] px-6 py-6">
              <div className="grid gap-6 xl:grid-cols-[1fr_0.9fr]">
                <section className="space-y-4">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <Users className="size-4 text-primary" />
                    角色档案
                  </div>
                  <div className="space-y-3">
                    {snapshot.characters.length ? (
                      snapshot.characters.map((character) => (
                        <div key={character.character_id} className="rounded-[24px] border border-border bg-white p-5">
                          <div className="flex items-center justify-between gap-3">
                            <div>
                              <div className="text-lg font-semibold">{character.name}</div>
                              <div className="mt-1 text-xs text-muted-foreground">{character.role}</div>
                            </div>
                            <Badge variant="outline">{character.status}</Badge>
                          </div>
                          <div className="mt-3 text-sm leading-7 text-muted-foreground">{character.summary}</div>
                        </div>
                      ))
                    ) : (
                      <div className="rounded-[24px] border border-dashed border-border p-6 text-sm text-muted-foreground">
                        当前还没有角色档案。
                      </div>
                    )}
                  </div>
                </section>

                <section className="space-y-4">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <GitBranch className="size-4 text-primary" />
                    伏笔与回收
                  </div>
                  <div className="space-y-3">
                    {snapshot.foreshadows.length ? (
                      snapshot.foreshadows.map((entry) => (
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
                          {entry.source_chapter_id ? (
                            <Button
                              variant="outline"
                              size="sm"
                              className="mt-4"
                              onClick={() => onJumpToChapter(entry.source_chapter_id!)}
                            >
                              前往来源章节
                            </Button>
                          ) : null}
                        </div>
                      ))
                    ) : (
                      <div className="rounded-[24px] border border-dashed border-border p-6 text-sm text-muted-foreground">
                        当前还没有伏笔记录。
                      </div>
                    )}
                  </div>
                </section>
              </div>
            </ScrollArea>
          </TabsContent>

          <TabsContent value="assets" className="min-h-0 flex-1">
            <ScrollArea className="h-[calc(70vh-10rem)] px-6 py-6">
              <div className="space-y-4">
                {snapshot.artifacts.map((artifact) => {
                  const sourceRoom = roomMap.get(artifact.source_chain_id ?? "");
                  const chapterNumber = Number(artifact.metadata.chapter_number ?? 0);
                  const targetChapter = chapterNumber
                    ? snapshot.chapters.find((chapter) => chapter.chapter_number === chapterNumber)
                    : null;
                  return (
                    <div key={artifact.artifact_id} className="rounded-[24px] border border-border bg-white p-5">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant="outline">{artifactDisplayName(artifact.kind)}</Badge>
                        <Badge variant="outline">v{artifact.version}</Badge>
                        <Badge variant="outline">{artifact.created_by}</Badge>
                      </div>
                      <div className="mt-3 flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <div className="text-lg font-semibold">{artifact.title}</div>
                          <div className="mt-1 text-xs text-muted-foreground">{formatDate(artifact.created_at)}</div>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          {sourceRoom ? (
                            <Button
                              variant="outline"
                              size="sm"
                              title={`${sourceRoom.title} · ${sourceRoom.stage}`}
                              onClick={() => onJumpToRoom(sourceRoom.stage)}
                            >
                              来源频道
                            </Button>
                          ) : null}
                          {targetChapter ? (
                            <Button variant="outline" size="sm" onClick={() => onJumpToChapter(targetChapter.chapter_id)}>
                              {chapterLabel(targetChapter)}
                            </Button>
                          ) : null}
                        </div>
                      </div>
                      <div className="mt-4 line-clamp-6 text-sm leading-7 text-muted-foreground">{artifact.content}</div>
                    </div>
                  );
                })}
              </div>
            </ScrollArea>
          </TabsContent>
        </Tabs>
      </section>

      <aside className="space-y-5">
        <div className="panel-border rounded-[28px] bg-white p-6">
          <div className="text-xs uppercase tracking-[0.18em] text-muted-foreground">当前状态</div>
          <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-1">
            <div className="rounded-[20px] bg-accent/45 p-4">
              <div className="text-xs text-muted-foreground">已确认设定</div>
              <div className="mt-2 text-3xl font-semibold">{snapshot.summary.canon.approved}</div>
            </div>
            <div className="rounded-[20px] bg-accent/45 p-4">
              <div className="text-xs text-muted-foreground">章节数</div>
              <div className="mt-2 text-3xl font-semibold">{snapshot.summary.consistency.chapters}</div>
            </div>
            <div className="rounded-[20px] bg-accent/45 p-4">
              <div className="text-xs text-muted-foreground">角色档案</div>
              <div className="mt-2 text-3xl font-semibold">{snapshot.summary.consistency.characters}</div>
            </div>
            <div className="rounded-[20px] bg-accent/45 p-4">
              <div className="text-xs text-muted-foreground">未回收伏笔</div>
              <div className="mt-2 text-3xl font-semibold">{snapshot.summary.consistency.open_foreshadows}</div>
            </div>
          </div>
        </div>

        <div className="panel-border rounded-[28px] bg-white p-6">
          <div className="flex items-center gap-2 text-sm font-medium">
            <ScanSearch className="size-4 text-primary" />
            一致性观察
          </div>
          <div className="mt-4 space-y-3">
            {snapshot.summary.consistency.warnings.length ? (
              snapshot.summary.consistency.warnings.map((warning) => (
                <div key={warning} className="rounded-[20px] border border-amber-200 bg-amber-50 p-4 text-sm leading-7 text-amber-900">
                  {warning}
                </div>
              ))
            ) : (
              <div className="rounded-[20px] border border-emerald-200 bg-emerald-50 p-4 text-sm leading-7 text-emerald-900">
                当前没有明显的一致性告警，可以继续推进创作。
              </div>
            )}

            {storyReviewMutation.data?.recommendations?.length ? (
              <div className="rounded-[20px] bg-accent/55 p-4">
                <div className="flex items-center gap-2 text-sm font-medium">
                  <Sparkles className="size-4 text-primary" />
                  最新建议
                </div>
                <ul className="mt-3 space-y-2 text-sm leading-7 text-muted-foreground">
                  {storyReviewMutation.data.recommendations.map((item) => (
                    <li key={item}>- {item}</li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        </div>

        <div className="panel-border rounded-[28px] bg-white p-6">
          <div className="flex items-center gap-2 text-sm font-medium">
            <ShieldAlert className="size-4 text-primary" />
            Agent 健康度
          </div>
          <div className="mt-4 space-y-3">
            {rankedAgents.length ? (
              rankedAgents.map((agent) => {
                const lowScore = agent.quality_score < 65;
                return (
                  <div
                    key={agent.agent_id}
                    className={`rounded-[20px] border p-4 ${
                      lowScore ? "border-amber-200 bg-amber-50" : "border-border bg-accent/35"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <div className="font-semibold">{agent.label}</div>
                        <div className="mt-1 text-xs text-muted-foreground">{agent.name}</div>
                      </div>
                      <Badge variant="outline">评分 {agent.quality_score.toFixed(1)}</Badge>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2 text-xs text-muted-foreground">
                      <span>评审 {agent.evaluation_count} 次</span>
                      {agent.optimized_from_evaluation ? <span>已自动优化</span> : null}
                    </div>
                    {agent.last_recommendations ? (
                      <div className="mt-3 text-sm leading-7 text-muted-foreground">{agent.last_recommendations}</div>
                    ) : null}
                  </div>
                );
              })
            ) : (
              <div className="rounded-[20px] border border-dashed border-border p-4 text-sm text-muted-foreground">
                当前还没有可展示的 agent 评分记录。
              </div>
            )}
          </div>
        </div>

        <div className="panel-border rounded-[28px] bg-white p-6">
          <div className="flex items-center gap-2 text-sm font-medium">
            <MapPinned className="size-4 text-primary" />
            Trace 预览
          </div>
          <pre className="mt-4 max-h-[280px] overflow-auto whitespace-pre-wrap rounded-[20px] bg-accent/45 p-4 text-xs leading-6 text-muted-foreground">
            {snapshot.trace}
          </pre>
        </div>
      </aside>
    </div>
  );
};

export default ProjectOverview;
