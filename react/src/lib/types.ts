export interface WorkflowGateCheck {
  key: string;
  label: string;
  passed: boolean;
  category: "presence" | "length" | "keyword" | "content_block" | "quality" | "target";
  reason: string;
  expected: unknown;
  actual: unknown;
  action: string;
}

export interface RoomGateSummary {
  total: number;
  completed: number;
  all_passed: boolean;
  passed_stages: string[];
  pending_stages: string[];
}

export interface ReviewPolicy {
  granularity: "per_item" | "per_room";
  trigger: "manual" | "auto";
}

export interface RoomStageReviewRecord {
  quality_score?: number | null;
  quality_reason?: string | null;
  allowed?: boolean;
  missing_items?: string[];
  checked_at?: string;
  review_score?: number | null;
  review_passed?: boolean | null;
  review_reason?: string | null;
  review_gaps?: string[];
  review_source?: string | null;
  review_granularity?: string | null;
  basis_signature?: string | null;
  basis_signature_current?: string | null;
  is_current?: boolean;
  status?: string;
  basis?: {
    room_stage?: string;
    total_items?: number;
    open_items?: number;
    completed_items?: number;
    reviewable?: boolean;
    signature?: string;
  };
}

export interface StageGate {
  allowed: boolean;
  rules_passed: boolean;
  quality_passed: boolean;
  threshold: number;
  checks: WorkflowGateCheck[];
  missing_items: string[];
  quality_score?: number;
  quality_reason?: string;
  blocking_reason?: string | null;
  blocking_message?: string | null;
}

export interface ChapterGate {
  allowed: boolean;
  required: string[];
  missing: string[];
  target_chapter_number: number;
  fallback_used: boolean;
  blocking_reason?: string | null;
  blocking_message?: string | null;
}

export interface NovelProject {
  project_id: string;
  title: string;
  genre: string;
  premise: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface WorkflowState {
  stage: string;
  approved_canon: number;
  proposed_canon: number;
  artifacts: string[];
  recommended_action: string;
  next_chapter_number: number;
  stage_gate: StageGate;
  chapter_gate: ChapterGate;
  room_gate_summary?: RoomGateSummary;
  blocking_room_stages?: string[];
  blocking_room_stage?: string | null;
  blocking_item_id?: string | null;
  current_lead_stage?: string | null;
  current_lead_agent?: string | null;
  rollback_summary?: RollbackSummary;
  rollback_blocking_room_stages?: string[];
  acceptance_summary?: ProjectAcceptanceSummary;
  review_policy?: ReviewPolicy;
  room_stage_reviews?: Record<string, RoomStageReviewRecord>;
  chapter_execution_allowed?: boolean;
  can_confirm: boolean;
  can_generate_outline: boolean;
  can_generate_chapter: boolean;
}

export interface ConversationItem {
  role: "user" | "assistant";
  content: string;
  label: string;
  sender?: string;
  packet_id?: string;
  chain_id?: string;
  acceptance_item_id?: string | null;
  timestamp: string;
}

export interface ActivityItem {
  id: string;
  packet_id?: string;
  chain_id?: string;
  acceptance_item_id?: string | null;
  kind: string;
  label: string;
  content: string;
  tool_name?: string | null;
  signal?: string | null;
  structured_content?: unknown;
  timestamp: string;
}

export interface StreamPreviewItem {
  sender: string;
  label: string;
  content: string;
  updated_at?: string;
  acceptance_item_id?: string | null;
}

export interface CanonEntry {
  canon_id: string;
  project_id: string;
  category: string;
  title: string;
  content: string;
  status: string;
  source_chain_id: string | null;
  source_packet_id: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface ArtifactRecord {
  artifact_id: string;
  project_id: string;
  kind: string;
  title: string;
  content: string;
  version: number;
  source_chain_id: string | null;
  source_packet_id?: string | null;
  created_by: string;
  chapter_number?: number | null;
  volume_number?: number | null;
  room_stage?: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface ChapterRecord {
  chapter_id: string;
  project_id: string;
  volume_number: number;
  chapter_number: number;
  title: string;
  status: string;
  brief_artifact_id: string | null;
  draft_artifact_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CharacterProfile {
  character_id: string;
  project_id: string;
  name: string;
  role: string;
  summary: string;
  status: string;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface ForeshadowEntry {
  foreshadow_id: string;
  project_id: string;
  title: string;
  setup: string;
  payoff_target: string;
  status: string;
  source_chapter_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AgentProfile {
  agent_id: string;
  project_id: string;
  name: string;
  label: string;
  description: string;
  kind: string;
  source: string;
  status: string;
  system_prompt: string | null;
  effective_system_prompt?: string | null;
  base_prompt_supplement?: string | null;
  base_prompt_supplement_source?: string | null;
  base_prompt_supplement_updated_at?: string | null;
  base_prompt_reviews?: AgentBasePromptReview[] | null;
  prompt_patch?: string | null;
  prompt_patch_source?: string | null;
  prompt_patch_updated_at?: string | null;
  experience_packs?: AgentExperiencePack[] | null;
  experience_pack_reviews?: AgentExperiencePackReview[] | null;
  experience_pack_source?: string | null;
  experience_pack_updated_at?: string | null;
  optimizer_report?: AgentOptimizerReport | null;
  optimizer_report_source?: string | null;
  optimizer_report_updated_at?: string | null;
  governance_signals?: AgentGovernanceSignals | null;
  governance_signals_updated_at?: string | null;
  permissions?: AgentPermissionProfile | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AgentGovernanceSignals {
  source?: string;
  target_agent_name?: string;
  target_room_stages?: string[];
  packet_scan_count?: number;
  relevant_packet_count?: number;
  tool_calls?: Record<string, number>;
  negative_outcomes?: Record<string, number>;
}

export interface AgentExperiencePack {
  name: string;
  title: string;
  description?: string;
  content?: string;
  source?: string;
}

export interface AgentExperiencePackReview {
  proposal_id: string;
  layer?: string;
  status: "pending_review" | "applied" | "rejected";
  summary: string;
  reason?: string | null;
  source_families?: string[];
  source_family_labels?: string[];
  recommendation_summaries?: string[];
  suggested_pack_names?: string[];
  selected_pack_names?: string[];
  applied_pack_names?: string[];
  created_at?: string | null;
  updated_at?: string | null;
  optimized_at?: string | null;
  reviewed_at?: string | null;
  optimizer_source?: string | null;
  review_source?: string | null;
  review_note?: string | null;
}

export interface AgentBasePromptReview {
  proposal_id: string;
  layer?: string;
  status: "pending_review" | "applied" | "rejected";
  summary: string;
  reason?: string | null;
  source_families?: string[];
  source_family_labels?: string[];
  recommendation_summaries?: string[];
  suggested_prompt_lines?: string[];
  selected_prompt_lines?: string[];
  applied_prompt_lines?: string[];
  applied_patch_text?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  optimized_at?: string | null;
  reviewed_at?: string | null;
  optimizer_source?: string | null;
  review_source?: string | null;
  review_note?: string | null;
}

export interface AgentOptimizerRecommendation {
  target: "agent" | "code" | "human";
  priority: "high" | "medium" | "low";
  family?: string;
  family_label?: string;
  summary: string;
  rationale?: string;
  repeat_count?: number;
  average_score?: number;
  candidate_prompt_line?: string | null;
}

export interface AgentOptimizerEvidence {
  evaluation_id: string;
  score: number;
  created_at: string;
  weaknesses_excerpt?: string;
  recommendations_excerpt?: string;
}

export interface AgentOptimizerIssueFamily {
  family: string;
  label: string;
  repeat_count: number;
  average_score?: number;
  severity?: string;
  evidence?: AgentOptimizerEvidence[];
  recommendations?: AgentOptimizerRecommendation[];
}

export interface AgentOptimizerLayerProposal {
  layer: string;
  mode?: string;
  status?: string;
  summary: string;
  reason?: string;
  source_families?: string[];
  source_family_labels?: string[];
  recommendation_summaries?: string[];
  candidate_prompt_lines?: string[];
  extra_guidance?: string | null;
  hold_reason?: string;
  applied_at?: string;
  applied_artifact?: string;
  review_proposal_id?: string;
  review_status?: string;
  suggested_pack_names?: string[];
  selected_pack_names?: string[];
  selected_prompt_lines?: string[];
  applied_prompt_lines?: string[];
  applied_patch_text?: string | null;
}

export interface AgentOptimizerExecutionSummary {
  executor_type?: string;
  auto_apply_layers_supported?: string[];
  applied_layers?: string[];
  held_layers?: string[];
  review_required_layers?: string[];
}

export interface AgentOptimizerReport {
  optimizer_type?: string;
  optimized_at?: string;
  agent_id?: string;
  agent_name?: string;
  prompt_patch_status?: string;
  hold_reason?: string | null;
  input_summary?: {
    current_prompt_chars?: number;
    current_prompt_hash?: string | null;
    current_prompt_preview?: string | null;
    evaluation_window_size?: number;
    governance_signal_present?: boolean;
  };
  low_score_summary?: {
    window_evaluation_count?: number;
    low_score_count?: number;
    repeated_family_count?: number;
    average_low_score?: number | null;
    latest_low_score?: number | null;
    low_score_threshold?: number;
    repeat_threshold?: number;
  };
  latest_evaluation?: {
    evaluation_id?: string;
    score?: number;
    strengths_excerpt?: string;
    weaknesses_excerpt?: string;
    recommendations_excerpt?: string;
  } | null;
  issue_families?: AgentOptimizerIssueFamily[];
  recommendations_by_target?: {
    agent?: AgentOptimizerRecommendation[];
    code?: AgentOptimizerRecommendation[];
    human?: AgentOptimizerRecommendation[];
  };
  layer_proposals?: AgentOptimizerLayerProposal[];
  execution_summary?: AgentOptimizerExecutionSummary;
  selected_prompt_lines?: string[];
  extra_guidance?: string | null;
}

export interface AgentPermissionResource {
  key: string;
  label: string;
  description: string;
  scope: string;
  resource_kind: string;
  supports_detail: boolean;
  detail_key?: string | null;
}

export interface AgentToolSchemaNode {
  type?: string;
  description?: string;
  enum?: unknown[];
  default?: unknown;
  properties?: Record<string, AgentToolSchemaNode>;
  items?: AgentToolSchemaNode | AgentToolSchemaNode[];
  required?: string[];
  additionalProperties?: boolean | AgentToolSchemaNode;
}

export interface AgentToolDetail {
  name: string;
  description: string;
  parameters: AgentToolSchemaNode;
}

export interface AgentPermissionProfile {
  tool_permissions: string[];
  tool_details?: AgentToolDetail[];
  delegation_permissions: string[];
  readable_resources: AgentPermissionResource[];
  writable_resources: AgentPermissionResource[];
  file_access_scope: string[];
  permission_note?: string;
}

export interface Room {
  room_id: string;
  project_id: string;
  stage: string;
  title: string;
  description: string;
  owner_agent_id: string;
  owner_agent_name: string;
  owner_agent_label: string;
  chain_id: string;
  chain_aliases: string[];
  latest_activity_at?: string | null;
  latest_activity_preview?: string | null;
  status: string;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface AcceptanceResult {
  result_id: string;
  item_id: string;
  result_type: string;
  title: string;
  summary: string;
  content: string;
  linked_canon_id?: string | null;
  linked_artifact_id?: string | null;
  linked_chapter_id?: string | null;
  source_chain_id?: string | null;
  source_packet_id?: string | null;
  review_score?: number | null;
  review_passed?: boolean | null;
  review_reason?: string | null;
  review_gaps: unknown[];
  created_at: string;
}

export interface AcceptanceSystemCheck {
  key: string;
  label: string;
  passed: boolean;
  category: string;
  reason: string;
  expected: unknown;
  actual: unknown;
  action: string;
}

export interface AcceptanceItem {
  item_id: string;
  project_id: string;
  room_stage: string;
  source_type: "system" | "custom" | "rollback";
  source_key: string;
  title: string;
  supplemental_content: string;
  expected_result: string;
  discussion_direction: string;
  acceptance_criteria: unknown[];
  status: "pending" | "discussing" | "review_pending" | "completed" | "archived";
  sort_order: number;
  has_history: boolean;
  latest_result_id?: string | null;
  latest_result?: AcceptanceResult | null;
  results: AcceptanceResult[];
  system_check?: AcceptanceSystemCheck | null;
  can_edit?: boolean;
  can_archive?: boolean;
  can_delete?: boolean;
  is_current?: boolean;
  review_passed?: boolean | null;
  created_at: string;
  updated_at: string;
}

export interface AcceptanceRoomSummary {
  room_stage: string;
  room_title: string;
  total: number;
  pending: number;
  discussing: number;
  review_pending: number;
  completed: number;
  archived: number;
  open_items: number;
  stage_gate_allowed: boolean;
  is_completed: boolean;
  current_item_id?: string | null;
}

export interface ProjectAcceptanceSummary {
  total_rooms: number;
  completed_rooms: number;
  all_rooms_completed: boolean;
  all_rooms_lifecycle_completed?: boolean;
  all_rooms_ready_for_target_chapter?: boolean;
  pending_room_stages: string[];
  pending_room_stages_for_target_chapter?: string[];
  ready_room_stages_for_target_chapter?: string[];
  current_room_stage?: string | null;
  current_item_id?: string | null;
  room_order: string[];
  target_chapter_number?: number;
}

export interface RollbackRequest {
  rollback_id: string;
  project_id: string;
  source_room_stage: string;
  target_room_stage: string;
  severity: "hard" | "soft";
  reason: string;
  expected_fix: string;
  status: "open" | "resolved" | "archived";
  source_acceptance_item_id?: string | null;
  target_acceptance_item_id?: string | null;
  source_chain_id?: string | null;
  source_packet_id?: string | null;
  resolution_note?: string | null;
  created_at: string;
  updated_at: string;
  resolved_at?: string | null;
}

export interface RollbackSummary {
  total: number;
  open_total: number;
  open_hard: number;
  open_soft: number;
  blocking_room_stages: string[];
  blocking_target_room_stage?: string | null;
}

export interface ChannelPost {
  post_id: string;
  project_id: string;
  room_id: string;
  room_stage: string;
  domain: "world_rule" | "character" | "main_plot" | "chapter" | "foreshadow" | "constraint_message";
  title: string;
  proposer_name: string;
  motivation: string;
  impact_scope: string;
  alternatives: string;
  risks: string;
  existing_coverage: string;
  status: "proposed" | "discussing" | "review_pending" | "published" | "disputed" | "closed" | "archived";
  acceptance_item_id?: string | null;
  published_material_id?: string | null;
  parent_post_id?: string | null;
  relation_type: string;
  source_material_id?: string | null;
  current_chain_id: string;
  previous_chain_id?: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  chain_id?: string;
  chain_aliases?: string[];
  latest_activity_at?: string | null;
  latest_activity_preview?: string | null;
}

export interface PublicMaterialRevision {
  revision_id: string;
  material_id: string;
  project_id: string;
  source_post_id: string;
  version: number;
  title: string;
  content: string;
  status: "active" | "disputed" | "superseded" | "archived";
  review_acceptance_item_id?: string | null;
  review_result_id?: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface MaterialImpactLink {
  impact_id: string;
  project_id: string;
  material_id: string;
  revision_id?: string | null;
  target_type: "canon" | "artifact" | "chapter" | "channel_post";
  target_id: string;
  impact_action: "review_needed" | "rewrite_target" | "add_rationale_patch";
  status: "open" | "resolved" | "archived";
  note: string;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  resolved_at?: string | null;
}

export interface PublicMaterial {
  material_id: string;
  project_id: string;
  source_post_id: string;
  room_stage: string;
  domain: "world_rule" | "character" | "main_plot" | "chapter" | "foreshadow" | "constraint_message";
  title: string;
  status: "active" | "disputed" | "superseded" | "archived";
  active_revision_id?: string | null;
  current_version: number;
  review_acceptance_item_id?: string | null;
  review_result_id?: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  revisions?: PublicMaterialRevision[];
  active_revision?: PublicMaterialRevision | null;
  impacts?: MaterialImpactLink[];
  impact_count?: number;
  open_impact_count?: number;
}

export interface ContentRevision {
  revision_id: string;
  document_id: string;
  version: number;
  raw_content: string;
  summary: string;
  created_by: string;
  created_at: string;
}

export interface ContentBlock {
  block_id: string;
  document_id: string;
  revision_id: string;
  block_type: string;
  block_subtype: string;
  title: string;
  order_index: number;
  raw_content: string;
  structured_payload: Record<string, unknown>;
  parent_block_id?: string | null;
  created_at: string;
}

export interface ContentRelation {
  relation_id: string;
  project_id: string;
  source_target_type: string;
  source_id: string;
  relation_type: string;
  target_target_type: string;
  target_id: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface ContentScope {
  scope_id: string;
  project_id: string;
  target_type: string;
  target_id: string;
  dimension: string;
  scope_key: string;
  scope_value: string;
  sort_order: number;
  created_at: string;
}

export interface ContentDocument {
  document_id: string;
  project_id: string;
  family: string;
  doc_type: string;
  title: string;
  status: string;
  current_revision_id?: string | null;
  source_mode: string;
  created_by: string;
  created_at: string;
  updated_at: string;
  current_revision?: ContentRevision | null;
  revisions?: ContentRevision[];
  blocks?: ContentBlock[];
  scopes?: ContentScope[];
  relations?: ContentRelation[];
}

export interface ContentScopeIndexTargetEntry {
  target_type: string;
  target_id: string;
  scope_key: string;
  scope_value: string;
  sort_order: number;
}

export interface ContentScopeIndex {
  targets: Record<string, ContentScope[]>;
  by_dimension: Record<string, Record<string, ContentScopeIndexTargetEntry[]>>;
}

export interface AvailableAgent {
  name: string;
  agent_id: string;
  label: string;
  mention: string;
  description: string;
  membership: "member" | "invitable";
}

export interface SummarySnapshot {
  project: NovelProject | null;
  canon: {
    approved: number;
    proposed: number;
    total: number;
  };
  artifacts: ArtifactRecord[];
  chapters: ChapterRecord[];
  characters: CharacterProfile[];
  foreshadows: ForeshadowEntry[];
  agent_health: Array<{
    agent_id: string;
    name: string;
    label: string;
    kind: string;
    quality_score: number;
    evaluation_count: number;
    optimized_from_evaluation?: string | null;
    last_recommendations?: string | null;
  }>;
  consistency: {
    open_foreshadows: number;
    characters: number;
    chapters: number;
    drafted_chapters: number;
    next_chapter_number: number;
    warning_count: number;
    warnings: string[];
    low_score_agents?: Array<{
      agent_id: string;
      name: string;
      label: string;
      quality_score: number;
    }>;
  };
  rooms: Array<Record<string, unknown>>;
}

export interface ProjectSnapshot {
  project: NovelProject;
  chain_id: string;
  current_post?: ChannelPost | null;
  provider: string;
  model: string;
  provider_source: string;
  conversation: ConversationItem[];
  summary: SummarySnapshot;
  workflow: WorkflowState;
  room_workflows?: Record<string, WorkflowState>;
  acceptance_items_by_room: Record<string, AcceptanceItem[]>;
  acceptance_summary_by_room: Record<string, AcceptanceRoomSummary>;
  project_acceptance_summary: ProjectAcceptanceSummary;
  rollback_requests: RollbackRequest[];
  rollback_summary: RollbackSummary;
  channel_posts_by_room?: Record<string, ChannelPost[]>;
  public_materials?: PublicMaterial[];
  material_impacts?: MaterialImpactLink[];
  content_documents?: ContentDocument[];
  content_blocks?: ContentBlock[];
  content_relations?: ContentRelation[];
  content_scope_index?: ContentScopeIndex;
  activity: ActivityItem[];
  stream_preview: StreamPreviewItem[];
  current_room: Room | null;
  rooms: Room[];
  room_members: AgentProfile[];
  invitable_agents: AgentProfile[];
  available_agents: AvailableAgent[];
  canon_entries: CanonEntry[];
  artifacts: ArtifactRecord[];
  chapters: ChapterRecord[];
  characters: CharacterProfile[];
  foreshadows: ForeshadowEntry[];
  trace: string;
}

export interface HealthStatus {
  status: string;
  provider: string;
  model: string | null;
  provider_source: string | null;
  config_valid: boolean;
  error: string | null;
  env_path: string | null;
  env_exists: boolean;
  data_dir: string;
}

export interface StoryReviewResponse {
  project_id: string;
  summary: SummarySnapshot;
  warnings: string[];
  recommendations: string[];
  snapshot: ProjectSnapshot;
}

export interface AutoRunResponse {
  steps: AutoRunStep[];
  snapshot: ProjectSnapshot;
}

export interface AutoRunStep {
  step_id: string;
  room_stage: string;
  acceptance_item_id?: string | null;
  owner_agent: string;
  instruction: string;
  reply: string;
  workflow_stage: string;
  stage_before: string;
  stage_after: string;
  duration_ms: number;
  instruction_source: "proxy" | "fallback";
}

export interface AutoRunMetrics {
  started_at: string | null;
  ended_at: string | null;
  total_duration_ms: number;
  steps_total: number;
  steps_deduped: number;
  proxy_ms_total: number;
  send_ms_total: number;
  snapshot_ms_total?: number;
  last_snapshot_ms?: number;
  error_step_id: string | null;
  error_category?: string | null;
  last_blocking_reason?: string | null;
  last_blocking_message?: string | null;
  last_snapshot_diagnostics?: Record<string, number>;
}

export interface AutoRunJobResponse {
  job_id: string;
  project_id: string;
  kind: string;
  chain_id: string;
  status: string;
  payload: {
    max_steps?: number;
    stop_stage?: string;
    timeout?: number;
    pause_requested?: boolean;
    metrics?: AutoRunMetrics;
    [key: string]: unknown;
  };
  steps: AutoRunStep[];
  error: string | null;
  created_at: string;
  updated_at: string;
  snapshot: ProjectSnapshot;
}

export interface ChatResponse {
  project_id: string;
  chain_id: string;
  reply: string;
  snapshot: ProjectSnapshot;
}

export interface ChatJobResponse {
  job_id: string;
  project_id: string;
  chain_id: string;
  message: string;
  status: string;
  error: string | null;
  created_at: string;
  updated_at: string;
  result: ChatResponse | null;
  snapshot?: ProjectSnapshot;
  preview?: ChatJobPreview;
}

export interface ChatJobPreview {
  project: NovelProject;
  chain_id: string;
  current_post?: ChannelPost | null;
  provider: string;
  model: string;
  provider_source: string;
  conversation: ConversationItem[];
  stream_preview: StreamPreviewItem[];
  summary: SummarySnapshot;
  workflow: WorkflowState;
  room_workflows?: Record<string, WorkflowState>;
  rooms: Room[];
  current_room: Room | null;
  channel_posts_by_room?: Record<string, ChannelPost[]>;
  public_materials?: PublicMaterial[];
  material_impacts?: MaterialImpactLink[];
  acceptance_items_by_room: Record<string, AcceptanceItem[]>;
  acceptance_summary_by_room: Record<string, AcceptanceRoomSummary>;
  project_acceptance_summary?: ProjectAcceptanceSummary;
  rollback_requests?: RollbackRequest[];
  rollback_summary?: RollbackSummary;
  activity: ActivityItem[];
}

export interface CreateProjectInput {
  title: string;
  genre: string;
  premise: string;
}

export interface CreateRoomInput {
  title: string;
  description: string;
  owner_agent_id?: string | null;
}

export interface CreateAgentInput {
  name: string;
  label: string;
  description: string;
  kind: "owner" | "specialist";
  system_prompt?: string | null;
}

export interface ChatInput {
  message: string;
  chain_id?: string | null;
  room_stage?: string | null;
  post_id?: string | null;
  acceptance_item_id?: string | null;
  timeout?: number;
}

export interface TruncateChatHistoryInput {
  packet_id: string;
  chain_id?: string | null;
  room_stage?: string | null;
  post_id?: string | null;
  inclusive?: boolean;
}

export interface RegenerateChatReplyInput {
  packet_id: string;
  chain_id?: string | null;
  room_stage?: string | null;
  post_id?: string | null;
  timeout?: number;
}

export interface CreateAcceptanceItemInput {
  room_stage: string;
  title: string;
  supplemental_content?: string;
  expected_result?: string;
  discussion_direction?: string;
  acceptance_criteria?: string[];
}

export interface UpdateAcceptanceItemInput {
  title?: string;
  supplemental_content?: string;
  expected_result?: string;
  discussion_direction?: string;
  acceptance_criteria?: string[];
}

export interface CreateChannelPostInput {
  room_stage: string;
  domain: ChannelPost["domain"];
  title: string;
  proposer_name?: string;
  motivation?: string;
  impact_scope?: string;
  alternatives?: string;
  risks?: string;
  existing_coverage?: string;
  status?: "proposed" | "discussing";
}

export interface PublishChannelPostInput {
  material_title: string;
  material_content: string;
  impacts?: Array<{
    target_type: MaterialImpactLink["target_type"];
    target_id: string;
    impact_action: MaterialImpactLink["impact_action"];
    note?: string;
  }>;
}

export interface CreateChannelPostObjectionInput {
  proposer_name?: string;
  motivation: string;
  title?: string | null;
  impact_scope?: string;
  alternatives?: string;
  risks?: string;
  existing_coverage?: string;
}

export interface CloseChannelPostInput {
  resolution_note?: string;
}
