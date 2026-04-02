import { useEffect, useMemo, useState } from "react";
import { ArrowUpRight, BookOpenText, Link2, Wrench } from "lucide-react";
import { toast } from "sonner";

import { resolveMaterialImpact } from "@/lib/api";
import { formatDate } from "@/lib/story";
import type { MaterialImpactLink, ProjectSnapshot, PublicMaterial } from "@/lib/types";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { ScrollArea } from "./ui/scroll-area";
import { Textarea } from "./ui/textarea";

interface PublicMaterialsViewProps {
  projectId: string;
  snapshot: ProjectSnapshot;
  onSnapshotChange: (snapshot: ProjectSnapshot) => void;
  onOpenPost: (roomStage: string, postId: string) => void;
}

function resolveImpactTargetLabel(impact: MaterialImpactLink): string {
  if (impact.target_type === "channel_post") {
    return `帖子 ${impact.target_id}`;
  }
  if (impact.target_type === "chapter") {
    return `章节 ${impact.target_id}`;
  }
  if (impact.target_type === "artifact") {
    return `产物 ${impact.target_id}`;
  }
  return `设定 ${impact.target_id}`;
}

const EMPTY_MATERIALS: PublicMaterial[] = [];

const PublicMaterialsView = ({ projectId, snapshot, onSnapshotChange, onOpenPost }: PublicMaterialsViewProps) => {
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "disputed">("all");
  const materials = snapshot.public_materials ?? EMPTY_MATERIALS;
  const filteredMaterials = useMemo(() => {
    return materials.filter((material) => (statusFilter === "all" ? true : material.status === statusFilter));
  }, [materials, statusFilter]);

  const [selectedMaterialId, setSelectedMaterialId] = useState<string | null>(materials[0]?.material_id ?? null);
  const [resolutionNote, setResolutionNote] = useState("");
  const [busyImpactId, setBusyImpactId] = useState<string | null>(null);

  useEffect(() => {
    if (!filteredMaterials.length) {
      setSelectedMaterialId(null);
      return;
    }
    if (!selectedMaterialId || !filteredMaterials.some((material) => material.material_id === selectedMaterialId)) {
      setSelectedMaterialId(filteredMaterials[0].material_id);
    }
  }, [filteredMaterials, selectedMaterialId]);

  const selectedMaterial =
    filteredMaterials.find((material) => material.material_id === selectedMaterialId) ??
    filteredMaterials[0] ??
    null;

  const handleResolveImpact = async (material: PublicMaterial, impact: MaterialImpactLink) => {
    try {
      setBusyImpactId(impact.impact_id);
      const next = await resolveMaterialImpact(projectId, material.material_id, impact.impact_id, resolutionNote);
      onSnapshotChange(next);
      setResolutionNote("");
      toast.success("影响项已标记为已处理。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "更新影响项失败。");
    } finally {
      setBusyImpactId(null);
    }
  };

  return (
    <div className="grid h-full min-h-0 gap-3 xl:grid-cols-[320px_minmax(0,1fr)]">
      <aside className="panel-border flex min-h-0 flex-col rounded-[24px] bg-white">
        <div className="border-b border-border px-5 py-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">公共资料区</div>
              <div className="mt-1 text-base font-semibold text-foreground">全项目可见资料</div>
            </div>
            <Badge variant="outline">{filteredMaterials.length} 条</Badge>
          </div>
          <div className="mt-4">
            <select
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value as "all" | "active" | "disputed")}
            >
              <option value="all">全部状态</option>
              <option value="active">仅 active</option>
              <option value="disputed">仅 disputed</option>
            </select>
          </div>
        </div>

        <ScrollArea className="min-h-0 flex-1 px-3 py-3">
          <div className="space-y-2">
            {filteredMaterials.length ? (
              filteredMaterials.map((material) => {
                const selected = material.material_id === selectedMaterial?.material_id;
                return (
                  <button
                    key={material.material_id}
                    type="button"
                    onClick={() => setSelectedMaterialId(material.material_id)}
                    className={`w-full rounded-[18px] border px-3 py-3 text-left transition ${
                      selected ? "border-primary bg-primary/8 shadow-sm" : "border-border bg-background hover:border-primary/35"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="truncate text-sm font-semibold text-foreground">{material.title}</div>
                        <div className="mt-1 text-[11px] text-muted-foreground">
                          {material.domain} · {material.room_stage}
                        </div>
                      </div>
                      <Badge variant="outline">{material.status}</Badge>
                    </div>
                    <div className="mt-2 text-xs text-muted-foreground">
                      v{material.current_version} · 影响项 {material.impact_count ?? 0} · 更新于 {formatDate(material.updated_at)}
                    </div>
                  </button>
                );
              })
            ) : (
              <div className="rounded-[18px] border border-dashed border-border px-4 py-6 text-sm text-muted-foreground">
                当前还没有进入公共资料区的条目。
              </div>
            )}
          </div>
        </ScrollArea>
      </aside>

      <section className="panel-border min-h-0 rounded-[24px] bg-white">
        <ScrollArea className="h-full px-5 py-5">
          {selectedMaterial ? (
            <div className="space-y-5">
              <div className="rounded-[24px] border border-border bg-accent/25 p-5">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">当前有效版本</div>
                    <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">{selectedMaterial.title}</div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Badge variant="outline">{selectedMaterial.status}</Badge>
                    <Badge variant="outline">v{selectedMaterial.current_version}</Badge>
                  </div>
                </div>
                <div className="mt-4 flex flex-wrap gap-2">
                  <Badge variant="outline">{selectedMaterial.domain}</Badge>
                  <Badge variant="outline">{selectedMaterial.room_stage}</Badge>
                  <Badge variant="outline">影响项 {selectedMaterial.impact_count ?? 0}</Badge>
                </div>
                <div className="mt-4 flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    aria-label={`open-source-post-${selectedMaterial.material_id}`}
                    onClick={() => onOpenPost(selectedMaterial.room_stage, selectedMaterial.source_post_id)}
                  >
                    <ArrowUpRight className="mr-1.5 size-3.5" />
                    打开来源帖子
                  </Button>
                </div>
              </div>

              <div className="rounded-[24px] border border-border bg-background p-5">
                <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                  <BookOpenText className="size-4 text-primary" />
                  当前有效内容
                </div>
                <div className="mt-4 whitespace-pre-wrap break-words rounded-[20px] bg-accent/35 p-4 text-sm leading-7 text-foreground">
                  {selectedMaterial.active_revision?.content || "当前还没有可展示的有效内容。"}
                </div>
              </div>

              <div className="rounded-[24px] border border-border bg-background p-5">
                <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                  <Link2 className="size-4 text-primary" />
                  版本历史
                </div>
                <div className="mt-4 space-y-3">
                  {(selectedMaterial.revisions ?? []).map((revision) => (
                    <div key={revision.revision_id} className="rounded-[20px] border border-border px-4 py-3">
                      <div className="flex items-center justify-between gap-3">
                        <div className="font-medium text-foreground">
                          v{revision.version} · {revision.title}
                        </div>
                        <Badge variant="outline">{revision.status}</Badge>
                      </div>
                      <div className="mt-2 text-xs text-muted-foreground">{formatDate(revision.updated_at)}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-[24px] border border-border bg-background p-5">
                <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                  <Wrench className="size-4 text-primary" />
                  影响链
                </div>
                <Textarea
                  className="mt-4"
                  rows={3}
                  value={resolutionNote}
                  onChange={(event) => setResolutionNote(event.target.value)}
                  placeholder="给本次影响项处理留一条备注，可选。"
                />
                <div className="mt-4 space-y-3">
                  {(selectedMaterial.impacts ?? []).length ? (
                    selectedMaterial.impacts?.map((impact) => (
                      <div key={impact.impact_id} className="rounded-[20px] border border-border px-4 py-4">
                        <div className="flex items-start justify-between gap-3">
                          <div>
                            <div className="font-medium text-foreground">
                              {impact.impact_action} · {resolveImpactTargetLabel(impact)}
                            </div>
                            <div className="mt-1 text-xs text-muted-foreground">{impact.target_type}</div>
                          </div>
                          <Badge variant="outline">{impact.status}</Badge>
                        </div>
                        <div className="mt-3 text-sm leading-6 text-muted-foreground">{impact.note || "暂无备注。"}</div>
                        <div className="mt-3 flex flex-wrap gap-2">
                          {impact.target_type === "channel_post" ? (
                            <Button
                              size="sm"
                              variant="outline"
                              aria-label={`open-impact-post-${impact.impact_id}`}
                              onClick={() => onOpenPost(selectedMaterial.room_stage, impact.target_id)}
                            >
                              打开关联帖子
                            </Button>
                          ) : null}
                          {impact.status === "open" ? (
                            <Button
                              size="sm"
                              variant="outline"
                              aria-label={`resolve-impact-${impact.impact_id}`}
                              onClick={() => void handleResolveImpact(selectedMaterial, impact)}
                              disabled={busyImpactId === impact.impact_id}
                            >
                              标记已处理
                            </Button>
                          ) : null}
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className="rounded-[20px] border border-dashed border-border px-4 py-6 text-sm text-muted-foreground">
                      当前资料还没有记录结构化影响链。
                    </div>
                  )}
                </div>
              </div>
            </div>
          ) : (
            <div className="rounded-[24px] border border-dashed border-border px-5 py-10 text-center text-sm text-muted-foreground">
              先从左侧选择一条公共资料。
            </div>
          )}
        </ScrollArea>
      </section>
    </div>
  );
};

export default PublicMaterialsView;
