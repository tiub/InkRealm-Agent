import { BookOpenText, Compass, FileText, GitBranch, ScanSearch, Users } from "lucide-react";
import { useDeferredValue, useEffect, useMemo, useState } from "react";

import { formatDate } from "@/lib/story";
import type { ContentBlock, ContentDocument, ContentRelation, ContentScope, ProjectSnapshot } from "@/lib/types";
import { Badge } from "./ui/badge";
import { Input } from "./ui/input";
import { ScrollArea } from "./ui/scroll-area";
import { Tabs, TabsList, TabsTrigger } from "./ui/tabs";

type ContentFamily = "entity_doc" | "state_doc" | "production_doc" | "consensus_doc";
type StateMode = "slice" | "entity";

const FAMILY_ORDER: ContentFamily[] = ["entity_doc", "state_doc", "production_doc", "consensus_doc"];
const FAMILY_LABELS: Record<ContentFamily, string> = {
  entity_doc: "实体资料",
  state_doc: "状态台",
  production_doc: "创作产物",
  consensus_doc: "共识资料",
};
const DOC_TYPE_LABELS: Record<string, string> = {
  character_profile: "角色档案",
  faction_profile: "势力档案",
  culture_profile: "文化档案",
  history_profile: "历史档案",
  geography_profile: "地理档案",
  location_profile: "地点档案",
  rule_profile: "规则档案",
  organization_profile: "组织档案",
  item_profile: "物件档案",
  state_sheet: "状态集合",
  outline: "大纲",
  chapter_plan: "细纲",
  director_notes: "导演笔记",
  chapter_brief: "章节筹备",
  chapter_script: "剧本稿",
  chapter_draft: "小说正文",
  shared_decision: "共享决策",
  shared_constraint: "共享约束",
  shared_reference: "共享参考",
};
const SCOPE_LABELS: Record<string, string> = {
  hierarchy_scope: "层级",
  workflow_scope: "工作流",
  chapter_scope: "章节",
  story_time_scope: "故事时间",
  geo_scope: "地理",
  entity_scope: "实体",
};
const CHECKPOINT_LABELS: Record<string, string> = {
  chapter_open: "开章切片",
  chapter_close: "收章切片",
  time_slice: "时间切片",
  geo_slice: "地点切片",
};
const BLOCK_LABELS: Record<string, string> = {
  fact: "事实块",
  state: "状态块",
  relation: "关系块",
  event: "事件块",
  constraint: "约束块",
  summary: "摘要块",
  expectation: "预期块",
  character_state_block: "角色状态",
  relationship_state_block: "关系状态",
  location_state_block: "地点状态",
  faction_state_block: "势力状态",
  plot_thread_state_block: "剧情线状态",
  event_block: "事件",
  constraint_block: "约束",
  expectation_block: "预期",
};
const RELATION_LABELS: Record<string, string> = {
  references: "引用",
  derives_from: "派生自",
  implements: "实现",
  updates: "更新",
  constrains: "约束",
  supersedes: "替代",
  affects: "影响",
};

function labelOf(map: Record<string, string>, value: string | null | undefined) {
  return !value ? "未标注" : map[value] ?? value;
}

function sortScopes(scopes: ContentScope[] = []) {
  return [...scopes].sort((left, right) => left.sort_order - right.sort_order || left.scope_value.localeCompare(right.scope_value, "zh-CN"));
}

function sortBlocks(blocks: ContentBlock[] = []) {
  return [...blocks].sort((left, right) => left.order_index - right.order_index || left.title.localeCompare(right.title, "zh-CN"));
}

function unique(values: string[]) {
  const items = Array.from(new Set(values.filter(Boolean)));
  const numeric = items.every((value) => /^\d+$/.test(value));
  return items.sort((left, right) => (numeric ? Number(left) - Number(right) : left.localeCompare(right, "zh-CN")));
}

function summaryOf(document: ContentDocument) {
  return (
    document.current_revision?.summary?.trim() ||
    document.current_revision?.raw_content?.trim() ||
    sortBlocks(document.blocks).find((block) => block.raw_content.trim())?.raw_content.trim() ||
    ""
  );
}

function stateMetaOf(document: ContentDocument) {
  const header = sortBlocks(document.blocks).find((block) => {
    const payload = block.structured_payload as Record<string, unknown> | undefined;
    return typeof payload?.checkpoint === "string" || typeof payload?.sheet_kind === "string";
  });
  const payload = header?.structured_payload as Record<string, unknown> | undefined;
  return {
    headerId: header?.block_id ?? null,
    checkpoint: typeof payload?.checkpoint === "string" ? payload.checkpoint : null,
    sheetKind: typeof payload?.sheet_kind === "string" ? payload.sheet_kind : null,
  };
}

function defaultFamily(documents: ContentDocument[]): ContentFamily {
  return FAMILY_ORDER.find((family) => documents.some((document) => document.family === family)) ?? "entity_doc";
}

function familyIcon(family: ContentFamily) {
  if (family === "entity_doc") return Users;
  if (family === "state_doc") return GitBranch;
  if (family === "production_doc") return FileText;
  return BookOpenText;
}

interface ContentNetworkViewProps {
  snapshot: ProjectSnapshot;
}

const ContentNetworkView = ({ snapshot }: ContentNetworkViewProps) => {
  const documents = useMemo(
    () =>
      [...(snapshot.content_documents ?? [])].sort(
        (left, right) =>
          new Date(right.updated_at).getTime() - new Date(left.updated_at).getTime() ||
          left.title.localeCompare(right.title, "zh-CN")
      ),
    [snapshot.content_documents]
  );
  const [family, setFamily] = useState<ContentFamily>(() => defaultFamily(documents));
  const [search, setSearch] = useState("");
  const [docType, setDocType] = useState("all");
  const [scopeDimension, setScopeDimension] = useState("all");
  const [scopeValue, setScopeValue] = useState("all");
  const [stateMode, setStateMode] = useState<StateMode>("slice");
  const [stateChapter, setStateChapter] = useState("all");
  const [stateCheckpoint, setStateCheckpoint] = useState("all");
  const [stateEntity, setStateEntity] = useState("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const deferredSearch = useDeferredValue(search.trim().toLowerCase());

  const familyCounts = useMemo(
    () => FAMILY_ORDER.map((item) => ({ family: item, count: documents.filter((document) => document.family === item).length })),
    [documents]
  );
  const familyDocuments = useMemo(() => documents.filter((document) => document.family === family), [documents, family]);
  const docTypes = useMemo(() => unique(familyDocuments.map((document) => document.doc_type)), [familyDocuments]);
  const scopeDimensions = useMemo(
    () => unique(familyDocuments.flatMap((document) => sortScopes(document.scopes).map((scope) => scope.dimension))),
    [familyDocuments]
  );
  const scopeValues = useMemo(
    () =>
      scopeDimension === "all"
        ? []
        : unique(
            familyDocuments.flatMap((document) =>
              sortScopes(document.scopes)
                .filter((scope) => scope.dimension === scopeDimension)
                .map((scope) => scope.scope_value)
            )
          ),
    [familyDocuments, scopeDimension]
  );
  const stateChapters = useMemo(
    () =>
      unique(
        familyDocuments.flatMap((document) =>
          sortScopes(document.scopes)
            .filter((scope) => scope.dimension === "chapter_scope")
            .map((scope) => scope.scope_value)
        )
      ),
    [familyDocuments]
  );
  const stateEntities = useMemo(
    () =>
      unique(
        familyDocuments.flatMap((document) =>
          sortScopes(document.scopes)
            .filter((scope) => scope.dimension === "entity_scope")
            .map((scope) => scope.scope_value)
        )
      ),
    [familyDocuments]
  );
  const stateCheckpoints = useMemo(
    () => unique(familyDocuments.map((document) => stateMetaOf(document).checkpoint ?? "").filter(Boolean)),
    [familyDocuments]
  );

  const filteredDocuments = useMemo(
    () =>
      familyDocuments.filter((document) => {
        if (docType !== "all" && document.doc_type !== docType) return false;
        if (deferredSearch) {
          const haystack = [
            document.title,
            document.doc_type,
            document.source_mode,
            summaryOf(document),
            ...sortBlocks(document.blocks).map((block) => `${block.title} ${block.raw_content}`),
            ...sortScopes(document.scopes).map((scope) => `${scope.dimension} ${scope.scope_key} ${scope.scope_value}`),
          ]
            .join("\n")
            .toLowerCase();
          if (!haystack.includes(deferredSearch)) return false;
        }
        if (family !== "state_doc") {
          return scopeDimension === "all" || scopeValue === "all" || sortScopes(document.scopes).some((scope) => scope.dimension === scopeDimension && scope.scope_value === scopeValue);
        }
        if (stateChapter !== "all" && !sortScopes(document.scopes).some((scope) => scope.dimension === "chapter_scope" && scope.scope_value === stateChapter)) return false;
        if (stateMode === "slice") return stateCheckpoint === "all" || stateMetaOf(document).checkpoint === stateCheckpoint;
        return stateEntity === "all" || sortScopes(document.scopes).some((scope) => scope.dimension === "entity_scope" && scope.scope_value === stateEntity);
      }),
    [deferredSearch, docType, family, familyDocuments, scopeDimension, scopeValue, stateChapter, stateCheckpoint, stateEntity, stateMode]
  );

  const selected = filteredDocuments.find((document) => document.document_id === selectedId) ?? filteredDocuments[0] ?? null;
  const selectedBlocks = useMemo(() => {
    if (!selected) return [] as ContentBlock[];
    const headerId = stateMetaOf(selected).headerId;
    return sortBlocks(selected.blocks).filter((block) => block.block_id !== headerId);
  }, [selected]);
  const selectedRelations = useMemo(() => {
    if (!selected) return [] as ContentRelation[];
    return selected.relations?.length
      ? selected.relations
      : (snapshot.content_relations ?? []).filter(
          (relation) => relation.source_id === selected.document_id || relation.target_id === selected.document_id
        );
  }, [selected, snapshot.content_relations]);

  useEffect(() => {
    const next = defaultFamily(documents);
    if (!familyCounts.some((item) => item.family === family && item.count > 0) && next !== family) setFamily(next);
  }, [documents, family, familyCounts]);

  useEffect(() => {
    if (!filteredDocuments.length) {
      setSelectedId(null);
      return;
    }
    if (!selectedId || !filteredDocuments.some((document) => document.document_id === selectedId)) setSelectedId(filteredDocuments[0].document_id);
  }, [filteredDocuments, selectedId]);

  useEffect(() => {
    setDocType("all");
    setScopeDimension("all");
    setScopeValue("all");
    setStateChapter("all");
    setStateCheckpoint("all");
    setStateEntity("all");
  }, [family]);

  return (
    <div className="grid h-full min-h-0 gap-3 xl:grid-cols-[300px_360px_minmax(0,1fr)]" data-testid="content-network-view">
      <aside className="panel-border flex min-h-0 flex-col rounded-[24px] bg-white">
        <div className="border-b border-border px-5 py-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">内容网络</div>
              <div className="mt-1 text-base font-semibold text-foreground">统一创作内容浏览器</div>
            </div>
            <Badge variant="outline">{documents.length} 份</Badge>
          </div>
        </div>
        <ScrollArea className="min-h-0 flex-1 px-4 py-4">
          <div className="space-y-4">
            <div className="space-y-2">
              {familyCounts.map((item) => {
                const Icon = familyIcon(item.family);
                return (
                  <button
                    key={item.family}
                    type="button"
                    aria-label={`content-family-${item.family}`}
                    onClick={() => setFamily(item.family)}
                    className={`w-full rounded-[18px] border px-3 py-3 text-left transition ${item.family === family ? "border-primary bg-primary/8 shadow-sm" : "border-border bg-background hover:border-primary/35"}`}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="flex items-center gap-2 text-sm font-semibold text-foreground"><Icon className="size-4 text-primary" />{FAMILY_LABELS[item.family]}</div>
                      <Badge variant="outline">{item.count}</Badge>
                    </div>
                  </button>
                );
              })}
            </div>
            <div className="rounded-[20px] border border-border bg-accent/20 p-4">
              <div className="flex items-center gap-2 text-sm font-medium text-foreground"><ScanSearch className="size-4 text-primary" />当前筛选</div>
              <Input aria-label="content-filter-search" className="mt-3" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="搜索标题、摘要、作用域或内容块" />
              <div className="mt-3">
                <div className="mb-1.5 text-xs text-muted-foreground">文档类型</div>
                <select aria-label="content-filter-doc-type" className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={docType} onChange={(event) => setDocType(event.target.value)}>
                  <option value="all">全部类型</option>
                  {docTypes.map((value) => <option key={value} value={value}>{labelOf(DOC_TYPE_LABELS, value)}</option>)}
                </select>
              </div>
              {family !== "state_doc" ? (
                <>
                  <div className="mt-3">
                    <div className="mb-1.5 text-xs text-muted-foreground">作用域维度</div>
                    <select aria-label="content-filter-scope-dimension" className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={scopeDimension} onChange={(event) => { setScopeDimension(event.target.value); setScopeValue("all"); }}>
                      <option value="all">全部维度</option>
                      {scopeDimensions.map((value) => <option key={value} value={value}>{labelOf(SCOPE_LABELS, value)}</option>)}
                    </select>
                  </div>
                  {scopeDimension !== "all" ? (
                    <div className="mt-3">
                      <div className="mb-1.5 text-xs text-muted-foreground">作用域值</div>
                      <select aria-label="content-filter-scope-value" className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={scopeValue} onChange={(event) => setScopeValue(event.target.value)}>
                        <option value="all">全部值</option>
                        {scopeValues.map((value) => <option key={value} value={value}>{value}</option>)}
                      </select>
                    </div>
                  ) : null}
                </>
              ) : (
                <>
                  <div className="mt-3">
                    <div className="mb-2 text-xs text-muted-foreground">状态浏览模式</div>
                    <Tabs value={stateMode} onValueChange={(value) => setStateMode(value as StateMode)}>
                      <TabsList className="grid w-full grid-cols-2 bg-background">
                        <TabsTrigger value="slice" aria-label="state-view-mode-slice">切片视图</TabsTrigger>
                        <TabsTrigger value="entity" aria-label="state-view-mode-entity">实体轨迹</TabsTrigger>
                      </TabsList>
                    </Tabs>
                  </div>
                  <div className="mt-3">
                    <div className="mb-1.5 text-xs text-muted-foreground">章节</div>
                    <select aria-label="state-filter-chapter" className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={stateChapter} onChange={(event) => setStateChapter(event.target.value)}>
                      <option value="all">全部章节</option>
                      {stateChapters.map((value) => <option key={value} value={value}>第 {value} 章</option>)}
                    </select>
                  </div>
                  {stateMode === "slice" ? (
                    <div className="mt-3">
                      <div className="mb-1.5 text-xs text-muted-foreground">切片检查点</div>
                      <select aria-label="state-filter-checkpoint" className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={stateCheckpoint} onChange={(event) => setStateCheckpoint(event.target.value)}>
                        <option value="all">全部检查点</option>
                        {stateCheckpoints.map((value) => <option key={value} value={value}>{labelOf(CHECKPOINT_LABELS, value)}</option>)}
                      </select>
                    </div>
                  ) : (
                    <div className="mt-3">
                      <div className="mb-1.5 text-xs text-muted-foreground">实体</div>
                      <select aria-label="state-filter-entity" className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={stateEntity} onChange={(event) => setStateEntity(event.target.value)}>
                        <option value="all">全部实体</option>
                        {stateEntities.map((value) => <option key={value} value={value}>{value}</option>)}
                      </select>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </ScrollArea>
      </aside>
      <section className="panel-border flex min-h-0 flex-col rounded-[24px] bg-white">
        <div className="border-b border-border px-5 py-4"><div className="flex items-center justify-between gap-3"><div className="text-base font-semibold text-foreground">文档列表</div><Badge variant="outline">{filteredDocuments.length} 份</Badge></div></div>
        <ScrollArea className="min-h-0 flex-1 px-3 py-3">
          <div className="space-y-2">
            {filteredDocuments.length ? filteredDocuments.map((document) => {
              const chapter = sortScopes(document.scopes).find((scope) => scope.dimension === "chapter_scope");
              const checkpoint = document.family === "state_doc" ? stateMetaOf(document).checkpoint : null;
              const preview = summaryOf(document).replace(/\s+/g, " ").trim();
              return (
                <button key={document.document_id} type="button" aria-label={`content-document-${document.document_id}`} onClick={() => setSelectedId(document.document_id)} className={`w-full rounded-[18px] border px-3 py-3 text-left transition ${document.document_id === selected?.document_id ? "border-primary bg-primary/8 shadow-sm" : "border-border bg-background hover:border-primary/35"}`}>
                  <div className="flex items-start justify-between gap-3"><div className="min-w-0"><div className="truncate text-sm font-semibold text-foreground">{document.title}</div><div className="mt-1 text-[11px] text-muted-foreground">{labelOf(DOC_TYPE_LABELS, document.doc_type)} · {formatDate(document.updated_at)}</div></div><Badge variant="outline">{document.status}</Badge></div>
                  <div className="mt-2 flex flex-wrap gap-1.5">{chapter ? <Badge variant="outline">第 {chapter.scope_value} 章</Badge> : null}{checkpoint ? <Badge variant="outline">{labelOf(CHECKPOINT_LABELS, checkpoint)}</Badge> : null}</div>
                  <div className="mt-2 text-xs leading-6 text-muted-foreground">{preview ? `${preview.slice(0, 120)}${preview.length > 120 ? "..." : ""}` : "当前文档还没有摘要。"}</div>
                </button>
              );
            }) : <div className="rounded-[18px] border border-dashed border-border px-4 py-6 text-sm text-muted-foreground">当前筛选下还没有匹配的内容文档。</div>}
          </div>
        </ScrollArea>
      </section>
      <section className="panel-border min-h-0 rounded-[24px] bg-white">
        <ScrollArea className="h-full px-5 py-5">
          {selected ? (
            <div className="space-y-5">
              <div className="rounded-[24px] border border-border bg-accent/25 p-5">
                <div className="flex items-start justify-between gap-3"><div><div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">{FAMILY_LABELS[selected.family as ContentFamily]}</div><div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">{selected.title}</div></div><div className="flex flex-wrap gap-2"><Badge variant="outline">{labelOf(DOC_TYPE_LABELS, selected.doc_type)}</Badge>{selected.current_revision ? <Badge variant="outline">v{selected.current_revision.version}</Badge> : null}</div></div>
                <div className="mt-4 flex flex-wrap gap-2"><Badge variant="outline">来源 {selected.source_mode}</Badge><Badge variant="outline">更新于 {formatDate(selected.updated_at)}</Badge>{stateMetaOf(selected).checkpoint ? <Badge variant="outline">{labelOf(CHECKPOINT_LABELS, stateMetaOf(selected).checkpoint)}</Badge> : null}{stateMetaOf(selected).sheetKind ? <Badge variant="outline">{stateMetaOf(selected).sheetKind}</Badge> : null}</div>
                <div className="mt-4 whitespace-pre-wrap break-words text-sm leading-7 text-foreground">{summaryOf(selected) || "当前文档还没有摘要内容。"}</div>
              </div>
              <div className="rounded-[24px] border border-border bg-background p-5">
                <div className="flex items-center gap-2 text-sm font-medium text-foreground"><Compass className="size-4 text-primary" />作用域属性</div>
                <div className="mt-4 flex flex-wrap gap-2">{sortScopes(selected.scopes).length ? sortScopes(selected.scopes).map((scope) => <Badge key={scope.scope_id} variant="outline">{labelOf(SCOPE_LABELS, scope.dimension)} · {scope.scope_key}:{scope.scope_value}</Badge>) : <span className="text-sm text-muted-foreground">当前文档还没有显式作用域属性。</span>}</div>
              </div>
              <div className="rounded-[24px] border border-border bg-background p-5">
                <div className="flex items-center gap-2 text-sm font-medium text-foreground"><FileText className="size-4 text-primary" />内容块</div>
                <div className="mt-4 space-y-3">{selectedBlocks.length ? selectedBlocks.map((block) => <div key={block.block_id} className="rounded-[18px] border border-border bg-white p-4"><div className="flex items-start justify-between gap-3"><div><div className="font-medium text-foreground">{block.title || "未命名内容块"}</div><div className="mt-1 text-xs text-muted-foreground">{labelOf(BLOCK_LABELS, block.block_subtype || block.block_type)} · {labelOf(BLOCK_LABELS, block.block_type)}</div></div><Badge variant="outline">#{block.order_index}</Badge></div>{block.raw_content.trim() ? <div className="mt-3 whitespace-pre-wrap break-words text-sm leading-7 text-foreground">{block.raw_content}</div> : null}</div>) : <div className="text-sm text-muted-foreground">当前文档还没有独立内容块。</div>}</div>
              </div>
              <div className="rounded-[24px] border border-border bg-background p-5">
                <div className="flex items-center gap-2 text-sm font-medium text-foreground"><GitBranch className="size-4 text-primary" />关系边</div>
                <div className="mt-4 space-y-3">{selectedRelations.length ? selectedRelations.map((relation) => <div key={relation.relation_id} className="rounded-[18px] border border-border bg-white px-4 py-3"><div className="font-medium text-foreground">{labelOf(RELATION_LABELS, relation.relation_type)}</div><div className="mt-1 text-xs text-muted-foreground">{relation.source_target_type} {relation.source_id} {"->"} {relation.target_target_type} {relation.target_id}</div></div>) : <div className="text-sm text-muted-foreground">当前文档还没有关系边。</div>}</div>
              </div>
            </div>
          ) : <div className="rounded-[24px] border border-dashed border-border px-5 py-10 text-center text-sm text-muted-foreground">先从左侧选择一个文档家族，再在中间选中具体内容。</div>}
        </ScrollArea>
      </section>
    </div>
  );
};

export default ContentNetworkView;
