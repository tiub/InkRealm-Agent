import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Bot,
  BookText,
  FileText,
  Hash,
  LayoutDashboard,
  LibraryBig,
  LoaderCircle,
  RefreshCw,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import ChannelDiscussion from "@/components/ChannelDiscussion";
import ChapterDetail from "@/components/ChapterDetail";
import ChannelPostWorkspace from "@/components/ChannelPostWorkspace";
import ProjectOverview from "@/components/ProjectOverview";
import PublicMaterialsView from "@/components/PublicMaterialsView";
import { Button } from "@/components/ui/button";
import {
  activateRoom,
  createAutoRunJob,
  fetchHealth,
  fetchProjectSnapshot,
  getAutoRunJob,
  pauseAutoRunJob,
  reloadRuntime,
} from "@/lib/api";
import type { AutoRunJobResponse, ProjectSnapshot } from "@/lib/types";

type NavTab = "channels" | "posts" | "materials" | "overview" | "chapters";
const WORK_DETAIL_VIEW_STORAGE_KEY = "agentworld:work-detail-view";

function loadWorkDetailViewState(projectId: string): {
  activeTab?: NavTab;
  viewedRoomStage?: string | null;
  focusedChapterId?: string | null;
  selectedPostId?: string | null;
} {
  if (typeof window === "undefined") {
    return {};
  }
  try {
    const raw = window.sessionStorage.getItem(`${WORK_DETAIL_VIEW_STORAGE_KEY}:${projectId}`);
    if (!raw) {
      return {};
    }
    const parsed = JSON.parse(raw) as {
      activeTab?: NavTab;
      viewedRoomStage?: string | null;
      focusedChapterId?: string | null;
      selectedPostId?: string | null;
    };
    return {
      activeTab:
        parsed.activeTab === "channels" ||
        parsed.activeTab === "posts" ||
        parsed.activeTab === "materials" ||
        parsed.activeTab === "overview" ||
        parsed.activeTab === "chapters"
          ? parsed.activeTab
          : undefined,
      viewedRoomStage: typeof parsed.viewedRoomStage === "string" ? parsed.viewedRoomStage : null,
      focusedChapterId: typeof parsed.focusedChapterId === "string" ? parsed.focusedChapterId : null,
      selectedPostId: typeof parsed.selectedPostId === "string" ? parsed.selectedPostId : null,
    };
  } catch {
    return {};
  }
}

function saveWorkDetailViewState(
  projectId: string,
  state: {
    activeTab: NavTab;
    viewedRoomStage: string | null;
    focusedChapterId: string | null;
    selectedPostId: string | null;
  }
) {
  if (typeof window === "undefined") {
    return;
  }
  window.sessionStorage.setItem(
    `${WORK_DETAIL_VIEW_STORAGE_KEY}:${projectId}`,
    JSON.stringify({
      activeTab: state.activeTab,
      viewedRoomStage: state.viewedRoomStage,
      focusedChapterId: state.focusedChapterId,
      selectedPostId: state.selectedPostId,
    })
  );
}

interface WorkDetailProps {
  projectId: string;
  onBack: () => void;
}

function mergeSnapshotPreservingViewedContext(
  currentSnapshot: ProjectSnapshot | undefined,
  nextSnapshot: ProjectSnapshot,
  viewedRoomStage: string | null,
  selectedPostId: string | null
): ProjectSnapshot {
  if (
    currentSnapshot &&
    selectedPostId &&
    currentSnapshot.current_post?.post_id === selectedPostId &&
    nextSnapshot.current_post?.post_id !== selectedPostId
  ) {
    return {
      ...nextSnapshot,
      chain_id: currentSnapshot.chain_id,
      current_room: currentSnapshot.current_room,
      current_post: currentSnapshot.current_post,
      conversation: currentSnapshot.conversation,
      activity: currentSnapshot.activity,
      stream_preview: currentSnapshot.stream_preview,
      room_members: currentSnapshot.room_members,
      invitable_agents: currentSnapshot.invitable_agents,
      available_agents: currentSnapshot.available_agents,
      trace: currentSnapshot.trace,
    };
  }

  if (!currentSnapshot || !viewedRoomStage) {
    return nextSnapshot;
  }

  const currentRoom = currentSnapshot.current_room;
  if (!currentRoom || currentRoom.stage !== viewedRoomStage) {
    return nextSnapshot;
  }

  if (nextSnapshot.current_room?.stage === viewedRoomStage) {
    return nextSnapshot;
  }

  const preservedRoom = nextSnapshot.rooms.find((room) => room.stage === viewedRoomStage) ?? currentRoom;
  return {
    ...nextSnapshot,
    chain_id: preservedRoom.chain_id || currentSnapshot.chain_id,
    current_room: preservedRoom,
    conversation: currentSnapshot.conversation,
    activity: currentSnapshot.activity,
    stream_preview: currentSnapshot.stream_preview,
    room_members: currentSnapshot.room_members,
    invitable_agents: currentSnapshot.invitable_agents,
    available_agents: currentSnapshot.available_agents,
    trace: currentSnapshot.trace,
  };
}

const WorkDetail = ({ projectId, onBack }: WorkDetailProps) => {
  const queryClient = useQueryClient();
  const [initialViewState] = useState(() => loadWorkDetailViewState(projectId));
  const [activeTab, setActiveTab] = useState<NavTab>(initialViewState.activeTab ?? "channels");
  const [focusedChapterId, setFocusedChapterId] = useState<string | null>(initialViewState.focusedChapterId ?? null);
  const [autoRunJob, setAutoRunJob] = useState<AutoRunJobResponse | null>(null);
  const [completedAutoRunJobId, setCompletedAutoRunJobId] = useState<string | null>(null);
  const [viewedRoomStage, setViewedRoomStage] = useState<string | null>(initialViewState.viewedRoomStage ?? null);
  const [selectedPostId, setSelectedPostId] = useState<string | null>(initialViewState.selectedPostId ?? null);
  const activePostId = activeTab === "posts" ? selectedPostId : null;

  const snapshotQueryKey = useMemo(
    () => ["snapshot", projectId, viewedRoomStage ?? "", activePostId ?? ""] as const,
    [activePostId, projectId, viewedRoomStage]
  );

  const snapshotQuery = useQuery({
    queryKey: snapshotQueryKey,
    queryFn: () => fetchProjectSnapshot(projectId, viewedRoomStage, activePostId),
  });

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
  });

  const snapshot = snapshotQuery.data;

  useEffect(() => {
    saveWorkDetailViewState(projectId, {
      activeTab,
      viewedRoomStage,
      focusedChapterId,
      selectedPostId,
    });
  }, [activeTab, focusedChapterId, projectId, selectedPostId, viewedRoomStage]);

  const applySnapshot = useCallback(
    (nextSnapshot: ProjectSnapshot) => {
      queryClient.setQueryData<ProjectSnapshot>(snapshotQueryKey, (currentSnapshot) =>
        mergeSnapshotPreservingViewedContext(currentSnapshot, nextSnapshot, viewedRoomStage, activePostId)
      );
    },
    [activePostId, queryClient, snapshotQueryKey, viewedRoomStage]
  );

  const runtimeReloadMutation = useMutation({
    mutationFn: () => reloadRuntime(),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["health"] }),
        queryClient.invalidateQueries({ queryKey: ["snapshot", projectId] }),
      ]);
      toast.success("Runtime 配置已重新加载。");
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });

  const activateRoomMutation = useMutation({
    mutationFn: (stage: string) => activateRoom(projectId, stage),
    onSuccess: (nextSnapshot, stage) => {
      queryClient.setQueryData<ProjectSnapshot>(["snapshot", projectId, stage, ""], nextSnapshot);
      setViewedRoomStage(stage);
      setSelectedPostId(null);
      setActiveTab("channels");
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });

  const autoRunMutation = useMutation({
    mutationFn: () => {
      return createAutoRunJob(projectId, {
        max_steps: 6,
        stop_stage: "draft_available",
        timeout: 120,
      });
    },
    onSuccess: (job) => {
      setAutoRunJob(job);
      setCompletedAutoRunJobId(null);
      if (job.snapshot) {
        applySnapshot(job.snapshot);
      }
      setActiveTab("channels");
      if (job.status === "completed") {
        if (job.steps.length > 0) {
          toast.success(`自动推进完成，已推进 ${job.steps.length} 步。`);
        } else {
          toast.info("自动推进未产生新步骤。当前阶段可能已是目标阶段。");
        }
      } else {
        toast.success("自动推进已开始，频道会持续显示讨论和动作。");
      }
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });

  const autoRunPauseMutation = useMutation({
    mutationFn: (jobId: string) => pauseAutoRunJob(jobId),
    onSuccess: (job) => {
      setAutoRunJob(job);
      toast.success("已请求暂停自动推进，当前步骤完成后会停止。");
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });

  useEffect(() => {
    if (!autoRunJob || autoRunJob.status !== "running") {
      return;
    }

    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const nextJob = await getAutoRunJob(autoRunJob.job_id);
        if (cancelled) {
          return;
        }
        setAutoRunJob(nextJob);
        if (nextJob.snapshot) {
          applySnapshot(nextJob.snapshot);
        }
      } catch (error) {
        if (!cancelled) {
          toast.error(error instanceof Error ? error.message : "自动推进轮询失败。");
          setAutoRunJob((current) =>
            current?.job_id === autoRunJob.job_id ? { ...current, status: "failed", error: "轮询失败" } : current
          );
        }
      }
    }, 1200);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [autoRunJob, applySnapshot]);

  useEffect(() => {
    if (!autoRunJob || autoRunJob.job_id === completedAutoRunJobId) {
      return;
    }
    if (autoRunJob.status === "completed") {
      window.setTimeout(() => setCompletedAutoRunJobId(autoRunJob.job_id), 0);
      if (autoRunJob.steps.length > 0) {
        toast.success(`自动推进完成，已推进 ${autoRunJob.steps.length} 步。`);
      } else {
        toast.info("自动推进未产生新步骤。当前阶段可能已是目标阶段。");
      }
    } else if (autoRunJob.status === "paused") {
      window.setTimeout(() => setCompletedAutoRunJobId(autoRunJob.job_id), 0);
      toast.info("自动推进已暂停。");
    } else if (autoRunJob.status === "failed") {
      window.setTimeout(() => setCompletedAutoRunJobId(autoRunJob.job_id), 0);
      toast.error(autoRunJob.error || "自动推进失败。");
    }
  }, [autoRunJob, completedAutoRunJobId]);

  useEffect(() => {
    if (!snapshot) {
      return;
    }
    if (!snapshot.chapters.length) {
      window.setTimeout(() => setFocusedChapterId(null), 0);
      return;
    }
    if (focusedChapterId && snapshot.chapters.some((chapter) => chapter.chapter_id === focusedChapterId)) {
      return;
    }
    const latestDraft = [...snapshot.chapters]
      .sort((left, right) => right.chapter_number - left.chapter_number)
      .find((chapter) => chapter.status === "drafted");
    window.setTimeout(() => {
      setFocusedChapterId(latestDraft?.chapter_id ?? snapshot.chapters[0].chapter_id);
    }, 0);
  }, [focusedChapterId, snapshot?.chapters]);

  useEffect(() => {
    if (!snapshot || activeTab !== "posts" || !selectedPostId || snapshot.current_post) {
      return;
    }

    const currentStage = snapshot.current_room?.stage ?? viewedRoomStage ?? "";
    const roomPosts = snapshot.channel_posts_by_room?.[currentStage] ?? [];
    const selectedStillExists = roomPosts.some((post) => post.post_id === selectedPostId);
    if (selectedStillExists) {
      return;
    }

    window.setTimeout(() => {
      setSelectedPostId(null);
    }, 0);
  }, [activeTab, selectedPostId, snapshot, viewedRoomStage]);

  const handleJumpToRoom = async (stage: string) => {
    if (autoRunJob?.status === "running") {
      const next = await fetchProjectSnapshot(projectId, stage, null);
      setViewedRoomStage(stage);
      setSelectedPostId(null);
      queryClient.setQueryData<ProjectSnapshot>(["snapshot", projectId, stage, ""], next);
      setActiveTab("channels");
      return;
    }

    const next = await activateRoomMutation.mutateAsync(stage);
    setViewedRoomStage(stage);
    setSelectedPostId(null);
    queryClient.setQueryData<ProjectSnapshot>(["snapshot", projectId, stage, ""], next);
    setActiveTab("channels");
  };

  const handleOpenPost = async (roomStage: string, postId: string) => {
    const next = await fetchProjectSnapshot(projectId, roomStage, postId);
    setViewedRoomStage(roomStage);
    setSelectedPostId(postId);
    queryClient.setQueryData<ProjectSnapshot>(["snapshot", projectId, roomStage, postId], next);
    setActiveTab("posts");
  };

  const handleJumpToChapter = (chapterId: string) => {
    setFocusedChapterId(chapterId);
    setActiveTab("chapters");
  };

  if (snapshotQuery.isLoading || !snapshot) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="panel-border surface-gradient rounded-[28px] px-8 py-10 text-center">
          <LoaderCircle className="mx-auto size-8 animate-spin text-primary" />
          <p className="mt-4 text-sm text-muted-foreground">正在加载作品工作台...</p>
        </div>
      </div>
    );
  }

  const project = snapshot.project;
  const navItems: Array<{ id: NavTab; label: string; icon: typeof Hash }> = [
    { id: "channels", label: "频道讨论", icon: Hash },
    { id: "posts", label: "频道帖子", icon: FileText },
    { id: "materials", label: "公共资料", icon: LibraryBig },
    { id: "overview", label: "项目概览", icon: LayoutDashboard },
    { id: "chapters", label: "章节细节", icon: BookText },
  ];

  const autoRunBusy = autoRunMutation.isPending || autoRunJob?.status === "running";
  const autoRunPauseRequested = Boolean(autoRunJob?.payload?.pause_requested);
  const autoRunButtonLabel = "自动推进";
  const autoRunStatusLabel =
    autoRunJob?.status === "running"
      ? autoRunPauseRequested
        ? `暂停请求中 · ${autoRunJob.steps.length} 步`
        : `自动推进中 · ${autoRunJob.steps.length} 步`
      : autoRunJob?.status === "completed"
        ? `自动推进完成 · ${autoRunJob.steps.length} 步`
        : autoRunJob?.status === "paused"
          ? `自动推进已暂停 · ${autoRunJob.steps.length} 步`
          : autoRunJob?.status === "failed"
            ? "自动推进失败"
            : null;

  return (
    <div className="h-[100dvh] overflow-hidden px-2 py-2 lg:px-3">
      <div className="mx-auto flex h-[calc(100dvh-1rem)] w-full max-w-none flex-col gap-2 overflow-hidden">
        <header className="surface-gradient panel-border shrink-0 rounded-[16px] px-3 py-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-1.5 text-xs">
                <button
                  onClick={onBack}
                  className="inline-flex items-center gap-1.5 rounded-full border border-border bg-white px-2.5 py-1 text-muted-foreground transition hover:border-primary/40 hover:text-foreground"
                  type="button"
                >
                  <ArrowLeft className="size-3.5" />
                  返回作品库
                </button>
                <span className="h-4 w-px bg-border" />
                <h1 className="max-w-[18rem] truncate font-serif text-base font-semibold tracking-tight text-foreground">
                  {project.title}
                </h1>
                <span className="rounded-full border border-border bg-white px-2.5 py-1 text-muted-foreground">
                  {project.genre}
                </span>
                <span className="rounded-full border border-border bg-white px-2.5 py-1 text-muted-foreground">
                  当前频道 {snapshot.current_room?.title ?? "未选择"}
                </span>
                {snapshot.current_post ? (
                  <span className="rounded-full border border-border bg-white px-2.5 py-1 text-muted-foreground">
                    当前帖子 {snapshot.current_post.title}
                  </span>
                ) : null}
                <div className="rounded-full bg-white px-2.5 py-1 text-[11px] text-muted-foreground">
                  已确认设定 {snapshot.summary.canon.approved}
                </div>
                <div className="rounded-full bg-white px-2.5 py-1 text-[11px] text-muted-foreground">
                  待确认设定 {snapshot.summary.canon.proposed}
                </div>
                <div className="rounded-full bg-white px-2.5 py-1 text-[11px] text-muted-foreground">
                  章节 {snapshot.summary.consistency.chapters}
                </div>
                <div className="rounded-full bg-white px-2.5 py-1 text-[11px] text-muted-foreground">
                  未回收伏笔 {snapshot.summary.consistency.open_foreshadows}
                </div>
                {autoRunStatusLabel ? (
                  <div
                    className={`rounded-full border px-2.5 py-1 text-[11px] ${
                      autoRunJob?.status === "failed"
                        ? "border-red-200 bg-red-50 text-red-600"
                        : autoRunJob?.status === "running"
                          ? "border-primary/30 bg-primary/10 text-primary"
                          : "border-emerald-200 bg-emerald-50 text-emerald-700"
                    }`}
                  >
                    {autoRunStatusLabel}
                  </div>
                ) : null}
                <span className="h-4 w-px bg-border" />
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const active = activeTab === item.id;
                  return (
                    <button
                      key={item.id}
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] transition ${
                        active
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-border bg-white text-muted-foreground hover:border-primary/40 hover:text-foreground"
                      }`}
                      onClick={() => setActiveTab(item.id)}
                      type="button"
                    >
                      <Icon className="size-3.5" />
                      {item.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex min-w-[340px] max-w-[520px] flex-nowrap items-center justify-end gap-1.5 overflow-x-auto pb-0.5">
              <div className="min-w-[170px] rounded-full border border-border bg-white px-2.5 py-1 text-xs text-muted-foreground whitespace-nowrap">
                <span className="mr-2 uppercase tracking-[0.16em]">Provider</span>
                <span className="font-medium text-foreground">{healthQuery.data?.model ?? snapshot.model}</span>
              </div>
              <Button variant="outline" size="sm" className="whitespace-nowrap" onClick={() => runtimeReloadMutation.mutate()}>
                <RefreshCw className="mr-1.5 size-3.5" />
                重载 Runtime
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="whitespace-nowrap"
                onClick={() => autoRunMutation.mutate()}
                disabled={autoRunBusy}
              >
                {autoRunBusy ? (
                  <LoaderCircle className="mr-1.5 size-3.5 animate-spin" />
                ) : (
                  <Bot className="mr-1.5 size-3.5" />
                )}
                {autoRunButtonLabel}
              </Button>
              {autoRunJob?.status === "running" ? (
                <Button
                  variant="outline"
                  size="sm"
                  className="whitespace-nowrap"
                  onClick={() => autoRunPauseMutation.mutate(autoRunJob.job_id)}
                  disabled={autoRunPauseMutation.isPending || autoRunPauseRequested}
                >
                  {autoRunPauseRequested ? "暂停请求中" : "暂停推进"}
                </Button>
              ) : null}
              <Button
                variant="outline"
                size="sm"
                className="whitespace-nowrap"
                onClick={() => queryClient.invalidateQueries({ queryKey: ["snapshot", projectId] })}
              >
                <RefreshCw className="mr-1.5 size-3.5" />
                刷新
              </Button>
            </div>
          </div>
        </header>

        <section className="min-h-0 flex-1 overflow-hidden">
          {activeTab === "channels" ? (
            <ChannelDiscussion
              projectId={projectId}
              snapshot={snapshot}
              autoRunJob={autoRunJob}
              onSnapshotChange={applySnapshot}
              onActivateRoom={handleJumpToRoom}
              isRoomSwitching={activateRoomMutation.isPending}
            />
          ) : null}

          {activeTab === "posts" ? (
            <ChannelPostWorkspace
              projectId={projectId}
              snapshot={snapshot}
              onSnapshotChange={applySnapshot}
              onActivateRoom={handleJumpToRoom}
              onSelectPost={setSelectedPostId}
              isRoomSwitching={activateRoomMutation.isPending}
            />
          ) : null}

          {activeTab === "materials" ? (
            <PublicMaterialsView
              projectId={projectId}
              snapshot={snapshot}
              onSnapshotChange={applySnapshot}
              onOpenPost={handleOpenPost}
            />
          ) : null}

          {activeTab === "overview" ? (
            <ProjectOverview
              snapshot={snapshot}
              onJumpToRoom={handleJumpToRoom}
              onJumpToChapter={handleJumpToChapter}
              onSnapshotChange={applySnapshot}
            />
          ) : null}

          {activeTab === "chapters" ? (
            <ChapterDetail
              projectId={projectId}
              snapshot={snapshot}
              activeChapterId={focusedChapterId}
              onChapterChange={setFocusedChapterId}
              onSnapshotChange={applySnapshot}
            />
          ) : null}
        </section>
      </div>
    </div>
  );
};

export default WorkDetail;
