# AgentWorld 协作治理与阶段回退开发计划

## 总目标
- 在现有“三频道 + 阶段验收清单”基础上，补齐协作治理能力，让频道主 owner agent 更像真正的主持人，而不是一个什么都自己答的超级助手。
- 建立“阶段内执行、跨阶段回退、资料可追踪、提示词可迭代”的运行机制。
- 先落地高价值基础能力，再推进更深的状态机和自动优化闭环。

## 产品定义
- 频道主 owner agent：当前频道的主持者，负责判断用户意图、组织讨论、调度协作者、写入阶段结果、触发复核与完结。
- specialist agent：为某类问题提供专项能力的协作者，例如历史顾问、人物顾问、冲突设计师、章节执行者。
- 协作治理：围绕“什么时候该自己答、什么时候该拉人、什么时候该回退、什么时候该完结”的规则与工具集。
- 阶段回退：后续频道发现上游阶段存在缺口时，能够结构化打回上一阶段重新讨论，而不是靠自然语言提醒。
- 资料权限详情：Agent 详情中列出的“可访问资料 / 写入范围”不再只是文案，而是可以点击查看当前数据与跳转目标的资源入口。

## 当前阶段
- 阶段 1 已完成：需求收敛与方案分层。
- 当前进入：阶段 4 第一版结构化 rollback request 已落地，正在补 reviewer 驱动的恢复闭环与更完整的前端承接。

## 各阶段

### 阶段 1：需求收敛与方案冻结
- [x] 明确当前新问题不再是基础清单系统，而是 owner 协作治理和跨阶段返工机制。
- [x] 明确四个核心方向：
- [x] owner 工具是否过多，需要进一步职责分工
- [x] owner 如何主动创建/邀请需要的 specialist
- [x] 后续阶段发现前序阶段不足时，如何结构化打回
- [x] 可访问资料 / 写入范围如何点击查看详情
- [x] 决定本轮先做“工具边界 + 拉人提示 + 资料详情”，再做“阶段回退状态机”
- **状态：** complete

### 阶段 2：owner 权限分层与协作触发
- [x] 细分 owner 工具权限，不再让所有 owner 使用同一整套广谱工具集。
- [x] 为 `world_spirit_agent / outline_agent / director_agent` 分别定义更贴近频道职责的工具边界。
- [x] 在运行时注册层同步收窄 owner 的真实可调用目标，而不只是 UI 展示层收窄。
- [x] 强化 owner prompt，明确以下场景必须优先做协作判断：
- [x] 任务跨两个以上创作维度
- [x] 预期输出较长或需要正式落地 artifact
- [x] 当前验收项缺少专项知识或需要并行推进
- [x] 需要执行 review / completion / stage advance 前的前置检查
- [x] owner 选择“不拉人”时，要求给出简短理由，保留可观察的决策痕迹。
- **状态：** complete

### 阶段 3：Agent 资料权限详情化
- [x] 将 `readable_resources / writable_resources` 从字符串列表升级为结构化资源描述。
- [x] 资源描述至少包括：
- [x] `key`
- [x] `label`
- [x] `description`
- [x] `scope`
- [x] `resource_kind`
- [x] `supports_detail`
- [x] Agent 详情页中把资源条目渲染为可点击卡片。
- [x] 点击后可以查看当前项目内对应资源详情，例如：
- [x] canon 概览
- [x] artifacts 列表
- [x] character profiles
- [x] foreshadows
- [x] history / workflow 类说明项
- [x] 尽量复用现有详情弹窗与跳转能力，不重复造新的孤立弹窗体系。
- **状态：** complete

### 阶段 4：阶段打回与返工闭环
- [x] 补齐 relay / rollover 相关消息在 snapshot 中的隐藏与显示规则，避免内部接力文本污染可见会话。
- [x] 支持 owner 在同一次请求内创建 specialist 后继续 relay，避免新建协作者后因旧 session 缺少 processor 而中断接力。
- [x] 为后台 chat / auto-run 作业补充心跳续写，降低长任务在前端被误判为卡死的风险。
- [x] 新增“阶段打回”领域模型，允许后续频道对前序频道提出结构化返工要求。
- [ ] 打回记录至少包括：
- [x] 来源频道
- [x] 目标频道
- [x] 来源验收项
- [x] 问题描述
- [x] 阻塞级别
- [x] 期望补齐结果
- [x] 关联链路 / packet
- [x] 区分硬打回与软回补：
- [x] 硬打回会阻塞当前频道完结或阶段推进
- [x] 软回补只生成追踪项，不阻塞当前讨论
- [x] 打回后自动在上游频道生成待讨论验收项。
- [x] 上游修复并通过 reviewer 后，下游频道可恢复推进。
- [x] `active_room_stage` 的选择逻辑需要支持因返工重新聚焦上游频道，而不是只单向前进。
- **状态：** in_progress

### 阶段 5：提示词优化闭环
- [x] 记录 owner 的协作治理行为信号，例如：
- [x] 是否主动调用 `list_project_agents`
- [x] 是否调用 `ensure_specialist_agent`
- [ ] 是否自行跳过协作判断
- [x] 是否频繁被下游打回
- [x] 是否频繁 review 不通过
- [x] 把上述信号沉淀为后续 `review_project_agent / optimize_project_agent` 的输入依据。
- [x] 设计 prompt 优化策略：
- [x] 静态基线 prompt
- [x] 项目级 agent 优化补丁
- [x] 基于评估结果的增量 guidance
- [x] 在 snapshot / Agent 详情中展示最新治理信号与项目级 prompt patch
- **状态：** in_progress

### 阶段 6：测试与回归
- [x] owner 工具收窄测试
- [x] owner prompt / permissions 快照测试
- [x] 资料权限详情可见性与点击测试
- [x] API 快照兼容测试
- [x] 阶段打回状态流测试
- [x] 构建与主 API 回归测试
- **状态：** complete

## 本轮实现范围
- 本轮优先实现：
- owner 工具权限分层
- owner 协作拉人 prompt 强化
- Agent 资料权限详情可点击查看
- 本轮暂不完整实现：
- 阶段打回状态机
- 自动 prompt 优化闭环
- 当前仓库额外推进但尚未并入正式阶段定义：
- relay / rollover 可见性清理
- 同请求内新建 specialist 后的自动接力修复
- 后台任务心跳保活
- assistant / streaming thinking 片段展示优化
- 当前阶段 4 已落地的第一版闭环：
- `rollback_requests` 持久化模型与 repository
- 自动生成上游 rollback 验收项
- hard rollback 焦点回退与 activate-room 阻塞
- rollback summary / requests 注入 snapshot 与 API
- resolve 接口会归档自动生成的 rollback 验收项并恢复频道焦点
- 上游 rollback 验收项在 review 通过后经 `complete_acceptance_item` 完结时，会自动 resolve 对应 rollback 并把焦点切回下游来源频道

## 关键实现规则
1. owner 权限收窄必须同时作用于“真实运行时工具注册”和“前端权限展示”，不能只改文案。
2. 资料权限详情优先复用现有 `snapshot` 中已有的数据，不为了详情展示再引入重量级新接口。
3. 阶段打回不能仅靠修改 `active_room_stage` 字符串，需要有结构化返工记录。
4. reviewer 与 acceptance checklist 的现有闭环保持不变，新的协作治理必须兼容当前验收流程。

## 已做决策
| 决策 | 理由 |
|------|------|
| 先做 owner 权限分层 | 这是 owner 总是自己答问题的直接成因之一 |
| 先做协作拉人 prompt 强化 | 单有工具不等于会用，先提高 owner 调度倾向 |
| 先做资料详情点击 | 这是用户可直接感知、同时实现成本适中的优化 |
| 阶段打回放到下一阶段 | 涉及状态机、阻塞规则和跨频道链路，设计复杂度更高 |

## 关键问题
1. owner 收窄后的最小可用工具集要如何划分，既不失能，也不重新膨胀。
2. 资源详情是统一用一个“资源详情弹窗”，还是直接跳转到既有 artifact/canon/detail 视图。
3. 阶段打回是否单独建表，还是先基于 acceptance item + metadata 落地第一版。

## 遇到的问题
| 问题 | 尝试次数 | 解决方案 |
|------|---------|---------|
| 现有规划文件仍停留在上一轮多频道清单主任务 | 1 | 以本轮“协作治理与阶段回退”重新建立基线 |
| 终端读取现有中文规划文件存在乱码观感 | 1 | 直接重写为本轮统一 UTF-8 基线文档 |

## 备注
- 文档写入后立即进入阶段 2 与阶段 3 的第一批实现。
- 每完成一批代码改动，都要同步更新 `progress.md` 与阶段状态。
## 2026-04-01 Addendum: Runtime Rollback Tools
- Stage 4 remains `in_progress`, but the runtime tool surface is now wired end to end.
- Completed in this slice:
- Added runtime owner tools for `create_rollback_request` and `resolve_rollback_request`.
- Registered both processors in the shared runtime workspace and owner tool target sets.
- Added activity-summary rendering for the new rollback tool responses in snapshot building.
- Added real chat-flow regression tests proving owners can create and resolve rollback requests through tool calls.
- Stage 6 regression coverage should still be treated as `in_progress`, but rollback runtime-tool coverage is now included in the passing backend suite.
- Remaining likely next steps:
- Decide whether to add prompt guidance for when owners should prefer rollback tools over plain discussion text.
- Decide whether to fix automatic `acceptance_item_id` metadata propagation into tool packets, instead of relying on the agent to pass the id explicitly from context.
- Decide whether frontend UI should surface rollback tool activity more explicitly than the current snapshot summary.
## 2026-04-01 Addendum: Tool Metadata Propagation
- A follow-up gap from the rollback runtime-tool slice has now been closed.
- Tool-call packets now preserve upstream request metadata, which restores the intended default behavior for tools that read context from packet metadata.
- This especially matters for acceptance-linked tools such as `save_acceptance_result`, `review_acceptance_result`, `complete_acceptance_item`, and `create_rollback_request`.
- Remaining likely next steps after this fix:
- Decide whether to add prompt guidance that explicitly reminds owners they can rely on the current acceptance context.
- Decide whether to surface rollback activity and linked acceptance context more clearly in the frontend.
## 2026-04-01 Addendum: Frontend Rollback Visibility
- Stage 4 remains `in_progress`, but rollback state is no longer only visible through raw snapshot data.
- Completed in this slice:
- Added frontend typing for `rollback_requests` and `rollback_summary`.
- Added explicit rollback summary cards in the main room header and the right-side channel details panel.
- Added per-room rollback status badges in the room list so blocked or waiting rooms are visible at a glance.
- Added quick entry points from rollback cards to linked acceptance items and repair discussions.
- Added frontend support for `source_type="rollback"` acceptance items so they are labeled as rollback items instead of generic custom items.
- Remaining likely next steps:
- Decide whether rollback cards need a dedicated detail dialog or timeline view.
- Decide whether resolved rollback history should also be visible in the UI, instead of only open requests.
## 2026-04-01 Addendum: Frontend Rollback Detail And History
- Stage 4 remains `in_progress`, but the rollback UI now covers both active repair flow and recent resolved history.
- Completed in this slice:
- Added a dedicated rollback detail dialog in `react/src/components/ChannelDiscussion.tsx`.
- The dialog now shows route, severity, status, reason, expected fix, resolution note, timestamps, linked acceptance items, and room-jump actions.
- Added recent resolved rollback cards so users can still inspect finished repair loops even when no open rollback remains in the current room.
- Rebuilt the frontend bundle and refreshed static assets:
- `agentworld_app/src/agentworld_app/web/static/assets/index-BUO4yt7-.js`
- `agentworld_app/src/agentworld_app/web/static/assets/index-BmNmpJvM.css`
- Remaining likely next steps:
- Decide whether Stage 6 should add automated frontend regression coverage for the rollback summary cards and detail dialog.
- Decide whether resolved rollback history needs filtering or pagination if the project accumulates many rollback records.
## 2026-04-01 Addendum: Frontend Rollback Regression Coverage
- Stage 6 remains `in_progress`, but the frontend now has its first rollback-specific automated checks.
- Completed in this slice:
- Added a lightweight test harness to `react` with a `test` script powered by `vitest`.
- Extracted pure rollback UI helper logic into `react/src/lib/rollback-ui.ts` so sorting, relation labels, route labels, status labels, and room badge rules can be tested without mounting the full discussion component.
- Added `react/src/lib/rollback-ui.test.ts` covering the core rollback display rules that drive the room list and rollback summary cards.
- Rebuilt the frontend bundle again after the helper extraction; the current static asset pair is:
- `agentworld_app/src/agentworld_app/web/static/assets/index-Dy6S5cs_.js`
- `agentworld_app/src/agentworld_app/web/static/assets/index-BmNmpJvM.css`
- Remaining likely next steps:
- Decide whether to stop at helper-level coverage or extend Stage 6 with a rendered component test for the rollback detail dialog interactions.
- Decide whether to clean up the existing frontend lint warnings in `ChannelDiscussion.tsx` and shared UI primitives as a separate maintenance slice.
## 2026-04-01 Addendum: Frontend Rollback Interaction Tests
- Stage 6 remains `in_progress`, and the rollback UI now has rendered interaction coverage in addition to helper coverage.
- Completed in this slice:
- Added `react/src/components/ChannelDiscussion.rollback.test.tsx` to verify:
- users can open rollback detail from an active rollback card
- the rollback detail dialog shows key route / reason / expected-fix / linked-item data
- jumping from rollback detail into the repair room calls the provided room-activation flow
- resolved rollback history still remains inspectable even when there are no open rollback requests
- Added `react/src/test/setup.ts` with the minimal jsdom/browser polyfills needed for the current Radix + scroll-area based UI.
- Added `@testing-library/react` and `@testing-library/user-event` as dev dependencies for rendered interaction tests.
- Remaining likely next steps:
- Decide whether to treat the remaining lint warnings as the next maintenance slice.
- Decide whether to add accessibility descriptions to the current dialogs, since Radix warns in tests when dialog content has no explicit description.
## 2026-04-01 Addendum: ChannelDiscussion Cleanup
- Stage 6 remains `in_progress`, and the rollback area cleanup has reduced noise in both lint and dialog-based tests.
- Completed in this slice:
- Replaced unstable inline fallback objects/arrays in `react/src/components/ChannelDiscussion.tsx` with shared module-level empty constants, removing the local `react-hooks/exhaustive-deps` warnings in that file.
- Added explicit hidden dialog descriptions to the current ChannelDiscussion dialogs so Radix dialog warnings no longer appear when rollback interaction tests open those panels.
- Rebuilt the frontend bundle again; the current static asset pair is:
- `agentworld_app/src/agentworld_app/web/static/assets/index-DQV_mmFe.js`
- `agentworld_app/src/agentworld_app/web/static/assets/index-BmNmpJvM.css`
- Remaining likely next steps:
- Decide whether to clean the remaining 6 `react-refresh/only-export-components` warnings in shared UI primitive files.
- Decide whether to stop here or continue with broader frontend bundle-size cleanup, since Vite still warns about the large main chunk.
## 2026-04-01 Addendum: UI Primitive Cleanup And Prompt Inventory Sync
- The previously pending shared UI primitive warning cleanup is no longer pending.
- Completed in commit `87c807d fix: finish ui refresh cleanup`:
- extracted `buttonVariants` / `toggleVariants` into standalone files
- fixed the remaining `pagination.tsx` / `toggle-group.tsx` imports
- removed the last `react-refresh/only-export-components` warning exports from shared UI primitive files
- `npm run lint` in `d:\V2\react` now passes with 0 warnings
- Runtime prompt files are present in `agentworld_app/src/agentworld_app/runtime/prompts/`; they were not missing from the repo, only easy to overlook.
- Completed in this slice:
- moved managed preset specialist prompts out of `agentworld_app/src/agentworld_app/domain/presets.py`
- added `agentworld_app/src/agentworld_app/runtime/prompts/specialists/*.md`
- documented the prompt directory layout in `agentworld_app/src/agentworld_app/runtime/prompts/README.md`
- made `AGENTWORLD_PROMPT_DIR` support partial overrides by falling back to builtin prompt files when an override file is missing
- added focused regression coverage for prompt-dir fallback and managed specialist prompt creation
- Stage 5 remains `pending`, but the remaining work is now prompt optimization/governance rather than prompt-file extraction.
- Stage 6 is now `complete`; the newly added coverage locks the remaining owner tool narrowing, owner prompt/permissions snapshots, and Agent resource-detail interaction paths.
- Verified in this slice:
- `python -m pytest agentworld_app/tests -q` -> `44 passed`
- `npm run test` in `d:\V2\react` -> `8 passed`
- `npm run lint` in `d:\V2\react` -> success

## 2026-04-01 Addendum: Stage 5 Prompt Patch Foundation
- Stage 5 should now be treated as `in_progress` rather than `pending`.
- Completed in this slice:
- stopped `optimize_agent()` from overwriting builtin or explicit base prompts through `system_prompt`
- added runtime prompt composition so the effective prompt is now `base prompt + metadata prompt patch`
- added `agentworld_app/src/agentworld_app/runtime/prompt_patches.py` for prompt-patch metadata keys and composition
- added `agentworld_app/src/agentworld_app/runtime/prompts/project_prompt_patch.md` so the project-level optimization patch template also lives in prompt files rather than Python
- updated `review_project_agent` to capture owner collaboration-governance signals from runtime packet history
- updated `optimize_project_agent` / `AgentEvaluationService.optimize_agent()` to persist project-level optimization output into metadata prompt patch fields
- added focused regression coverage for prompt composition and owner governance signal capture
- Remaining likely next steps:
- enrich governance signals beyond the current minimal tool-call / blocker / rollback set
- decide whether to surface the latest governance signals directly in snapshot or API payloads for the UI
- decide whether Stage 4 reviewer-driven rollback recovery should feed additional structured signals into the same optimization loop

## 2026-04-01 Addendum: Stage 5 Signal Visibility
- Completed in this slice:
- corrected the main Stage 5 status line so the plan file itself now visibly shows `in_progress`
- exposed `prompt_patch`, `prompt_patch_source`, `prompt_patch_updated_at`, `governance_signals`, and `governance_signals_updated_at` in agent snapshot payloads
- surfaced the latest project prompt patch and governance-signal summary in the Agent detail dialog
- added snapshot/API regression coverage plus frontend rendered assertions for the new Agent detail sections
- rebuilt the frontend bundle and refreshed static assets for the backend web app
- Remaining likely next steps:
- decide whether governance signals should also appear in room-level snapshot summaries instead of only Agent detail
- enrich the signal model to detect silent collaboration skips instead of only explicit calls and negative outcomes

## 2026-04-01 Addendum: Stage 5 Independent Optimizer Layer
- Stage 5 remains `in_progress`, but the optimization path is no longer only "latest review -> template patch".

## 2026-04-08 Addendum: Room-Level Review Policy
- Status: completed for the first usable `per_room` slice.
- Landed in this slice:
- added true review-policy granularity switching: `per_item | per_room`
- added reviewer-owned `review_room_stage` flow and room-stage review records in workflow metadata / snapshot
- added manual room-review request API and auto-trigger plumbing for room-level review
- updated the checklist UI so `per_room` exposes room review state and stops foregrounding per-item review actions
- Important implementation rule:
- in `per_room` mode, system checklist sync no longer keeps `quality` as a normal open acceptance item
- room-review freshness signatures are now semantic and no longer depend on timestamp churn
- Remaining follow-up candidates:
- decide whether room review should also be surfaced more prominently in room list / workflow overview cards
- decide whether reviewer room-review outcomes should feed additional optimizer/governance signals

## 2026-04-07 Addendum: AgentFlow SDK Skill Support
- New execution track: add Codex-style skill support to the `agentflow` SDK layer before wiring it into upper application layers.
- Scope for this slice:
- add structured skill parsing in `agentflow/skills.py`
- add `SkillPlugin` as an agent-level prompt/context layer
- make `Agent.to_spec()` / `Agent.from_spec()` support `PluginConfig(kind="skill")`
- unify `SkillCatalogProcessor` and `SkillReadProcessor` on the shared skill parser
- add SDK regression coverage and docs
- Status:
- SDK integration and tests are in progress for this slice
- upper-layer `agentworld_app` adoption is intentionally deferred

## 2026-04-07 Addendum: Unified Content Network v1
- New execution track: introduce the unified content-network model as the primary creative-content layer for `agentworld_app`.
- Scope landed in this slice:

## 2026-04-08 Addendum: Browser Validation And Submission Gate

### Status
- This slice is now the active closure track for the recent send / regenerate / tool-call stability fixes.
- Shipping gate for this slice is explicitly tightened:
- real browser validation must pass before the work counts as done
- passing tests alone are not sufficient

### Completed
- Confirmed the current high-risk regression surface is concentrated in:
- room send flow
- enter-to-send behavior
- regenerate flow
- tool-call execution visibility
- assistant reply persistence after streaming
- Confirmed the current fix direction is correct at the SDK / adapter layer rather than as another frontend-only patch:
- `agentflow/llm/openai_adapter.py` now tolerates OpenAI-compatible providers that emit pseudo tool calls as plain text
- text forms such as `[Tool Call] ...` and JSON-shaped `{"name": ..., "arguments": ...}` are normalized back into real tool calls
- Created and reused a real browser validation track under `tmp/browser-validation/20260408-live/`
- Re-validated live project interaction instead of relying only on mocked tests or API assertions

### Remaining To Close
- Update plan/progress/findings and the local project-understanding document with this validation standard
- Re-run the critical automated suites after the latest browser verification
- Submit the current tracked fixes as a detailed commit

### Guardrails
- Do not treat "UI looks less broken after refresh" as success
- Do not submit screenshot dumps or `tmp/` evidence by default unless explicitly needed
- Keep the fix centered on shared runtime / adapter behavior when the bug is cross-provider or cross-room

## 2026-04-08 Addendum: Project Entry URL Sync

### Status
- Landed as part of this same closure slice.

### Completed
- Fixed the project-entry URL race by moving project selection sync onto React Router state in `react/src/pages/Index.tsx`
- Added immediate `projects` query backfill for newly created projects so create-and-enter does not depend on list refetch timing
- Added focused frontend regression coverage in `react/src/pages/Index.test.tsx`
- Re-validated in a real browser session that create -> enter workspace now keeps the `project` query parameter

### Remaining Follow-up
- Browser automation accessibility refs are still less reliable than DOM-triggered clicks for some hover-heavy card actions
- That is now an automation ergonomics issue, not the current product-state bug
- added unified persistence for `ContentDocument / ContentRevision / ContentBlock / ContentRelation / ContentScope`
- completed `ContentNetworkService` with legacy backfill, native save/query/read flows, and snapshot payload generation
- wired new semantic runtime tools:
- `save_entity_doc`
- `save_state_sheet`
- `save_production_doc`
- `publish_consensus_doc`
- `query_content_documents`
- `read_content_document`
- `query_related_content`
- integrated the service into `AgentWorldBackend`, `ServiceContainer`, runtime workspace registration, and snapshot building
- kept legacy tables/tools as compatibility paths and added dirty/signature-based resync for legacy writes
- added prompt-pack routing guidance in `runtime/prompts/prompt_packs/content_network_routing.md`
- updated frontend snapshot typings for:
- `content_documents`
- `content_blocks`
- `content_relations`
- `content_scope_index`
- Status:
- core v1 backend implementation is complete for this slice
- frontend still only consumes the new payload minimally; dedicated content-network UI remains a later slice
- Completed in this slice:
- added `agentworld_app/src/agentworld_app/domain/agent_optimizer.py` as an independent optimizer layer
- the optimizer now reads the current effective prompt plus a recent evaluation window instead of only the latest review text
- repeated low-score issue families are promoted into stable `agent` prompt rules; one-off low-score comments stay out of the prompt by default
- the optimizer now routes repeated issues into `agent`, `code`, and `human` recommendation tracks
- added `optimizer_report` metadata, snapshot exposure, and Agent detail UI visibility for the new independent optimizer output
- updated `project_prompt_patch.md` so prompt patches render compact active rules instead of dumping raw weaknesses/recommendations verbatim
- Remaining likely next steps:
- decide whether the independent optimizer layer should stay rule-based or hand off final synthesis to a real optimizer agent / LLM pass
- enrich issue-family clustering beyond the current heuristic family buckets
- add explicit silent-collaboration-skip detection into the governance signal collector and feed it into the optimizer

## 2026-04-02 Addendum: Stage 5 Proposal / Executor Split
- Stage 5 remains `in_progress`, but the optimization flow is now explicitly split into diagnosis and execution.
- Completed in this slice:
- added `agentworld_app/src/agentworld_app/domain/agent_optimization_execution.py`
- `IndependentAgentOptimizer` now emits structured `layer_proposals` instead of only implicit prompt-patch intent
- the optimizer report now distinguishes suggested layers such as `project_patch`, `experience_pack`, `base_prompt_review`, `code`, and `human`
- `AgentEvaluationService.optimize_agent()` now runs the optimizer first and a separate executor second
- only `project_patch` is auto-applied in code; higher-impact layers remain `review_required`
- optimizer reports now include `execution_summary` so the UI/API can tell which layer was applied versus deferred
- the Agent detail panel now shows the proposed change layers and their execution status directly
- Verified in this slice:
- `python -m pytest agentworld_app/tests -q` -> `49 passed`
- `npm run test` in `d:\V2\react` -> `8 passed`
- `npm run build` in `d:\V2\react` -> success, generated `index-CYkqbS4G.js`
- Remaining likely next steps:
- decide who curates `experience_pack` proposals and where those files should live in `agentworld_app`
- decide whether `base_prompt_review` should stay manual-only or graduate to a dedicated curator/optimizer agent flow
- decide whether the SDK `skill` layer should later host reusable experience packs, or whether AgentWorld should keep them as app-level prompt fragments first

## 2026-04-02 Addendum: Stage 5 Experience Pack Runtime Layer
- Stage 5 remains `in_progress`, and `experience_pack` is now a real runtime prompt layer instead of only an optimizer proposal label.
- Completed in this slice:
- added `agentworld_app/src/agentworld_app/runtime/experience_packs.py`
- added file-based experience assets under `agentworld_app/src/agentworld_app/runtime/prompts/experience/`
- added `agentworld_app/src/agentworld_app/runtime/prompts/experience_layer.md`
- updated prompt composition so the effective order is `base prompt -> experience layer -> project patch`
- exposed runtime catalog and manual apply APIs for experience packs
- exposed active experience-pack metadata in snapshot / Agent detail payloads
- extended the Agent detail panel with manual curation controls so users can list, toggle, clear, and save packs directly from the UI
- added regression coverage for prompt composition, API application, and frontend curation flow
- Verified in this slice:
- `python -m pytest agentworld_app/tests -q` -> `52 passed`
- `npm run test` in `d:\V2\react` -> `9 passed`
- `npm run lint` in `d:\V2\react` -> success
- `npm run build` in `d:\V2\react` -> success, generated `index-Bcuxjz75.js` and `index-OfdgZaLQ.css`
- Remaining likely next steps:
- connect optimizer `experience_pack` proposals to a curator / optimizer review flow instead of leaving them manual-only
- decide whether reusable pack authoring should stay inside `agentworld_app` first or later sync outward to SDK `skill` assets
- consider whether the Agent detail UI needs pack grouping, ordering, or preview-only modes once the pack library grows

## 2026-04-02 Addendum: Stage 5 Experience Pack Curator Review Flow
- Stage 5 remains `in_progress`, and optimizer `experience_pack` proposals now land in a real curator review flow instead of stopping at a review hint.
- Completed in this slice:
- added `agentworld_app/src/agentworld_app/domain/experience_pack_review.py`
- `AgentEvaluationService.optimize_agent()` now stages pending `experience_pack_reviews` into agent metadata after the optimizer/executor pass
- added `AgentEvaluationService.review_experience_pack_proposal()` so curator decisions can approve/apply or reject a proposal
- approving a proposal now updates both active `experience_pack_refs` and the matching `optimizer_report.layer_proposals[*]` execution state
- rejecting a proposal now records the review result back into the stored review artifact and optimizer report
- exposed `experience_pack_reviews` in snapshot payloads and added `POST /api/projects/{project_id}/agents/{agent_id}/experience-pack-proposals/{proposal_id}/review`
- extended Agent detail UI so pending experience-pack proposals can be reviewed and applied directly from the existing “经验包 / 方法论” panel
- repaired and expanded `react/src/components/ChannelDiscussion.rollback.test.tsx` so rollback, agent detail, manual curation, and proposal-review flows are all covered again
- Verified in this slice:
- `python -m pytest agentworld_app/tests -q` -> `54 passed`
- `npm run test` in `d:\V2\react` -> `10 passed`
- `npm run lint` in `d:\V2\react` -> success, 0 warnings
- `npm run build` in `d:\V2\react` -> success, generated `index-CP2JpcU7.js` and `index-Bv8mfOz7.css`
- Remaining likely next steps:
- decide whether `base_prompt_review` should follow the same curator/review pattern or stay manual-only
- decide whether reusable experience should remain app-local in `agentworld_app` first or later sync outward to SDK / skill assets
- decide whether curator review should stay fully manual or later hand final synthesis to a dedicated optimizer/curator agent
## 2026-04-02 Addendum: Stage 5 Base Prompt Review Flow
- Stage 5 remains `in_progress`, but optimizer `base_prompt_review` proposals now land in a real curator review flow instead of stopping at a review hint.
- Completed in this slice:
- added `agentworld_app/src/agentworld_app/domain/base_prompt_review.py`
- added runtime-managed `base_prompt_supplement` support through `agentworld_app/src/agentworld_app/runtime/base_prompt_supplements.py`
- added `agentworld_app/src/agentworld_app/runtime/prompts/base_prompt_review_patch.md`
- `AgentEvaluationService.optimize_agent()` now stages pending `base_prompt_reviews` into agent metadata after the optimizer/executor pass
- added `AgentEvaluationService.review_base_prompt_proposal()` so curator decisions can approve/apply or reject a base-prompt proposal
- approving a proposal now updates both active `base_prompt_supplement` metadata and the matching `optimizer_report.layer_proposals[*]` execution state
- exposed `base_prompt_supplement` and `base_prompt_reviews` in snapshot payloads and added `POST /api/projects/{project_id}/agents/{agent_id}/base-prompt-proposals/{proposal_id}/review`
- extended Agent detail UI so pending base-prompt proposals can be reviewed and applied directly beside the effective prompt and other optimization layers
- Verified in this slice:
- `python -m pytest agentworld_app/tests -q` -> `56 passed`
- `npm run test -- src/components/ChannelDiscussion.rollback.test.tsx` in `d:\V2\react` -> `6 passed`
- `npm run test` in `d:\V2\react` -> `11 passed`
- `npm run lint` in `d:\V2\react` -> success
- `npm run build` in `d:\V2\react` -> success, generated `index-CvUepPW2.js`
- Remaining likely next steps:
- decide whether approved `base_prompt_supplement` content should stay app-local long-term or later sync back into prompt source / SDK / skill assets
- decide whether repeated prompt-family proposals need cooldown or dedupe against the same historical evaluation window after a supplement has already been applied
## 2026-04-02 Addendum: Channel Post + Public Materials Dual-Layer Workspace
- This implementation slice is now functionally landed on top of the existing workflow workspace rather than replacing it.
- Completed in this slice:
- added first-class `ChannelPost`, `PublicMaterial`, `PublicMaterialRevision`, and `MaterialImpactLink` domain support across models, storage, services, snapshot building, web API, and the React workspace
- split channel discussion into room-chain view plus post-specific chain view, keyed by `post_id`, so long proposal discussions no longer have to accumulate in the room main chain
- added the top-level `公共资料` view and the `频道讨论` post workspace in the React app
- reused the existing acceptance/reviewer flow for post review and publication, including automatic custom acceptance-item creation on review request
- added the missing objection-dismiss branch through `POST /api/projects/{project_id}/channel-posts/{post_id}/close`, so a disputed material can be restored to `active` when an objection concludes with no content change
- added dedicated backend regression coverage for post creation, independent post chains, review gating, publication, impact resolution, objection supersede flow, and objection close/restore flow
- added lightweight frontend regression coverage for post filtering/selection and public-material filter + source-jump + impact-resolution interactions
- Current follow-up posture:
- the dual-layer workspace should be treated as `v1 complete` for the scoped plan above
- the remaining likely follow-ups are UX depth rather than missing core structure:
- decide whether the new post workspace should absorb more of the older `ChannelDiscussion` power-user affordances over time
- decide whether public-material impact targets should gain richer object-detail jump surfaces for `canon`, `artifact`, and `chapter` beyond the current structured links
- decide whether objection close / restore should later gain a dedicated reviewer-driven path rather than staying a direct operator action

## 2026-04-02 Addendum: Chat History Rewind / Truncate
- Added a real chat-history rewind path instead of UI-only hiding.
- Completed in this slice:
- added `InfoManager.truncate_chain_after_packet(...)` so a chain can be truncated after a concrete `packet_id`
- added `POST /api/projects/{project_id}/chat-history/truncate`
- added `AgentWorldStudio.truncate_chat_history(...)` with validation that the selected packet must belong to the current room/post chain
- added UI actions in both `ChannelDiscussion` and `ChannelPostWorkspace` so users can click `回退到这里`
- Current behavior:
- keeps the selected message itself
- deletes later packets on that same active chain
- does not allow using a packet from another chain to truncate the current chain
- Remaining likely follow-ups:
- decide whether v2 should also support “从这里一起删除” (inclusive delete)
- decide whether older visible rollover/previous-chain messages should expose a different rewind affordance or stay current-chain-only

## 2026-04-03 Execution Track: Frontend State Management Convergence

### Objective
- Stabilize the `WorkDetail` frontend around two single-source state chains:
- "what the user is currently looking at"
- "what conversation chain the user is currently sending into"
- Stop layering more local compatibility patches on top of `WorkDetail`, `ChannelDiscussion`, and `ChannelPostWorkspace`.

### Status
- Track status: `in_progress`
- Execution mode: two implementation slices
- Checkpoint commit completed first as required:
- `0d40f7f chore: checkpoint before frontend state refactor`

### Slice 1: Unify `WorkDetail` view state and make URL query the source of truth
- [x] Add a single frontend `WorkDetailViewState` with:
- `tab`
- `roomStage`
- `postId`
- `chapterId`
- [x] Use URL query keys as the only runtime source of view state:
- `tab`
- `room`
- `post`
- `chapter`
- [x] Keep `sessionStorage` only as a one-time migration source when URL is empty, then stop writing back to storage.
- [x] Normalize invalid room/post/chapter selections against the latest snapshot and write normalized state back with `replace`.
- [x] Preserve inactive context memory when switching tabs instead of clearing unrelated ids.
- [x] Remove `mergeSnapshotPreservingViewedContext(...)` and stop re-injecting stale viewed context into new snapshots.
- [x] Introduce a frontend-only `SnapshotTarget` and make snapshot cache updates target-aware rather than always overwriting the currently visible cache.
- [x] Ensure auto-run/background refresh updates the matching cache entry only and never rewrites the current URL view.

### Slice 1 verification
- [x] Add `WorkDetail`-level tests for direct URL open, invalid query normalization, tab/room/post/chapter URL sync, and browser back/forward restoration.
- [x] Run focused frontend tests for the first slice.
- [x] Run `npm run build` after slice 1.
- [x] Commit slice 1 as:
- `refactor: unify work detail view state with url sync`

### Slice 2: Extract a shared conversation controller
- [x] Add `useConversationController` with the shared contract:
- `projectId`
- `roomStage`
- `postId`
- `chainId`
- `fetchLatestSnapshot`
- `onSnapshotChange`
- [x] Move shared message-send state into the controller:
- `draft`
- `isSending`
- `streamPreview`
- `send`
- `rollback`
- `regenerate`
- `quote`
- error recovery
- [x] Replace duplicated send/rollback/regenerate flow in both:
- `react/src/components/ChannelDiscussion.tsx`
- `react/src/components/ChannelPostWorkspace.tsx`
- [x] Standardize explicit conversation status:
- `idle`
- `sending`
- `streaming`
- `sync_failed_but_persisted`
- `failed_not_persisted`
- [x] Apply the unified draft-recovery rule:
- restore draft only when the message never persisted into snapshot
- keep draft cleared when snapshot already contains the persisted result
- [x] Split heavy derived/UI state out of `WorkDetail` into smaller selectors/helpers or local hooks where needed.

### Slice 2 verification
- [x] Keep rollback/regenerate scoped to the active chain only.
- [x] Verify both room-chain and post-chain send flows.
- [x] Verify persisted-but-stream-failed cases do not rehydrate the draft.
- [x] Run `npm test`.
- [x] Run `npm run build`.
- [x] Commit slice 2 as:
- `refactor: extract shared conversation controller`

### Guardrails
- Do not add Redux/Zustand in this track.
- Keep React Query as the server-state layer.
- Keep the current page structure and visual layout; this is a state-ownership refactor, not a UI redesign.
- Do not change backend snapshot API signatures in this track.

## 2026-04-07 Addendum: Runtime Skill Library And Controlled Skill Reading

### Status
- This slice is landed as a Stage 5 prompt/runtime-capability follow-up.
- Goal: make skill usage an explicit controlled knowledge surface instead of hidden prompt literals or open filesystem access.

### Completed
- Added SDK-level skill parsing and resource loading in `agentflow/skills.py`.
- Added builtin processor split between:
- `list_skills` for catalog/discovery
- `read_skill` for controlled content loading
- Extended `read_skill` so:
- `read_skill("skill_name")` reads `SKILL.md`
- `read_skill("skill_name/filename")` reads a top-level attachment file in that skill directory
- Updated `read_skill` schema description so agents can see currently readable skill names and descriptions directly from tool metadata.
- Adjusted `SkillPlugin` so it injects the selected skill's full raw text.
- Added `PromptPlugin` as an alias of `SkillPlugin` to reflect that this is effectively a prompt-injection layer.
- Added app runtime skill roots under `agentworld_app/src/agentworld_app/runtime/prompts/skills/`.
- Added initial runtime skills:
- `novel_channel_workflow`
- `script_to_novel_conversion`
- `chapter_quality_gate`
- Wired novel runtime agents so:
- owner agents get `read_skill` and `list_skills`
- specialist agents get `read_skill`
- novel-writing agents still do not get general file-read or code-execution permissions by default

### Verification
- `python -m pytest tests/test_sdk_features.py -q`
- `python -m pytest tests -q`
- `python -m pytest agentworld_app/tests/test_prompt_loader.py -q`
- `python -m pytest agentworld_app/tests/test_api.py -q`

### Next
- Decide whether app-level `list_skills` should stay runtime-library-only or later expose a broader global catalog for selected meta-agents.
- Localize any remaining frontend `read_skill` / `list_skills` descriptions if Agent Details polish remains in scope.
- Land this as a dedicated capability commit instead of mixing it with unrelated frontend changes.

## 2026-04-07 Addendum: Prompt Packs, Source Refs Protocol, And Tool Memory

### Status
- This slice is landed as a lightweight runtime behavior layer.
- Goal: add prompt-style reusable packs for direct injection, plus a minimal `REFS/TRACE` content protocol without introducing a heavy new persistence model.

### Completed
- Added app-level `prompt_pack` loading in `agentworld_app/src/agentworld_app/runtime/prompt_packs.py`.
- Added prompt-pack layer composition into `resolve_agent_prompt(...)`.
- Added default built-in prompt packs by agent role:
- all non-user-proxy novel agents get `source_refs_protocol`
- owner agents get `tool_memory/owner_workflow_tools`
- chapter writers get `tool_memory/chapter_writer_tools`
- acceptance reviewers get `tool_memory/acceptance_reviewer_tools`
- Added runtime prompt-pack files under `agentworld_app/src/agentworld_app/runtime/prompts/prompt_packs/`.
- Added a lightweight `REFS/TRACE` protocol helper in `agentflow/content_protocol.py`.
- Updated `agentflow/agent.py` message-building path so non-user history strips `TRACE` blocks while keeping `REFS`.
- Updated `agentworld_app/src/agentworld_app/web/snapshot_builder.py` so conversation, activity payloads, and stream preview hide `TRACE` while keeping `REFS`.
- Exposed active prompt-pack descriptors in snapshot agent profiles for later UI use.

### Verification
- `python -m py_compile agentflow/content_protocol.py agentflow/agent.py agentworld_app/src/agentworld_app/runtime/prompt_packs.py agentworld_app/src/agentworld_app/runtime/agents.py agentworld_app/src/agentworld_app/web/snapshot_builder.py`
- `python -m pytest tests -q`
- `python -m pytest agentworld_app/tests -q`

### Next
- Decide whether prompt packs should later get explicit CRUD/review APIs like experience packs.
- Decide whether optimizer should stay raw-text-on-raw-text for `REFS/TRACE`, or later add structured source extraction for repeated-failure clustering.
- If accepted, commit this slice independently after the earlier skill-library slice.
## 2026-04-07 Implementation Track: Content Network Frontend Explorer

### Objective
- Add a first real frontend browsing surface for the unified content network instead of only showing `document_id` hints in activity items.
- Keep this slice frontend-only: consume the existing snapshot payload and do not change backend snapshot contracts.
- Land a usable v1 that matches the current product direction:
- `entity_doc` as a structured browser by type and scope
- `state_doc` as a dedicated 状态台 with at least a first “切片视图”
- `production_doc` / `consensus_doc` as browsable document families, but not yet full graph / map / timeline UI

### Status
- Track status: `in_progress`
- Current phase: planning and implementation

### Slice 1: Add a top-level content-network workspace
- [ ] Add a new `content` tab to `WorkDetail` and URL/view-state support in `work-detail-view-state.ts`.
- [ ] Create a dedicated frontend component for the new content-network workspace.
- [ ] Keep the overall page layout stable; add the new view as another workspace panel rather than redesigning the whole screen.

### Slice 2: Deliver v1 content explorer behavior
- [ ] Build a family switch for:
- `entity_doc`
- `state_doc`
- `production_doc`
- `consensus_doc`
- [ ] For `entity_doc`, provide:
- type grouping
- search
- scope summary
- list -> detail browsing
- [ ] For `state_doc`, provide a dedicated 状态台 v1:
- chapter selector
- checkpoint selector
- entity-type tab or block-type grouping
- current slice detail panel
- [ ] For `production_doc` / `consensus_doc`, provide:
- type filtering
- list/detail browsing
- relation and scope summary
- [ ] Reuse existing snapshot data only:
- `content_documents`
- `content_blocks`
- `content_relations`
- `content_scope_index`

### Slice 3: Testing and verification
- [ ] Add focused component tests for the new content-network view.
- [ ] Extend `WorkDetail` tests so the new `content` tab participates in URL/view-state coverage.
- [ ] Run focused frontend tests.
- [ ] Run `npm run build`.

### Guardrails
- Do not change backend APIs or add new snapshot fields in this slice.
- Do not fold this work back into posts/materials/channel UX cleanup.
- Do not jump straight to graph / map / timeline rendering in v1.
- Prefer a clear browsing model first, then expand into richer visualization later.

### Completion Notes
- Landed a new top-level `content` workspace in `WorkDetail` and wired it into URL/view-state handling.
- Added `ContentNetworkView.tsx` as the first dedicated unified-content browser.
- Implemented first-pass browsing for:
- `entity_doc`
- `state_doc`
- `production_doc`
- `consensus_doc`
- Added focused frontend coverage for both the new component and the new `content` tab route.
- Verified with:
- `node .\node_modules\typescript\lib\tsc.js -p tsconfig.app.json --noEmit`
- `npm run test -- src\components\ContentNetworkView.test.tsx src\pages\WorkDetail.test.tsx`
- `npm run test`
- `npm run build`

## 2026-04-07 Addendum: Acceptance Review Trigger Loop

### Status
- This slice is landed as a Stage 4 workflow/review follow-up.
- Stage 4 remains `in_progress`.
- Current supported review modes are intentionally limited to:
- `per_item + manual`
- `per_item + auto`

### Completed
- Added runtime review-policy support through `agentworld_app/src/agentworld_app/domain/review_policy.py`.
- Added API endpoints:
- `POST /api/projects/{project_id}/acceptance-items/{item_id}/review-request`
- `POST /api/projects/{project_id}/review-policy`
- Exposed `workflow.review_policy` in snapshot payloads.
- Made `acceptance_reviewer_agent` visible in room-member and available-agent payloads so the reviewer can appear in channel member lists and mention suggestions.
- Allowed backend mention routing to resolve reviewer aliases:
- `@review`
- `@reviewer`
- `@复核`
- `@评审`
- Added manual review dispatch through `AgentWorldStudio.request_acceptance_review(...)`.
- Added automatic per-item review dispatch after owner result-save/regenerate when the trigger policy is `auto`.
- Added ChannelDiscussion UI for:
- review-policy switching between manual and auto
- manual `发起复核 / 重新复核` actions on acceptance items
- clearer composer copy that mentions reviewer support

### Verification
- `python -m pytest agentworld_app/tests -q` -> `118 passed`
- `npm run test` in `d:\V2\react` -> `57 passed`
- `npm run build` in `d:\V2\react` -> success, generated `index-CFMeNbZb.js` and `index-4Pau3Fky.css`

### Notes
- `per_room` review is still not implemented in this slice.
- Reviewer remains a separate agent. A passing review updates the latest result, but does not auto-complete the acceptance item.
- Manual mode now has two explicit trigger paths:
- channel UI buttons
- `@复核` / reviewer mention in the room chain
