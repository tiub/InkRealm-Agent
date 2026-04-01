import { describe, expect, it } from "vitest";

import {
  buildRoomRollbackBadge,
  compareRollbackRequests,
  resolveRollbackRelationLabel,
  resolveRollbackRouteLabel,
  resolveRollbackSeverityLabel,
  resolveRollbackStatusLabel,
} from "./rollback-ui";
import type { RollbackRequest } from "./types";

function createRollbackRequest(overrides: Partial<RollbackRequest> = {}): RollbackRequest {
  return {
    rollback_id: overrides.rollback_id ?? "rb-1",
    project_id: overrides.project_id ?? "proj-1",
    source_room_stage: overrides.source_room_stage ?? "stage3_director",
    target_room_stage: overrides.target_room_stage ?? "stage2_outline",
    severity: overrides.severity ?? "hard",
    reason: overrides.reason ?? "Need a stronger setup before the chapter can proceed.",
    expected_fix: overrides.expected_fix ?? "Add the missing setup to the upstream room.",
    status: overrides.status ?? "open",
    source_acceptance_item_id: overrides.source_acceptance_item_id ?? null,
    target_acceptance_item_id: overrides.target_acceptance_item_id ?? null,
    source_chain_id: overrides.source_chain_id ?? null,
    source_packet_id: overrides.source_packet_id ?? null,
    resolution_note: overrides.resolution_note ?? null,
    created_at: overrides.created_at ?? "2026-04-01T10:00:00Z",
    updated_at: overrides.updated_at ?? "2026-04-01T10:00:00Z",
    resolved_at: overrides.resolved_at ?? null,
  };
}

describe("rollback-ui helpers", () => {
  it("sorts hard rollbacks before soft ones and newer items first within the same severity", () => {
    const openSoft = createRollbackRequest({
      rollback_id: "soft-new",
      severity: "soft",
      created_at: "2026-04-01T11:00:00Z",
    });
    const openHardOld = createRollbackRequest({
      rollback_id: "hard-old",
      severity: "hard",
      created_at: "2026-04-01T09:00:00Z",
    });
    const openHardNew = createRollbackRequest({
      rollback_id: "hard-new",
      severity: "hard",
      created_at: "2026-04-01T12:00:00Z",
    });

    const ordered = [openSoft, openHardOld, openHardNew].sort(compareRollbackRequests);

    expect(ordered.map((item) => item.rollback_id)).toEqual(["hard-new", "hard-old", "soft-new"]);
  });

  it("builds route labels with room-title overrides and a fallback stage label", () => {
    const request = createRollbackRequest({
      source_room_stage: "stage3_director",
      target_room_stage: "custom_room",
    });

    const route = resolveRollbackRouteLabel(
      request,
      {
        stage3_director: "章节频道",
      },
      (stage) => `fallback:${stage}`
    );

    expect(route).toBe("章节频道 -> fallback:custom_room");
  });

  it("returns relation labels from the current room perspective", () => {
    const hardIncoming = createRollbackRequest({
      severity: "hard",
      source_room_stage: "stage3_director",
      target_room_stage: "stage2_outline",
    });
    const softOutgoing = createRollbackRequest({
      severity: "soft",
      source_room_stage: "stage2_outline",
      target_room_stage: "stage1_world",
    });

    expect(resolveRollbackRelationLabel(hardIncoming, "stage2_outline")).toBe("当前频道待修补");
    expect(resolveRollbackRelationLabel(softOutgoing, "stage2_outline")).toBe("当前频道已发起补充请求");
    expect(resolveRollbackRelationLabel(hardIncoming, "stage1_world")).toBe("跨频道回退");
  });

  it("builds room badges with hard rollback states taking priority over soft ones", () => {
    const incomingSoft = createRollbackRequest({
      rollback_id: "soft-in",
      severity: "soft",
      source_room_stage: "stage3_director",
      target_room_stage: "stage2_outline",
    });
    const outgoingHard = createRollbackRequest({
      rollback_id: "hard-out",
      severity: "hard",
      source_room_stage: "stage2_outline",
      target_room_stage: "stage1_world",
    });
    const resolvedHard = createRollbackRequest({
      rollback_id: "hard-resolved",
      severity: "hard",
      source_room_stage: "stage2_outline",
      target_room_stage: "stage1_world",
      status: "resolved",
    });

    expect(buildRoomRollbackBadge("stage2_outline", [incomingSoft, outgoingHard, resolvedHard])).toEqual({
      label: "回退中 1",
      className: "border-rose-300 bg-rose-50 text-rose-700",
    });
    expect(buildRoomRollbackBadge("stage1_world", [incomingSoft])).toBeNull();
  });

  it("maps severity and status labels for display", () => {
    expect(resolveRollbackSeverityLabel("hard")).toBe("硬回退");
    expect(resolveRollbackSeverityLabel("soft")).toBe("软回退");
    expect(resolveRollbackStatusLabel("open")).toBe("处理中");
    expect(resolveRollbackStatusLabel("resolved")).toBe("已解决");
    expect(resolveRollbackStatusLabel("archived")).toBe("已归档");
  });
});
