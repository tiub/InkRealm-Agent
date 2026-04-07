import { useCallback, useState } from "react";
import { toast } from "sonner";

import { streamChat, streamRegenerateChatReply, truncateChatHistory } from "@/lib/api";
import { formatDate } from "@/lib/story";
import type { ChatJobPreview, ProjectSnapshot } from "@/lib/types";

export type ConversationStatus =
  | "idle"
  | "sending"
  | "streaming"
  | "sync_failed_but_persisted"
  | "failed_not_persisted";

type SendOptions = {
  message?: string;
  acceptanceItemId?: string | null;
  restoreDraftOnError?: boolean;
};

type RollbackOptions = {
  packetId: string;
  chainId?: string | null;
  inclusive?: boolean;
};

type RegenerateOptions = {
  packetId: string;
  chainId?: string | null;
};

type QuoteOptions = {
  label: string;
  timestamp: string;
  content: string;
};

interface UseConversationControllerInput {
  projectId: string;
  roomStage: string;
  postId?: string | null;
  chainId: string;
  fetchLatestSnapshot: () => Promise<ProjectSnapshot>;
  onSnapshotChange: (snapshot: ProjectSnapshot) => void;
}

function countVisibleStreamPreview(snapshot: Pick<ProjectSnapshot, "stream_preview"> | ChatJobPreview | null | undefined): number {
  return (snapshot?.stream_preview ?? []).filter((item) => item.content.trim() || item.label.trim()).length;
}

function latestConversationTimestamp(snapshot: Pick<ProjectSnapshot, "conversation"> | ChatJobPreview | null | undefined): string {
  const conversation = snapshot?.conversation ?? [];
  return conversation[conversation.length - 1]?.timestamp ?? "";
}

function totalConversationContentLength(snapshot: Pick<ProjectSnapshot, "conversation"> | ChatJobPreview | null | undefined): number {
  return (snapshot?.conversation ?? []).reduce((total, item) => total + item.content.trim().length, 0);
}

function preferFresherSnapshot(current: ProjectSnapshot | null, candidate: ProjectSnapshot): ProjectSnapshot {
  if (!current) {
    return candidate;
  }

  if (candidate.conversation.length !== current.conversation.length) {
    return candidate.conversation.length > current.conversation.length ? candidate : current;
  }

  const currentTimestamp = latestConversationTimestamp(current);
  const candidateTimestamp = latestConversationTimestamp(candidate);
  if (candidateTimestamp !== currentTimestamp) {
    return candidateTimestamp > currentTimestamp ? candidate : current;
  }

  const currentContentLength = totalConversationContentLength(current);
  const candidateContentLength = totalConversationContentLength(candidate);
  if (candidateContentLength !== currentContentLength) {
    return candidateContentLength > currentContentLength ? candidate : current;
  }

  const currentPreviewCount = countVisibleStreamPreview(current);
  const candidatePreviewCount = countVisibleStreamPreview(candidate);
  if (candidatePreviewCount !== currentPreviewCount) {
    return candidatePreviewCount < currentPreviewCount ? candidate : current;
  }

  return candidate;
}

async function settleLatestSnapshot(
  fetchLatestSnapshot: () => Promise<ProjectSnapshot>,
  seedSnapshot: ProjectSnapshot | null,
  onSnapshotChange: (snapshot: ProjectSnapshot) => void
): Promise<ProjectSnapshot> {
  let bestSnapshot = seedSnapshot;
  const attempts = seedSnapshot && countVisibleStreamPreview(seedSnapshot) > 0 ? 3 : 1;

  for (let attempt = 0; attempt < attempts; attempt += 1) {
    const candidate = await fetchLatestSnapshot();
    const preferred = preferFresherSnapshot(bestSnapshot, candidate);
    if (preferred !== bestSnapshot) {
      bestSnapshot = preferred;
      onSnapshotChange(bestSnapshot);
    }
    if (countVisibleStreamPreview(bestSnapshot) === 0) {
      break;
    }
    if (attempt < attempts - 1) {
      await new Promise((resolve) => window.setTimeout(resolve, 250 * (attempt + 1)));
    }
  }

  if (!bestSnapshot) {
    throw new Error("Failed to load the latest snapshot.");
  }
  return bestSnapshot;
}

function buildQuotedReplyDraft(label: string, timestamp: string, content: string, existingDraft: string): string {
  const normalizedContent = content.trim().replace(/\n{3,}/g, "\n\n");
  const excerpt = normalizedContent.length > 280 ? `${normalizedContent.slice(0, 280).trimEnd()}...` : normalizedContent;
  const quotedLines = excerpt
    .split("\n")
    .map((line) => `> ${line}`)
    .join("\n");
  const quoteBlock = `引用消息：${label}（${formatDate(timestamp)}）\n${quotedLines}\n\n请围绕这条消息继续：`;
  const trimmedExisting = existingDraft.trim();
  if (!trimmedExisting) {
    return quoteBlock;
  }
  return `${trimmedExisting}\n\n${quoteBlock}`;
}

export function useConversationController({
  projectId,
  roomStage,
  postId = null,
  chainId,
  fetchLatestSnapshot,
  onSnapshotChange,
}: UseConversationControllerInput) {
  const [draft, setDraftState] = useState("");
  const [streamPreview, setStreamPreview] = useState<ChatJobPreview | null>(null);
  const [status, setStatus] = useState<ConversationStatus>("idle");
  const [isRollingBack, setIsRollingBack] = useState(false);
  const [isRegenerating, setIsRegenerating] = useState(false);

  const setDraft = useCallback((value: string | ((current: string) => string)) => {
    setDraftState((current) => (typeof value === "function" ? value(current) : value));
    setStatus((current) => (current === "sending" || current === "streaming" ? current : "idle"));
  }, []);

  const send = useCallback(
    async ({ message, acceptanceItemId = null, restoreDraftOnError = true }: SendOptions = {}): Promise<ConversationStatus> => {
      const nextDraft = message ?? draft;
      const trimmed = nextDraft.trim();
      if (!trimmed || !roomStage || !chainId || status === "sending" || status === "streaming") {
        return status;
      }

      let didSyncSnapshot = false;
      let bestSyncedSnapshot: ProjectSnapshot | null = null;
      let finalStatus: ConversationStatus = "sending";
      let streamErrorMessage: string | null = null;

      try {
        if (restoreDraftOnError) {
          setDraftState("");
        }
        setStreamPreview(null);
        setStatus("sending");

        await streamChat(
          projectId,
          {
            message: trimmed,
            chain_id: chainId,
            room_stage: roomStage,
            post_id: postId ?? undefined,
            acceptance_item_id: acceptanceItemId ?? undefined,
          },
          {
            onUpdate: (payload) => {
              if (payload.preview) {
                setStreamPreview(payload.preview);
                setStatus("streaming");
              }
            },
            onComplete: (payload) => {
              if (payload.snapshot) {
                bestSyncedSnapshot = payload.snapshot;
                onSnapshotChange(payload.snapshot);
                didSyncSnapshot = true;
              }
              setStreamPreview(null);
              setStatus("idle");
            },
            onError: (payload) => {
              if (payload.snapshot) {
                bestSyncedSnapshot = payload.snapshot;
                onSnapshotChange(payload.snapshot);
                didSyncSnapshot = true;
              }
              setStreamPreview(null);
              streamErrorMessage = payload.error ?? "发送失败。";
              setStatus(payload.snapshot ? "sync_failed_but_persisted" : "failed_not_persisted");
              toast.error(streamErrorMessage);
            },
          }
        );

        if (streamErrorMessage) {
          if (didSyncSnapshot) {
            try {
              bestSyncedSnapshot = await settleLatestSnapshot(fetchLatestSnapshot, bestSyncedSnapshot, onSnapshotChange);
              didSyncSnapshot = true;
            } catch {
              // Keep the snapshot from the terminal stream event when the refresh fails.
            }
          }
          finalStatus = didSyncSnapshot ? "sync_failed_but_persisted" : "failed_not_persisted";
          throw new Error(streamErrorMessage);
        }

        try {
          bestSyncedSnapshot = await settleLatestSnapshot(fetchLatestSnapshot, bestSyncedSnapshot, onSnapshotChange);
          didSyncSnapshot = true;
        } catch {
          if (!didSyncSnapshot) {
            finalStatus = "sync_failed_but_persisted";
            toast.error("消息已发送，但同步最新快照失败。");
          }
        }

        if (finalStatus !== "sync_failed_but_persisted") {
          finalStatus = "idle";
        }
        return finalStatus;
      } catch (error) {
        if (finalStatus !== "sync_failed_but_persisted") {
          finalStatus = "failed_not_persisted";
          if (restoreDraftOnError) {
            setDraftState(nextDraft);
          }
          if (!streamErrorMessage) {
            toast.error(error instanceof Error ? error.message : "发送失败。");
          }
        }
        return finalStatus;
      } finally {
        setStreamPreview(null);
        setStatus(finalStatus);
      }
    },
    [chainId, draft, fetchLatestSnapshot, onSnapshotChange, postId, projectId, roomStage, status]
  );

  const rollback = useCallback(
    async ({ packetId, chainId: targetChainId, inclusive = false }: RollbackOptions) => {
      if (!packetId || !roomStage || !chainId || isRollingBack) {
        return null;
      }

      try {
        setIsRollingBack(true);
        setStreamPreview(null);
        const result = await truncateChatHistory(projectId, {
          packet_id: packetId,
          chain_id: targetChainId ?? chainId,
          room_stage: roomStage,
          ...(postId ? { post_id: postId } : {}),
          ...(inclusive ? { inclusive: true } : {}),
        });

        let nextSnapshot = result.snapshot;
        try {
          const refreshedSnapshot = await fetchLatestSnapshot();
          if (refreshedSnapshot) {
            nextSnapshot = refreshedSnapshot;
          }
        } catch {
          // Fall back to the mutation response snapshot when refresh fails.
        }

        onSnapshotChange(nextSnapshot);
        toast.success(
          result.deleted_packet_count > 0
            ? inclusive
              ? `已回退，删除了包含当前消息在内的 ${result.deleted_packet_count} 条消息。`
              : `已回退，删除了 ${result.deleted_packet_count} 条后续消息。`
            : "这里已经是当前链尾了。"
        );
        setStatus("idle");
        return { ...result, snapshot: nextSnapshot };
      } catch (error) {
        toast.error(error instanceof Error ? error.message : "回退聊天失败。");
        return null;
      } finally {
        setIsRollingBack(false);
      }
    },
    [chainId, fetchLatestSnapshot, isRollingBack, onSnapshotChange, postId, projectId, roomStage]
  );

  const regenerate = useCallback(
    async ({ packetId, chainId: targetChainId }: RegenerateOptions) => {
      if (!packetId || !roomStage || !chainId || isRegenerating) {
        return null;
      }

      const effectiveChainId = targetChainId ?? chainId;
      let didSyncSnapshot = false;
      let bestSyncedSnapshot: ProjectSnapshot | null = null;
      let finalStatus: ConversationStatus = "sending";
      let streamErrorMessage: string | null = null;

      try {
        setIsRegenerating(true);
        setStreamPreview(null);
        setStatus("sending");

        const truncateResult = await truncateChatHistory(projectId, {
          packet_id: packetId,
          chain_id: effectiveChainId,
          room_stage: roomStage,
          ...(postId ? { post_id: postId } : {}),
        });
        bestSyncedSnapshot = truncateResult.snapshot;
        onSnapshotChange(truncateResult.snapshot);
        didSyncSnapshot = true;

        await streamRegenerateChatReply(
          projectId,
          {
            packet_id: packetId,
            chain_id: effectiveChainId,
            room_stage: roomStage,
            ...(postId ? { post_id: postId } : {}),
          },
          {
            onUpdate: (payload) => {
              if (payload.preview) {
                setStreamPreview(payload.preview);
                setStatus("streaming");
              }
            },
            onComplete: (payload) => {
              if (payload.snapshot) {
                bestSyncedSnapshot = payload.snapshot;
                onSnapshotChange(payload.snapshot);
                didSyncSnapshot = true;
              }
              setStreamPreview(null);
              setStatus("idle");
            },
            onError: (payload) => {
              if (payload.snapshot) {
                bestSyncedSnapshot = payload.snapshot;
                onSnapshotChange(payload.snapshot);
                didSyncSnapshot = true;
              }
              setStreamPreview(null);
              streamErrorMessage = payload.error ?? "重新生成回复失败。";
              setStatus(payload.snapshot ? "sync_failed_but_persisted" : "failed_not_persisted");
              toast.error(streamErrorMessage);
            },
          }
        );

        if (streamErrorMessage) {
          if (didSyncSnapshot) {
            try {
              bestSyncedSnapshot = await settleLatestSnapshot(fetchLatestSnapshot, bestSyncedSnapshot, onSnapshotChange);
            } catch {
              // Keep the latest synced snapshot when refresh fails.
            }
          }
          finalStatus = didSyncSnapshot ? "sync_failed_but_persisted" : "failed_not_persisted";
          throw new Error(streamErrorMessage);
        }

        let nextSnapshot = bestSyncedSnapshot ?? truncateResult.snapshot;
        try {
          nextSnapshot = await settleLatestSnapshot(fetchLatestSnapshot, nextSnapshot, onSnapshotChange);
        } catch {
          // Fall back to the best available snapshot when refresh fails.
        }

        toast.success("已从这条用户消息重新回答。");
        finalStatus = "idle";
        return { ...truncateResult, snapshot: nextSnapshot };
      } catch (error) {
        if (!streamErrorMessage) {
          finalStatus = didSyncSnapshot ? "sync_failed_but_persisted" : "failed_not_persisted";
          toast.error(error instanceof Error ? error.message : "重新生成回复失败。");
        }
        return null;
      } finally {
        setStreamPreview(null);
        setStatus(finalStatus);
        setIsRegenerating(false);
      }
    },
    [chainId, fetchLatestSnapshot, isRegenerating, onSnapshotChange, postId, projectId, roomStage]
  );

  const quote = useCallback(
    ({ label, timestamp, content }: QuoteOptions) => {
      const nextDraft = buildQuotedReplyDraft(label, timestamp, content, draft);
      setDraftState(nextDraft);
      setStatus("idle");
      return nextDraft;
    },
    [draft]
  );

  return {
    draft,
    setDraft,
    status,
    isSending: status === "sending" || status === "streaming",
    streamPreview,
    send,
    rollback,
    regenerate,
    quote,
    isRollingBack,
    isRegenerating,
  };
}
