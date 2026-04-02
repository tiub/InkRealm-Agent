import { useEffect, useMemo, useState } from "react";
import { Filter, FileText, MessageSquarePlus, Send, ShieldCheck, Sparkles } from "lucide-react";
import { toast } from "sonner";

import {
  closeChannelPost,
  createChannelPost,
  createChannelPostObjection,
  publishChannelPost,
  requestChannelPostReview,
  streamChat,
} from "@/lib/api";
import { formatDate } from "@/lib/story";
import type { AcceptanceItem, ChannelPost, ProjectSnapshot } from "@/lib/types";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { ScrollArea } from "./ui/scroll-area";
import { Textarea } from "./ui/textarea";

interface ChannelPostWorkspaceProps {
  projectId: string;
  snapshot: ProjectSnapshot;
  onSnapshotChange: (snapshot: ProjectSnapshot) => void;
  onActivateRoom: (stage: string) => Promise<void>;
  onSelectPost: (postId: string | null) => void;
  isRoomSwitching: boolean;
}

const POST_DOMAIN_LABELS: Record<ChannelPost["domain"], string> = {
  world_rule: "世界规则/设定",
  character: "角色",
  main_plot: "主线剧情",
  chapter: "单章节",
  foreshadow: "伏笔",
  constraint_message: "约束消息",
};

const POST_STATUS_LABELS: Record<ChannelPost["status"], string> = {
  proposed: "待成帖",
  discussing: "讨论中",
  review_pending: "待评审",
  published: "已发布",
  disputed: "有异议",
  closed: "已关闭",
  archived: "已归档",
};

const EMPTY_POSTS: ChannelPost[] = [];

function buildMaterialDraft(post: ChannelPost): string {
  return [
    `# ${post.title}`,
    "",
    "## 提出原因/动机",
    post.motivation || "待补充",
    "",
    "## 目标影响范围",
    post.impact_scope || "待补充",
    "",
    "## 替代方案",
    post.alternatives || "待补充",
    "",
    "## 风险/疑点",
    post.risks || "待补充",
    "",
    "## 既有正文/设定落点",
    post.existing_coverage || "待补充",
  ].join("\n");
}

function reviewStateForPost(snapshot: ProjectSnapshot, post: ChannelPost | null): AcceptanceItem | null {
  if (!post?.acceptance_item_id) {
    return null;
  }
  const items = snapshot.acceptance_items_by_room[post.room_stage] ?? [];
  return items.find((item) => item.item_id === post.acceptance_item_id) ?? null;
}

const ChannelPostWorkspace = ({
  projectId,
  snapshot,
  onSnapshotChange,
  onActivateRoom,
  onSelectPost,
  isRoomSwitching,
}: ChannelPostWorkspaceProps) => {
  const currentRoom = snapshot.current_room;
  const currentRoomStage = currentRoom?.stage ?? snapshot.rooms[0]?.stage ?? "stage1_world";
  const currentPost = snapshot.current_post ?? null;
  const roomPosts = snapshot.channel_posts_by_room?.[currentRoomStage] ?? EMPTY_POSTS;
  const linkedMaterial = currentPost
    ? snapshot.public_materials.find((material) => material.material_id === (currentPost.published_material_id ?? currentPost.source_material_id))
    : null;
  const linkedReview = reviewStateForPost(snapshot, currentPost);

  const [domainFilter, setDomainFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [message, setMessage] = useState("");
  const [sending, setSending] = useState(false);

  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newDomain, setNewDomain] = useState<ChannelPost["domain"]>("world_rule");
  const [newTitle, setNewTitle] = useState("");
  const [newMotivation, setNewMotivation] = useState("");
  const [newImpactScope, setNewImpactScope] = useState("");
  const [newAlternatives, setNewAlternatives] = useState("");
  const [newRisks, setNewRisks] = useState("");
  const [newExistingCoverage, setNewExistingCoverage] = useState("");
  const [busyAction, setBusyAction] = useState<string | null>(null);

  const [publishTitle, setPublishTitle] = useState("");
  const [publishContent, setPublishContent] = useState("");
  const [objectionReason, setObjectionReason] = useState("");
  const [objectionCloseNote, setObjectionCloseNote] = useState("");

  useEffect(() => {
    if (!currentPost) {
      setPublishTitle("");
      setPublishContent("");
      setObjectionReason("");
      setObjectionCloseNote("");
      return;
    }
    setPublishTitle(currentPost.title);
    setPublishContent(buildMaterialDraft(currentPost));
    setObjectionReason("");
    setObjectionCloseNote("");
  }, [currentPost]);

  const filteredPosts = useMemo(() => {
    return roomPosts.filter((post) => {
      if (domainFilter !== "all" && post.domain !== domainFilter) {
        return false;
      }
      if (statusFilter !== "all" && post.status !== statusFilter) {
        return false;
      }
      return true;
    });
  }, [domainFilter, roomPosts, statusFilter]);

  const handleCreatePost = async () => {
    if (!newTitle.trim()) {
      toast.error("请先填写帖子标题。");
      return;
    }
    try {
      setBusyAction("create");
      const next = await createChannelPost(projectId, {
        room_stage: currentRoomStage,
        domain: newDomain,
        title: newTitle,
        proposer_name: "user",
        motivation: newMotivation,
        impact_scope: newImpactScope,
        alternatives: newAlternatives,
        risks: newRisks,
        existing_coverage: newExistingCoverage,
        status: newMotivation.trim() ? "discussing" : "proposed",
      });
      onSnapshotChange(next);
      if (next.current_post?.post_id) {
        onSelectPost(next.current_post.post_id);
      }
      setShowCreateForm(false);
      setNewTitle("");
      setNewMotivation("");
      setNewImpactScope("");
      setNewAlternatives("");
      setNewRisks("");
      setNewExistingCoverage("");
      toast.success("帖子已创建。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "创建帖子失败。");
    } finally {
      setBusyAction(null);
    }
  };

  const handleSendMessage = async () => {
    const trimmed = message.trim();
    if (!trimmed) {
      return;
    }
    try {
      setSending(true);
      await streamChat(
        projectId,
        {
          message: trimmed,
          chain_id: snapshot.chain_id,
          room_stage: currentRoomStage,
          post_id: currentPost?.post_id ?? undefined,
        },
        {
          onComplete: (payload) => {
            if (payload.snapshot) {
              onSnapshotChange(payload.snapshot);
            }
          },
          onError: (payload) => {
            toast.error(payload.error || "发送消息失败。");
          },
        }
      );
      setMessage("");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "发送消息失败。");
    } finally {
      setSending(false);
    }
  };

  const handleReviewRequest = async () => {
    if (!currentPost) {
      return;
    }
    try {
      setBusyAction("review");
      const next = await requestChannelPostReview(projectId, currentPost.post_id);
      onSnapshotChange(next);
      toast.success("已发起帖子评审。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "发起评审失败。");
    } finally {
      setBusyAction(null);
    }
  };

  const handlePublish = async () => {
    if (!currentPost) {
      return;
    }
    if (!publishTitle.trim() || !publishContent.trim()) {
      toast.error("发布前请补全资料标题和内容。");
      return;
    }
    try {
      setBusyAction("publish");
      const next = await publishChannelPost(projectId, currentPost.post_id, {
        material_title: publishTitle,
        material_content: publishContent,
      });
      onSnapshotChange(next);
      toast.success("公共资料已发布。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "发布失败。");
    } finally {
      setBusyAction(null);
    }
  };

  const handleObjection = async () => {
    if (!currentPost || !objectionReason.trim()) {
      toast.error("请先填写异议原因。");
      return;
    }
    try {
      setBusyAction("objection");
      const next = await createChannelPostObjection(projectId, currentPost.post_id, {
        proposer_name: "user",
        motivation: objectionReason,
      });
      onSnapshotChange(next);
      if (next.current_post?.post_id) {
        onSelectPost(next.current_post.post_id);
      }
      toast.success("已创建异议帖子。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "创建异议失败。");
    } finally {
      setBusyAction(null);
    }
  };

  const handleCloseObjection = async () => {
    if (!currentPost) {
      return;
    }
    try {
      setBusyAction("close-objection");
      const next = await closeChannelPost(projectId, currentPost.post_id, {
        resolution_note: objectionCloseNote,
      });
      onSnapshotChange(next);
      toast.success("The objection post was closed and the current active material was restored.");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Failed to close the objection post.");
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <div className="grid h-full min-h-0 gap-3 xl:grid-cols-[280px_minmax(0,1fr)_360px]">
      <aside className="panel-border flex min-h-0 flex-col rounded-[24px] bg-white">
        <div className="border-b border-border px-4 py-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">频道帖子</div>
              <div className="mt-1 text-sm font-semibold text-foreground">{currentRoom?.title ?? "当前频道"}</div>
            </div>
            <Button size="sm" variant="outline" onClick={() => setShowCreateForm((value) => !value)}>
              <MessageSquarePlus className="mr-1.5 size-3.5" />
              新建
            </Button>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {snapshot.rooms.map((room) => (
              <Button
                key={room.room_id}
                size="sm"
                variant={room.stage === currentRoomStage ? "default" : "outline"}
                disabled={isRoomSwitching}
                onClick={() => {
                  onSelectPost(null);
                  void onActivateRoom(room.stage);
                }}
              >
                {room.title}
              </Button>
            ))}
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2 text-sm">
            <label className="space-y-1">
              <div className="flex items-center gap-1 text-xs text-muted-foreground">
                <Filter className="size-3.5" />
                领域
              </div>
              <select
                className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                value={domainFilter}
                onChange={(event) => setDomainFilter(event.target.value)}
              >
                <option value="all">全部</option>
                {Object.entries(POST_DOMAIN_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1">
              <div className="text-xs text-muted-foreground">状态</div>
              <select
                className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value)}
              >
                <option value="all">全部</option>
                {Object.entries(POST_STATUS_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>

        {showCreateForm ? (
          <div className="border-b border-border px-4 py-4">
            <div className="space-y-2">
              <Input value={newTitle} onChange={(event) => setNewTitle(event.target.value)} placeholder="帖子标题" />
              <select
                className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                value={newDomain}
                onChange={(event) => setNewDomain(event.target.value as ChannelPost["domain"])}
              >
                {Object.entries(POST_DOMAIN_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
              <Textarea
                rows={3}
                value={newMotivation}
                onChange={(event) => setNewMotivation(event.target.value)}
                placeholder="提出原因/动机"
              />
              <Textarea
                rows={2}
                value={newImpactScope}
                onChange={(event) => setNewImpactScope(event.target.value)}
                placeholder="目标影响范围"
              />
              <Textarea
                rows={2}
                value={newAlternatives}
                onChange={(event) => setNewAlternatives(event.target.value)}
                placeholder="替代方案"
              />
              <Textarea rows={2} value={newRisks} onChange={(event) => setNewRisks(event.target.value)} placeholder="风险/疑点" />
              <Textarea
                rows={2}
                value={newExistingCoverage}
                onChange={(event) => setNewExistingCoverage(event.target.value)}
                placeholder="是否已落到正文或既有设定"
              />
              <Button size="sm" className="w-full" onClick={() => void handleCreatePost()} disabled={busyAction === "create"}>
                创建帖子
              </Button>
            </div>
          </div>
        ) : null}

        <ScrollArea className="min-h-0 flex-1 px-3 py-3">
          <div className="space-y-2">
            <button
              type="button"
              onClick={() => onSelectPost(null)}
              className={`w-full rounded-[18px] border px-3 py-3 text-left transition ${
                currentPost
                  ? "border-border bg-background hover:border-primary/35"
                  : "border-primary bg-primary/8 shadow-sm"
              }`}
            >
              <div className="flex items-center justify-between gap-3">
                <div className="text-sm font-semibold">频道主链</div>
                <Badge variant="outline">Room</Badge>
              </div>
              <div className="mt-2 text-xs leading-5 text-muted-foreground">
                查看频道级主链对话，不绑定单个帖子。
              </div>
            </button>

            {filteredPosts.length ? (
              filteredPosts.map((post) => {
                const selected = currentPost?.post_id === post.post_id;
                return (
                  <button
                    key={post.post_id}
                    type="button"
                    onClick={() => onSelectPost(post.post_id)}
                    className={`w-full rounded-[18px] border px-3 py-3 text-left transition ${
                      selected ? "border-primary bg-primary/8 shadow-sm" : "border-border bg-background hover:border-primary/35"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="truncate text-sm font-semibold text-foreground">{post.title}</div>
                        <div className="mt-1 text-[11px] text-muted-foreground">{POST_DOMAIN_LABELS[post.domain]}</div>
                      </div>
                      <Badge variant="outline">{POST_STATUS_LABELS[post.status]}</Badge>
                    </div>
                    <div className="mt-2 line-clamp-2 text-xs leading-5 text-muted-foreground">
                      {post.latest_activity_preview || post.motivation || "暂时还没有新的讨论。"}
                    </div>
                  </button>
                );
              })
            ) : (
              <div className="rounded-[18px] border border-dashed border-border px-4 py-6 text-sm leading-6 text-muted-foreground">
                当前筛选下还没有帖子。
              </div>
            )}
          </div>
        </ScrollArea>
      </aside>

      <section className="panel-border flex min-h-0 flex-col rounded-[24px] bg-white">
        <div className="border-b border-border px-5 py-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">
                {currentPost ? "帖子讨论链" : "频道主链"}
              </div>
              <div className="mt-1 text-base font-semibold text-foreground">
                {currentPost ? currentPost.title : currentRoom?.title ?? "当前频道"}
              </div>
            </div>
            {currentPost ? (
              <div className="flex flex-wrap gap-2">
                <Badge variant="outline">{POST_DOMAIN_LABELS[currentPost.domain]}</Badge>
                <Badge variant="outline">{POST_STATUS_LABELS[currentPost.status]}</Badge>
              </div>
            ) : null}
          </div>
        </div>

        <ScrollArea className="min-h-0 flex-1 px-5 py-5">
          <div className="space-y-3">
            {snapshot.conversation.length ? (
              snapshot.conversation.map((item) => (
                <div
                  key={item.packet_id ?? `${item.timestamp}-${item.label}`}
                  className={`rounded-[22px] px-4 py-3 ${
                    item.role === "user" ? "ml-auto max-w-[82%] bg-accent/60" : "mr-auto max-w-[88%] border border-border bg-background"
                  }`}
                >
                  <div className="flex items-center justify-between gap-3 text-xs text-muted-foreground">
                    <span>{item.label}</span>
                    <span>{formatDate(item.timestamp)}</span>
                  </div>
                  <div className="mt-2 whitespace-pre-wrap break-words text-sm leading-7 text-foreground">{item.content}</div>
                </div>
              ))
            ) : (
              <div className="rounded-[22px] border border-dashed border-border px-5 py-10 text-center text-sm text-muted-foreground">
                这里还没有讨论消息。可以直接在下方输入，开始当前频道或帖子的讨论链。
              </div>
            )}
          </div>
        </ScrollArea>

        <div className="border-t border-border px-5 py-4">
          <div className="space-y-3">
            <Textarea
              rows={4}
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              placeholder={currentPost ? "围绕当前帖子继续讨论..." : "向当前频道发消息..."}
            />
            <div className="flex items-center justify-between gap-3">
              <div className="text-xs text-muted-foreground">
                {currentPost
                  ? `当前发送到帖子链：${currentPost.title}`
                  : `当前发送到频道主链：${currentRoom?.title ?? currentRoomStage}`}
              </div>
              <Button onClick={() => void handleSendMessage()} disabled={sending}>
                <Send className="mr-1.5 size-3.5" />
                {sending ? "发送中..." : "发送"}
              </Button>
            </div>
          </div>
        </div>
      </section>

      <aside className="panel-border min-h-0 rounded-[24px] bg-white">
        <ScrollArea className="h-full px-5 py-5">
          {currentPost ? (
            <div className="space-y-5">
              <div>
                <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">提案卡</div>
                <div className="mt-3 space-y-3 rounded-[24px] border border-border bg-accent/25 p-4">
                  <div>
                    <div className="text-[11px] text-muted-foreground">提出者</div>
                    <div className="mt-1 text-sm text-foreground">{currentPost.proposer_name}</div>
                  </div>
                  <div>
                    <div className="text-[11px] text-muted-foreground">提出原因/动机</div>
                    <div className="mt-1 whitespace-pre-wrap text-sm leading-6 text-foreground">{currentPost.motivation || "未填写"}</div>
                  </div>
                  <div>
                    <div className="text-[11px] text-muted-foreground">目标影响范围</div>
                    <div className="mt-1 whitespace-pre-wrap text-sm leading-6 text-foreground">{currentPost.impact_scope || "未填写"}</div>
                  </div>
                  <div>
                    <div className="text-[11px] text-muted-foreground">替代方案</div>
                    <div className="mt-1 whitespace-pre-wrap text-sm leading-6 text-foreground">{currentPost.alternatives || "未填写"}</div>
                  </div>
                  <div>
                    <div className="text-[11px] text-muted-foreground">风险/疑点</div>
                    <div className="mt-1 whitespace-pre-wrap text-sm leading-6 text-foreground">{currentPost.risks || "未填写"}</div>
                  </div>
                  <div>
                    <div className="text-[11px] text-muted-foreground">是否已落到正文或既有设定</div>
                    <div className="mt-1 whitespace-pre-wrap text-sm leading-6 text-foreground">
                      {currentPost.existing_coverage || "未填写"}
                    </div>
                  </div>
                </div>
              </div>

              <div>
                <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">评审状态</div>
                <div className="mt-3 rounded-[24px] border border-border bg-background p-4">
                  {linkedReview ? (
                    <div className="space-y-2 text-sm">
                      <div className="flex items-center justify-between gap-3">
                        <div className="font-medium text-foreground">{linkedReview.title}</div>
                        <Badge variant="outline">{linkedReview.status}</Badge>
                      </div>
                      <div className="text-muted-foreground">
                        最新评审：
                        {linkedReview.latest_result?.review_passed === true
                          ? "已通过"
                          : linkedReview.latest_result?.review_passed === false
                            ? "未通过"
                            : "待 reviewer 给结论"}
                      </div>
                      {linkedReview.latest_result?.review_reason ? (
                        <div className="rounded-2xl bg-accent/50 px-3 py-2 text-xs leading-6 text-muted-foreground">
                          {linkedReview.latest_result.review_reason}
                        </div>
                      ) : null}
                    </div>
                  ) : (
                    <div className="text-sm leading-6 text-muted-foreground">当前帖子还没有绑定评审项。</div>
                  )}
                  <Button
                    variant="outline"
                    className="mt-3 w-full"
                    onClick={() => void handleReviewRequest()}
                    disabled={busyAction === "review"}
                  >
                    <ShieldCheck className="mr-1.5 size-3.5" />
                    发起评审
                  </Button>
                </div>
              </div>

              <div>
                <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">发布到公共资料</div>
                <div className="mt-3 space-y-2 rounded-[24px] border border-border bg-background p-4">
                  <Input value={publishTitle} onChange={(event) => setPublishTitle(event.target.value)} placeholder="资料标题" />
                  <Textarea
                    rows={10}
                    value={publishContent}
                    onChange={(event) => setPublishContent(event.target.value)}
                    placeholder="当前有效版本内容"
                  />
                  <Button className="w-full" onClick={() => void handlePublish()} disabled={busyAction === "publish"}>
                    <Sparkles className="mr-1.5 size-3.5" />
                    发布/更新公共资料
                  </Button>
                </div>
              </div>

              <div>
                <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">已发布资料</div>
                <div className="mt-3 rounded-[24px] border border-border bg-background p-4">
                  {linkedMaterial ? (
                    <div className="space-y-2">
                      <div className="flex items-center justify-between gap-3">
                        <div className="font-medium text-foreground">{linkedMaterial.title}</div>
                        <Badge variant="outline">{linkedMaterial.status}</Badge>
                      </div>
                      <div className="text-sm text-muted-foreground">
                        当前版本 v{linkedMaterial.current_version}，影响项 {linkedMaterial.impact_count ?? 0} 个。
                      </div>
                    </div>
                  ) : (
                    <div className="text-sm text-muted-foreground">当前帖子还没有发布对应的公共资料。</div>
                  )}
                </div>
              </div>

              {currentPost.relation_type === "objection" &&
              !["published", "closed", "archived"].includes(currentPost.status) ? (
                <div>
                  <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">Close Objection</div>
                  <div className="mt-3 space-y-2 rounded-[24px] border border-border bg-background p-4">
                    <Textarea
                      rows={4}
                      value={objectionCloseNote}
                      onChange={(event) => setObjectionCloseNote(event.target.value)}
                      placeholder="If the discussion concludes the published version should stay unchanged, record the reason here."
                    />
                    <Button
                      variant="outline"
                      className="w-full"
                      aria-label={`close-post-${currentPost.post_id}`}
                      onClick={() => void handleCloseObjection()}
                      disabled={busyAction === "close-objection"}
                    >
                      Close objection and restore current version
                    </Button>
                  </div>
                </div>
              ) : null}

              {(currentPost.status === "published" || currentPost.status === "disputed") && currentPost.published_material_id ? (
                <div>
                  <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">提出异议</div>
                  <div className="mt-3 space-y-2 rounded-[24px] border border-border bg-background p-4">
                    <Textarea
                      rows={4}
                      value={objectionReason}
                      onChange={(event) => setObjectionReason(event.target.value)}
                      placeholder="为什么要对当前已发布结论提出异议？"
                    />
                    <Button variant="outline" className="w-full" onClick={() => void handleObjection()} disabled={busyAction === "objection"}>
                      <FileText className="mr-1.5 size-3.5" />
                      新建异议帖子
                    </Button>
                  </div>
                </div>
              ) : null}
            </div>
          ) : (
            <div className="space-y-4">
              <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">频道说明</div>
              <div className="rounded-[24px] border border-border bg-accent/25 p-4 text-sm leading-7 text-foreground">
                这里显示的是频道主链。左侧可以筛选和切换帖子；选中帖子后，中间会切到该帖子专属讨论链，右侧会显示提案卡、评审和公共资料信息。
              </div>
              <div className="rounded-[24px] border border-border bg-background p-4">
                <div className="text-sm font-medium text-foreground">当前频道共 {roomPosts.length} 个帖子</div>
                <div className="mt-2 text-sm text-muted-foreground">
                  已发布 {roomPosts.filter((post) => post.status === "published").length} 个，待评审{" "}
                  {roomPosts.filter((post) => post.status === "review_pending").length} 个。
                </div>
              </div>
            </div>
          )}
        </ScrollArea>
      </aside>
    </div>
  );
};

export default ChannelPostWorkspace;
