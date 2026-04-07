import { useCallback, useEffect, useMemo } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import type { ProjectSnapshot } from "@/lib/types";

export type NavTab = "channels" | "posts" | "materials" | "content" | "overview" | "chapters";

export interface WorkDetailViewState {
  tab: NavTab;
  roomStage: string | null;
  postId: string | null;
  chapterId: string | null;
}

export interface SnapshotTarget {
  roomStage: string | null;
  postId: string | null;
}

type LegacyWorkDetailViewState = {
  activeTab?: NavTab;
  viewedRoomStage?: string | null;
  focusedChapterId?: string | null;
  selectedPostId?: string | null;
};

type SetViewStateOptions = {
  replace?: boolean;
};

type ViewStateUpdater =
  | Partial<WorkDetailViewState>
  | ((current: WorkDetailViewState) => WorkDetailViewState);

const WORK_DETAIL_VIEW_STORAGE_KEY = "agentworld:work-detail-view";
const DEFAULT_TAB: NavTab = "channels";
const VALID_TABS = new Set<NavTab>(["channels", "posts", "materials", "content", "overview", "chapters"]);
const VIEW_QUERY_KEYS = ["tab", "room", "post", "chapter"] as const;

function normalizeNullableString(value: string | null | undefined): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

export function loadLegacyWorkDetailViewState(projectId: string): Partial<WorkDetailViewState> {
  if (typeof window === "undefined") {
    return {};
  }

  try {
    const raw = window.sessionStorage.getItem(`${WORK_DETAIL_VIEW_STORAGE_KEY}:${projectId}`);
    if (!raw) {
      return {};
    }

    const parsed = JSON.parse(raw) as LegacyWorkDetailViewState;
    return {
      tab: parsed.activeTab && VALID_TABS.has(parsed.activeTab) ? parsed.activeTab : DEFAULT_TAB,
      roomStage: normalizeNullableString(parsed.viewedRoomStage),
      postId: normalizeNullableString(parsed.selectedPostId),
      chapterId: normalizeNullableString(parsed.focusedChapterId),
    };
  } catch {
    return {};
  }
}

export function hasWorkDetailQueryParams(search: string): boolean {
  const params = new URLSearchParams(search);
  return VIEW_QUERY_KEYS.some((key) => params.has(key));
}

export function readWorkDetailViewState(
  search: string,
  legacyState?: Partial<WorkDetailViewState>
): WorkDetailViewState {
  const params = new URLSearchParams(search);
  const hasQueryState = hasWorkDetailQueryParams(search);

  const tabCandidate = hasQueryState ? params.get("tab") : legacyState?.tab;
  const roomCandidate = hasQueryState ? params.get("room") : legacyState?.roomStage;
  const postCandidate = hasQueryState ? params.get("post") : legacyState?.postId;
  const chapterCandidate = hasQueryState ? params.get("chapter") : legacyState?.chapterId;

  return {
    tab: tabCandidate && VALID_TABS.has(tabCandidate as NavTab) ? (tabCandidate as NavTab) : DEFAULT_TAB,
    roomStage: normalizeNullableString(roomCandidate),
    postId: normalizeNullableString(postCandidate),
    chapterId: normalizeNullableString(chapterCandidate),
  };
}

export function areWorkDetailViewStatesEqual(
  left: WorkDetailViewState,
  right: WorkDetailViewState
): boolean {
  return (
    left.tab === right.tab &&
    left.roomStage === right.roomStage &&
    left.postId === right.postId &&
    left.chapterId === right.chapterId
  );
}

export function buildWorkDetailSearch(search: string, viewState: WorkDetailViewState): string {
  const params = new URLSearchParams(search);

  params.set("tab", viewState.tab);

  if (viewState.roomStage) {
    params.set("room", viewState.roomStage);
  } else {
    params.delete("room");
  }

  if (viewState.postId) {
    params.set("post", viewState.postId);
  } else {
    params.delete("post");
  }

  if (viewState.chapterId) {
    params.set("chapter", viewState.chapterId);
  } else {
    params.delete("chapter");
  }

  const next = params.toString();
  return next ? `?${next}` : "";
}

export function normalizeWorkDetailViewState(
  rawState: WorkDetailViewState,
  snapshot: ProjectSnapshot | undefined
): WorkDetailViewState {
  if (!snapshot) {
    return rawState;
  }

  const rooms = snapshot.rooms ?? [];
  const fallbackRoomStage = snapshot.current_room?.stage ?? rooms[0]?.stage ?? null;
  const validRoomStage =
    rawState.roomStage && rooms.some((room) => room.stage === rawState.roomStage)
      ? rawState.roomStage
      : fallbackRoomStage;

  const roomPosts = validRoomStage ? snapshot.channel_posts_by_room?.[validRoomStage] ?? [] : [];

  let postId = rawState.postId;
  if (rawState.tab === "posts") {
    postId = postId && roomPosts.some((post) => post.post_id === postId) ? postId : (roomPosts[0]?.post_id ?? null);
  }

  const chapters = snapshot.chapters ?? [];
  let chapterId = rawState.chapterId;
  if (rawState.tab === "chapters") {
    const chapterExists = chapterId ? chapters.some((chapter) => chapter.chapter_id === chapterId) : false;
    if (!chapterExists) {
      const latestDraft = [...chapters]
        .sort((left, right) => right.chapter_number - left.chapter_number)
        .find((chapter) => chapter.status === "drafted");
      chapterId = latestDraft?.chapter_id ?? chapters[0]?.chapter_id ?? null;
    }
  }

  return {
    tab: rawState.tab,
    roomStage: validRoomStage,
    postId,
    chapterId,
  };
}

export function resolveSnapshotTargetFromViewState(viewState: WorkDetailViewState): SnapshotTarget {
  return {
    roomStage: viewState.roomStage,
    postId: viewState.tab === "posts" ? viewState.postId : null,
  };
}

export function resolveSnapshotTargetFromSnapshot(snapshot: ProjectSnapshot): SnapshotTarget {
  return {
    roomStage: snapshot.current_room?.stage ?? null,
    postId: snapshot.current_post?.post_id ?? null,
  };
}

export function buildSnapshotQueryKey(projectId: string, target: SnapshotTarget) {
  return ["snapshot", projectId, target.roomStage ?? "", target.postId ?? ""] as const;
}

export function buildBaseSnapshotQueryKey(projectId: string) {
  return ["snapshot", projectId, "__base__", ""] as const;
}

export function useWorkDetailViewState(projectId: string, snapshot: ProjectSnapshot | undefined) {
  const location = useLocation();
  const navigate = useNavigate();

  const legacyState = useMemo(() => loadLegacyWorkDetailViewState(projectId), [projectId]);
  const rawViewState = useMemo(
    () => readWorkDetailViewState(location.search, legacyState),
    [legacyState, location.search]
  );
  const hasQueryState = useMemo(() => hasWorkDetailQueryParams(location.search), [location.search]);
  const viewState = useMemo(
    () => normalizeWorkDetailViewState(rawViewState, snapshot),
    [rawViewState, snapshot]
  );

  useEffect(() => {
    if (!snapshot) {
      return;
    }
    if (hasQueryState && areWorkDetailViewStatesEqual(rawViewState, viewState)) {
      return;
    }
    navigate({ search: buildWorkDetailSearch(location.search, viewState) }, { replace: true });
  }, [hasQueryState, location.search, navigate, rawViewState, snapshot, viewState]);

  const setViewState = useCallback(
    (updater: ViewStateUpdater, options?: SetViewStateOptions) => {
      const nextState =
        typeof updater === "function"
          ? updater(viewState)
          : {
              ...viewState,
              ...updater,
            };
      navigate(
        {
          search: buildWorkDetailSearch(location.search, nextState),
        },
        { replace: options?.replace ?? false }
      );
    },
    [location.search, navigate, viewState]
  );

  return {
    viewState,
    setViewState,
  };
}
