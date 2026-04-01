import type { RollbackRequest } from "./types";

export function compareRollbackRequests(left: RollbackRequest, right: RollbackRequest): number {
  const leftSeverity = left.severity === "hard" ? 0 : 1;
  const rightSeverity = right.severity === "hard" ? 0 : 1;
  if (leftSeverity !== rightSeverity) {
    return leftSeverity - rightSeverity;
  }
  return right.created_at.localeCompare(left.created_at);
}

export function resolveRollbackRouteLabel(
  request: RollbackRequest,
  roomTitleByStage: Record<string, string>,
  fallbackLabel: (stage: string) => string
): string {
  const sourceLabel = roomTitleByStage[request.source_room_stage] ?? fallbackLabel(request.source_room_stage);
  const targetLabel = roomTitleByStage[request.target_room_stage] ?? fallbackLabel(request.target_room_stage);
  return `${sourceLabel} -> ${targetLabel}`;
}

export function resolveRollbackRelationLabel(request: RollbackRequest, currentRoomStage: string): string {
  if (request.target_room_stage === currentRoomStage) {
    return request.severity === "hard" ? "当前频道待修补" : "当前频道补充中";
  }
  if (request.source_room_stage === currentRoomStage) {
    return request.severity === "hard" ? "当前频道等待上游修复" : "当前频道已发起补充请求";
  }
  return "跨频道回退";
}

export function resolveRollbackSeverityLabel(severity: RollbackRequest["severity"]): string {
  return severity === "hard" ? "硬回退" : "软回退";
}

export function resolveRollbackStatusLabel(status: RollbackRequest["status"]): string {
  if (status === "open") {
    return "处理中";
  }
  if (status === "resolved") {
    return "已解决";
  }
  return "已归档";
}

export function buildRoomRollbackBadge(
  roomStage: string,
  requests: RollbackRequest[]
): { label: string; className: string } | null {
  const openRequests = requests.filter((request) => request.status === "open");
  const incomingHard = openRequests.filter(
    (request) => request.target_room_stage === roomStage && request.severity === "hard"
  ).length;
  if (incomingHard) {
    return {
      label: `待修补 ${incomingHard}`,
      className: "border-amber-300 bg-amber-50 text-amber-700",
    };
  }

  const outgoingHard = openRequests.filter(
    (request) => request.source_room_stage === roomStage && request.severity === "hard"
  ).length;
  if (outgoingHard) {
    return {
      label: `回退中 ${outgoingHard}`,
      className: "border-rose-300 bg-rose-50 text-rose-700",
    };
  }

  const incomingSoft = openRequests.filter(
    (request) => request.target_room_stage === roomStage && request.severity === "soft"
  ).length;
  if (incomingSoft) {
    return {
      label: `补充请求 ${incomingSoft}`,
      className: "border-sky-300 bg-sky-50 text-sky-700",
    };
  }

  const outgoingSoft = openRequests.filter(
    (request) => request.source_room_stage === roomStage && request.severity === "soft"
  ).length;
  if (outgoingSoft) {
    return {
      label: `待跟进 ${outgoingSoft}`,
      className: "border-indigo-300 bg-indigo-50 text-indigo-700",
    };
  }

  return null;
}
