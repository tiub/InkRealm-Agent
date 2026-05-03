import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Bot,
  BookText,
  FileText,
  GitBranch,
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
import ContentNetworkView from "@/components/ContentNetworkView";
import ProjectOverview from "@/components/ProjectOverview";
import PublicMaterialsView from "@/components/PublicMaterialsView";
import { Button } from "@/components/ui/button";
import {
  activateRoom,
  createAutoRunJob,
  fetchHealth,
  fetchProjectSnapshot,
  getAutoRunJob,
  listAutoRunJobs,
  pauseAutoRunJob,
  reloadRuntime,
} from "@/lib/api";
import type { AutoRunJobResponse, ProjectSnapshot } from "@/lib/types";
import {
  type NavTab,
  buildBaseSnapshotQueryKey,
  buildSnapshotQueryKey,
  resolveSnapshotTargetFromSnapshot,
  resolveSnapshotTargetFromViewState,
  useWorkDetailViewState,
} from "./work-detail-view-state";

interface WorkDetailProps {
  projectId: string;
  onBack: () => void;
}

const AUTO_RUN_POLL_FAST_MS = 1200;
const AUTO_RUN_POLL_IDLE_MS = 4000;
const AUTO_RUN_IDLE_THRESHOLD = 2;

const WorkDetail = ({ projectId, onBack }: WorkDetailProps) => {
  const queryClient = useQueryClient();
  const [autoRunJob, setAutoRunJob] = useState<AutoRunJobResponse | null>(null);
  const [completedAutoRunJobId, setCompletedAutoRunJobId] = useState<string | null>(null);
  const [autoRunPollDelayMs, setAutoRunPollDelayMs] = useState(AUTO_RUN_POLL_FAST_MS);
  const baseSnapshotQueryKey = useMemo(() => buildBaseSnapshotQueryKey(projectId), [projectId]);

  const baseSnapshotQuery = useQuery({
    queryKey: baseSnapshotQueryKey,
    queryFn: () => fetchProjectSnapshot(projectId),
  });

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
  });

  const { viewState, setViewState } = useWorkDetailViewState(projectId, baseSnapshotQuery.data);
  const activeTab = viewState.tab;
  const focusedChapterId = viewState.chapterId;
  const visibleTarget = useMemo(() => resolveSnapshotTargetFromViewState(viewState), [viewState]);
  const snapshotQueryKey = useMemo(
    () => buildSnapshotQueryKey(projectId, visibleTarget),
    [projectId, visibleTarget]
  );

  const snapshotQuery = useQuery({
    queryKey: snapshotQueryKey,
    queryFn: () => fetchProjectSnapshot(projectId, visibleTarget.roomStage, visibleTarget.postId),
    enabled: Boolean(baseSnapshotQuery.data && visibleTarget.roomStage),
  });

  const snapshot = snapshotQuery.data;

  const applySnapshotToTarget = useCallback(
    (
      nextSnapshot: ProjectSnapshot,
      target = resolveSnapshotTargetFromSnapshot(nextSnapshot)
    ) => {
      queryClient.setQueryData<ProjectSnapshot>(buildSnapshotQueryKey(projectId, target), nextSnapshot);
      queryClient.setQueryData<ProjectSnapshot>(baseSnapshotQueryKey, nextSnapshot);
    },
    [baseSnapshotQueryKey, projectId, queryClient]
  );

  const applyVisibleSnapshot = useCallback(
    (nextSnapshot: ProjectSnapshot) => {
      applySnapshotToTarget(nextSnapshot, visibleTarget);
    },
    [applySnapshotToTarget, visibleTarget]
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
      setAutoRunPollDelayMs(AUTO_RUN_POLL_FAST_MS);
      if (job.snapshot) {
        applySnapshotToTarget(job.snapshot);
      }
      if (job.status === "completed") {
        if (job.steps.length > 0) {
          toast.success(`自动推进完成，已推进 ${job.steps.length} 步。`);
        } else {
          toast.info("自动推进未产生新步骤，当前可能卡在某个必经阶段。");
        }
      } else {
        toast.success("自动推进已开始，将按当前阻塞阶段依次推进讨论和产物。");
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
      setAutoRunPollDelayMs(AUTO_RUN_POLL_FAST_MS);
      toast.success("已请求暂停自动推进，当前步骤完成后会停止。");
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });

  // 页面加载时检查是否有正在运行的自动推进任务
  useEffect(() => {
    let cancelled = false;
    listAutoRunJobs(projectId).then((result) => {
      if (cancelled || !result.job) {
        return;
      }
      if (result.job.status === "running") {
        setAutoRunJob(result.job);
        setCompletedAutoRunJobId(null);
        setAutoRunPollDelayMs(AUTO_RUN_POLL_FAST_MS);
        toast.success("已恢复自动推进状态。");
      }
    });
    return () => { cancelled = true; };
  }, [projectId]);

  useEffect(() => {
    if (!autoRunJob || autoRunJob.status !== "running") {
      return;
    }

    let cancelled = false;
    let unchangedPolls = 0;
    const timer = window.setInterval(async () => {
      try {
        const nextJob = await getAutoRunJob(autoRunJob.job_id);
        if (cancelled) {
          return;
        }
        setAutoRunJob((current) => {
          const sameStatus = current?.status === nextJob.status;
          const sameStepCount = current?.steps.length === nextJob.steps.length;
          const sameUpdatedAt = current?.updated_at === nextJob.updated_at;
          const unchanged = sameStatus && sameStepCount && sameUpdatedAt;
          unchangedPolls = unchanged ? unchangedPolls + 1 : 0;
          const nextDelay = unchangedPolls >= AUTO_RUN_IDLE_THRESHOLD ? AUTO_RUN_POLL_IDLE_MS : AUTO_RUN_POLL_FAST_MS;
          setAutoRunPollDelayMs((currentDelay) => (currentDelay === nextDelay ? currentDelay : nextDelay));
          return nextJob;
        });
        if (nextJob.snapshot) {
          applySnapshotToTarget(nextJob.snapshot);
        }
      } catch (error) {
        if (!cancelled) {
          const message = error instanceof Error ? error.message : "自动推进轮询失败。";
          toast.error(message);
          setAutoRunPollDelayMs(AUTO_RUN_POLL_FAST_MS);
          setAutoRunJob((current) =>
            current?.job_id === autoRunJob.job_id ? { ...current, status: "failed", error: message } : current
          );
        }
      }
    }, autoRunPollDelayMs);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [applySnapshotToTarget, autoRunJob, autoRunPollDelayMs]);

  useEffect(() => {
    if (!autoRunJob || autoRunJob.job_id === completedAutoRunJobId) {
      return;
    }
    if (autoRunJob.status === "completed") {
      setAutoRunPollDelayMs(AUTO_RUN_POLL_FAST_MS);
      window.setTimeout(() => setCompletedAutoRunJobId(autoRunJob.job_id), 0);
      if (autoRunJob.steps.length > 0) {
        toast.success(`自动推进完成，已推进 ${autoRunJob.steps.length} 步。`);
      } else {
        toast.info("自动推进未产生新步骤，当前可能卡在某个必经阶段。");
      }
    } else if (autoRunJob.status === "paused") {
      setAutoRunPollDelayMs(AUTO_RUN_POLL_FAST_MS);
      window.setTimeout(() => setCompletedAutoRunJobId(autoRunJob.job_id), 0);
      toast.info("自动推进已暂停。");
    } else if (autoRunJob.status === "failed") {
      setAutoRunPollDelayMs(AUTO_RUN_POLL_FAST_MS);
      window.setTimeout(() => setCompletedAutoRunJobId(autoRunJob.job_id), 0);
      toast.error(autoRunJob.error || "自动推进失败。");
    }
  }, [autoRunJob, completedAutoRunJobId]);

  const handleJumpToRoom = async (stage: string) => {
    const nextTarget = { roomStage: stage, postId: null };
    if (autoRunJob?.status === "running") {
      const next = await fetchProjectSnapshot(projectId, stage, null);
      applySnapshotToTarget(next, nextTarget);
      setViewState((current) => ({ ...current, tab: "channels", roomStage: stage, postId: null }));
      return;
    }

    const next = await activateRoomMutation.mutateAsync(stage);
    applySnapshotToTarget(next, nextTarget);
    setViewState((current) => ({ ...current, tab: "channels", roomStage: stage, postId: null }));
  };

  const handleOpenPost = async (roomStage: string, postId: string) => {
    const next = await fetchProjectSnapshot(projectId, roomStage, postId);
    applySnapshotToTarget(next, { roomStage, postId });
    setViewState((current) => ({ ...current, tab: "posts", roomStage, postId }));
  };

  const handleJumpToChapter = (chapterId: string) => {
    setViewState((current) => ({ ...current, tab: "chapters", chapterId }));
  };

  if (baseSnapshotQuery.isLoading || snapshotQuery.isLoading || !snapshot) {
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
    { id: "content", label: "内容网络", icon: GitBranch },
    { id: "overview", label: "项目概览", icon: LayoutDashboard },
    { id: "chapters", label: "章节细节", icon: BookText },
  ];

  const autoRunBusy = autoRunMutation.isPending || autoRunJob?.status === "running";
  const autoRunPauseRequested = Boolean(autoRunJob?.payload?.pause_requested);
  const autoRunMetrics = autoRunJob?.payload?.metrics;
  const autoRunBlockingReason = autoRunMetrics?.last_blocking_message ?? autoRunMetrics?.last_blocking_reason;
  const autoRunPollLabel =
    autoRunJob?.status === "running"
      ? autoRunPollDelayMs > AUTO_RUN_POLL_FAST_MS
        ? "慢轮询"
        : "快轮询"
      : null;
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
  const autoRunFailureDetail =
    autoRunJob?.status === "failed"
      ? autoRunJob.error ?? autoRunMetrics?.error_category ?? "自动推进失败，请检查日志。"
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
                    {autoRunPollLabel ? ` · ${autoRunPollLabel}` : ""}
                  </div>
                ) : null}
                {autoRunFailureDetail ? (
                  <div
                    aria-live="polite"
                    className="max-w-[28rem] truncate rounded-full border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] text-red-700"
                    title={autoRunFailureDetail}
                  >
                    失败详情 {autoRunFailureDetail}
                  </div>
                ) : null}
                {autoRunBlockingReason ? (
                  <div className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-[11px] text-amber-700">
                    阻塞原因 {autoRunBlockingReason}
                  </div>
                ) : null}
                <span className="h-4 w-px bg-border" />
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const active = activeTab === item.id;
                  return (
                    <button
                      key={item.id}
                      aria-label={`tab-${item.id}`}
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] transition ${
                        active
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-border bg-white text-muted-foreground hover:border-primary/40 hover:text-foreground"
                      }`}
                      onClick={() => setViewState({ tab: item.id })}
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
              onSnapshotChange={applyVisibleSnapshot}
              onActivateRoom={handleJumpToRoom}
              isRoomSwitching={activateRoomMutation.isPending}
            />
          ) : null}

          {activeTab === "posts" ? (
            <ChannelPostWorkspace
              projectId={projectId}
              snapshot={snapshot}
              onSnapshotChange={applyVisibleSnapshot}
              onActivateRoom={handleJumpToRoom}
              onSelectPost={(postId) => setViewState((current) => ({ ...current, postId }))}
              isRoomSwitching={activateRoomMutation.isPending}
            />
          ) : null}

          {activeTab === "materials" ? (
            <PublicMaterialsView
              projectId={projectId}
              snapshot={snapshot}
              onSnapshotChange={applyVisibleSnapshot}
              onOpenPost={handleOpenPost}
            />
          ) : null}

          {activeTab === "content" ? <ContentNetworkView snapshot={snapshot} /> : null}

          {activeTab === "overview" ? (
            <ProjectOverview
              snapshot={snapshot}
              onJumpToRoom={handleJumpToRoom}
              onJumpToChapter={handleJumpToChapter}
              onSnapshotChange={applyVisibleSnapshot}
            />
          ) : null}

          {activeTab === "chapters" ? (
            <ChapterDetail
              projectId={projectId}
              snapshot={snapshot}
              activeChapterId={focusedChapterId}
              onChapterChange={(chapterId) => setViewState((current) => ({ ...current, chapterId }))}
              onSnapshotChange={applyVisibleSnapshot}
            />
          ) : null}
        </section>
      </div>
    </div>
  );
};

export default WorkDetail;
