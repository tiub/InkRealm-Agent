# 协作治理与阶段回退 - 进度日志

## 会话
- 日期：2026-04-01
- 模式：Implementation
- 当前目标：完成 owner 协作治理第一批能力，并为阶段打回设计准备下一轮实现

## 本轮完成

### 阶段 1：规划基线重建
- **状态：** complete
- 执行的操作：
- 读取 `planning-with-files-zh` 技能说明
- 读取现有 `task_plan.md / findings.md / progress.md`
- 运行 `session-catchup.py d:\V2`，确认没有额外待恢复上下文
- 判断现有规划文件仍停留在上一轮“多频道阶段验收清单”主任务，已不够覆盖本轮新目标
- 以“owner 权限分层 / 协作拉人 / 阶段打回 / 资源详情”重建规划基线
- 创建/修改的文件：
- `d:\V2\task_plan.md`
- `d:\V2\findings.md`
- `d:\V2\progress.md`

### 阶段 2：现状勘察
- **状态：** complete
- 执行的操作：
- 复查 owner prompt 与 `OWNER_TOOL_PERMISSIONS`
- 复查 `workspace_factory.py` 中 owner 真实可调用工具注册
- 复查 `EnsureSpecialistAgentProcessor / ReviewProjectAgentProcessor / OptimizeProjectAgentProcessor`
- 复查前端 Agent 详情页中“资料权限”当前仍为纯文本展示
- 复查 `active_room_stage` 当前维护逻辑，确认阶段回退尚未结构化实现
- 关键结论：
- owner 已有协作能力，但缺少强触发条件
- owner 的真实运行时工具集目前过宽
- 资料详情点击适合作为本轮可见优化先实现
- 阶段打回适合作为下一阶段主开发项

### 阶段 3：第一批实现
- **状态：** complete
- 实际落地内容：
- owner 工具权限分层
- owner prompt 协作触发强化
- Agent 资料权限结构化与可点击详情
- 执行的操作：
- 在 `agentworld_app/src/agentworld_app/runtime/agents.py` 中按 owner 角色拆分工具权限集合，并补充强制协作判断的 staffing prompt 规则
- 在 `agentworld_app/src/agentworld_app/runtime/workspace_factory.py` 中按 owner 权限集收窄真实运行时工具注册，避免“UI 收窄但 runtime 仍全开”
- 在 `react/src/lib/types.ts` 中把 `readable_resources / writable_resources` 升级为结构化资源对象
- 在 `react/src/components/ChannelDiscussion.tsx` 中把 Agent 资源权限改造成可点击资源卡，并接入 canon / artifacts / characters / foreshadows / history / workflow 详情面板
- 在 `agentworld_app/tests/test_api.py` 中新增权限结构与频道主工具差异测试

### 阶段 4：验证与收口
- **状态：** complete
- 执行的操作：
- 运行后端回归测试，确认 snapshot、stream 与权限改动未破坏主 API
- 运行前端生产构建，确认 Agent 详情页改动可以正常打包产出静态资源

## 测试结果
| 测试 | 输入 | 预期结果 | 实际结果 | 状态 |
|------|------|---------|---------|------|
| 规划文件读取 | `task_plan.md / findings.md / progress.md` | 能找到并读取当前规划文件 | 已读取 | 通过 |
| 会话恢复检查 | `session-catchup.py d:\V2` | 无额外待恢复上下文 | 无输出，视为正常 | 通过 |
| API 回归测试 | `python -m pytest d:\V2\agentworld_app\tests\test_api.py -q` | 第一批实现相关接口与快照通过回归验证 | `19 passed` | 通过 |
| 前端构建验证 | `npm run build` | Agent 详情资源卡与新类型可正常构建 | 构建成功，生成 `index-CZBYpJuw.js` | 通过 |

## 错误日志
| 时间 | 错误 | 尝试次数 | 解决方案 |
|------|------|---------|---------|
| 2026-04-01 | 旧规划文件覆盖的是上一轮主任务，已不适合当前讨论 | 1 | 直接重建本轮规划基线 |
| 2026-04-01 | 终端查看旧中文规划文件时出现乱码观感 | 1 | 用本轮新文档统一重写 |

## 下一步要做
1. 进入阶段 4，设计并实现“下游发现问题后结构化打回上游频道”的返工状态流。
2. 为阶段打回定义阻塞级别、来源链路、目标验收项与恢复推进规则。
3. 继续补自动化测试，覆盖前端资源点击交互与阶段打回状态流。
4. 视效果决定是否进入下一轮 prompt 优化闭环，把 owner 的协作行为信号沉淀到 agent review / optimize 流程里。

## 五问重启检查
| 问题 | 答案 |
|------|------|
| 我在哪里？ | 阶段 3 已完成，准备进入阶段 4：阶段打回与返工闭环 |
| 我要去哪里？ | 让后续频道能结构化打回上游频道，并把返工与推进阻塞规则正式落地 |
| 目标是什么？ | 在已完成 owner 协作治理第一批能力的基础上，补齐跨阶段返工与恢复推进机制 |
| 我学到了什么？ | 先收窄边界和增强可见性后，owner 才更容易真的做协作治理；阶段打回会是下一轮的核心状态机工作 |
| 我做了什么？ | 已完成 owner 权限分层、协作触发 prompt 强化、资源详情点击，以及对应测试与构建验证 |

## 2026-04-01 Maintenance Track: Repo Baseline and Service Modularization

### Completed
- Initialized a local git repository for `d:\V2` and created the baseline commit `c41e3ec chore: initialize monorepo baseline`
- Added [`d:\V2\.gitignore`](d:/V2/.gitignore) for local runtime data, caches, and frontend dependencies
- Added [`d:\V2\docs\repository-boundaries.md`](d:/V2/docs/repository-boundaries.md) to document the current monorepo boundary decision
- Extracted the first service modularization slice into [`d:\V2\agentworld_app\src\agentworld_app\domain\content_services.py`](d:/V2/agentworld_app/src/agentworld_app/domain/content_services.py), [`d:\V2\agentworld_app\src\agentworld_app\domain\agent_services.py`](d:/V2/agentworld_app/src/agentworld_app/domain/agent_services.py), and [`d:\V2\agentworld_app\src\agentworld_app\domain\room_services.py`](d:/V2/agentworld_app/src/agentworld_app/domain/room_services.py)
- Updated [`d:\V2\agentworld_app\src\agentworld_app\app.py`](d:/V2/agentworld_app/src/agentworld_app/app.py) to assemble runtime services from the new focused modules
- Kept [`d:\V2\agentworld_app\src\agentworld_app\domain\services.py`](d:/V2/agentworld_app/src/agentworld_app/domain/services.py) as the compatibility surface for existing imports while the new modules take over active construction paths

### Verification
- `python -m pytest d:\V2\agentworld_app\tests\test_api.py -q` -> `19 passed`
- `python -m pytest d:\V2\agentworld_app\tests -q` -> `24 passed`

### Next
- Slim [`d:\V2\agentworld_app\src\agentworld_app\domain\services.py`](d:/V2/agentworld_app/src/agentworld_app/domain/services.py) further by relocating the remaining checklist/container logic into focused modules or a smaller facade
- Choose the next large-file slice after this baseline, most likely [`d:\V2\agentworld_app\src\agentworld_app\web\studio.py`](d:/V2/agentworld_app/src/agentworld_app/web/studio.py) or [`d:\V2\agentworld_app\src\agentworld_app\storage\repositories.py`](d:/V2/agentworld_app/src/agentworld_app/storage/repositories.py)

## 2026-04-01 Implementation Track: Streaming UX Fix and Service Facade Cleanup

### Completed
- Fixed streaming preview rendering so in-progress content is sanitized before display instead of showing raw internal tool traces or context wrappers
- Added `updated_at` metadata to streaming preview items in [`d:\V2\agentworld_app\src\agentworld_app\web\snapshot_builder.py`](d:/V2/agentworld_app/src/agentworld_app/web/snapshot_builder.py)
- Updated [`d:\V2\react\src\components\ChannelDiscussion.tsx`](d:/V2/react/src/components/ChannelDiscussion.tsx) to hide stale stream placeholders once the corresponding assistant reply is already present in conversation
- Extended [`d:\V2\react\src\lib\types.ts`](d:/V2/react/src/lib/types.ts) so stream preview items can carry completion-aware metadata
- Extracted acceptance checklist logic into [`d:\V2\agentworld_app\src\agentworld_app\domain\acceptance_services.py`](d:/V2/agentworld_app/src/agentworld_app/domain/acceptance_services.py)
- Extracted the orchestration container into [`d:\V2\agentworld_app\src\agentworld_app\domain\service_container.py`](d:/V2/agentworld_app/src/agentworld_app/domain/service_container.py)
- Reduced [`d:\V2\agentworld_app\src\agentworld_app\domain\services.py`](d:/V2/agentworld_app/src/agentworld_app/domain/services.py) to a lightweight compatibility facade

### Verification
- `python -m pytest d:\V2\agentworld_app\tests\test_api.py -q` -> `19 passed`
- `python -m pytest d:\V2\agentworld_app\tests -q` -> `24 passed`
- `npm run build` -> success, generated `index-DRBBL851.js`

### Notes
- The frontend production bundle was rebuilt, so the previous hashed asset `index-CZBYpJuw.js` was replaced by `index-DRBBL851.js`
- Prompt externalization from `runtime/agents.py` is still a good next slice, but it was not included in this implementation batch

## 2026-04-01 Prompt Externalization Follow-up
- Completed the runtime prompt migration in `agentworld_app/src/agentworld_app/runtime/agents.py`.
- Wired `.env` support for `AGENTWORLD_PROMPT_DIR` through `resolve_agent_runtime_config()`.
- Added regression tests in `agentworld_app/tests/test_prompt_loader.py`.
- Verification: `python -m pytest d:\V2\agentworld_app\tests -q` -> `26 passed`.

## 2026-04-01 Mention Routing And Invite Idempotency Fix
- Fixed channel mention routing so user messages can target room members even when `@agent_name` appears mid-sentence, while preserving the original visible message in conversation.
- Added owner-to-member relay for leading `@agent_name` assistant replies, so owner delegation messages can continue to the mentioned room member automatically.
- Made room invites idempotent and surfaced `invited/already_member` flags to avoid fake duplicate-success behavior.
- Updated activity summaries so repeated invites are shown as already-in-room instead of successful new invites.
- Verification: `python -m pytest d:\V2\agentworld_app\tests -q` -> `29 passed`.

## 2026-04-01 Mention Suggestions And Chinese Mentions
- Added composer mention suggestions for current room members; typing `@` now opens a selectable list in the channel composer.
- Mention insertion now prefers Chinese display labels, so users can directly send mentions like `@????` instead of only English agent ids.
- Extended backend mention resolution to support Chinese display labels while keeping English agent-name mentions working.
- Updated snapshot available mention text to prefer display-name mentions.
- Verification: `python -m pytest d:\V2\agentworld_app\tests -q` -> `31 passed`; `npm run build` -> success.

## 2026-04-01 Auto-Run Viewed Room Lock Fix
- Fixed auto-run polling so manually viewing another room is no longer overwritten by the running job snapshot in `react/src/pages/WorkDetail.tsx`.
- Added optional `room_stage` support to the project snapshot API and frontend snapshot fetch helper for read-only room previews.
- Made `GET /api/projects/{project_id}?room_stage=...` read-only for `active_room_stage`, so previewing another room does not mutate persisted channel selection.
- Added regression coverage in `agentworld_app/tests/test_api.py` for the read-only room snapshot behavior.
- Verification: `python -m pytest d:\V2\agentworld_app\tests\test_api.py -q` -> `25 passed`; `python -m pytest d:\V2\agentworld_app\tests -q` -> `32 passed`; `npm run build` -> success.

## 2026-04-01 Uncommitted Progress: Relay Robustness, Snapshot Cleanup, And Job Heartbeats

### Completed
- Tightened snapshot visibility rules in `agentworld_app/src/agentworld_app/app.py` and `agentworld_app/src/agentworld_app/web/snapshot_builder.py` so `hidden_from_snapshot` packets are only shown to the intended processor path, and internal `[Rollover] Continue on chain ...` handoff text no longer leaks into visible conversation.
- Updated `agentworld_app/src/agentworld_app/web/studio.py` so owner relay can continue after `ensure_specialist_agent` creates a new specialist during the same request by refreshing the runtime session when the target processor was not present in the older session.
- Added lightweight background-job heartbeats for chat and auto-run workers in `agentworld_app/src/agentworld_app/web/studio.py`, reducing the chance that long-running jobs appear stalled in the UI while work is still in progress.
- Reordered shared processor registration in `agentworld_app/src/agentworld_app/runtime/workspace_factory.py` so callback wrapping happens before persistence, avoiding duplicate tool-response packets in workspace history and activity feeds.
- Added regression coverage in `agentworld_app/tests/test_api.py` for same-request specialist relay, rollover handoff invisibility, and duplicate tool-response prevention.
- Updated `react/src/components/ChannelDiscussion.tsx` to split `<think>...</think>` / `[reasoning]...[/reasoning]` segments into collapsible thinking cards instead of rendering them as a single flat message block.
- Rebuilt the frontend bundle and refreshed `agentworld_app/src/agentworld_app/web/static/index.html` to point at the new generated assets.

### Verification
- `python -m pytest d:\V2\agentworld_app\tests\test_api.py -q` -> `28 passed`
- `npm run build` -> success; generated `index-BjpTlU5v.js` and `index-DJ3J-gJ0.css`

### Notes
- This batch improves relay / rollover robustness and UI clarity, but it does not yet implement the structured rollback entity, blocking levels, or upstream re-open flow defined in 阶段 4.
- 阶段 4 should therefore be treated as `in_progress` rather than complete: groundwork is moving forward, but the formal “阶段打回” model is still missing.

### Next
- Decide whether to continue directly into the structured rollback record and recovery flow, or first land this robustness batch as a separate checkpoint commit.
- When resuming 阶段 4, anchor the next code slice around a first-class rollback request model instead of extending rollover-only behavior further.

## 2026-04-01 Stage 4 Slice: Structured Rollback Requests

### Completed
- Added a first-class `rollback_requests` persistence model through `agentworld_app/src/agentworld_app/domain/models.py`, `agentworld_app/src/agentworld_app/storage/db.py`, and `agentworld_app/src/agentworld_app/storage/repositories.py`.
- Added `RollbackRequestService` in `agentworld_app/src/agentworld_app/domain/rollback_services.py` and wired it into `ServiceContainer` / backend bootstrap so rollback state participates in workflow focus decisions.
- Implemented API schemas and endpoints in `agentworld_app/src/agentworld_app/web/schemas.py` and `agentworld_app/src/agentworld_app/web/api.py` for creating, listing, and resolving rollback requests.
- Updated `agentworld_app/src/agentworld_app/web/studio.py` so hard rollback requests immediately refocus the project on the upstream target room, block downstream room activation, and keep stage-advance decisions pinned to the rollback focus while blockers remain open.
- Added rollback-aware snapshot data in `agentworld_app/src/agentworld_app/web/snapshot_builder.py`, including `rollback_requests`, `rollback_summary`, and workflow-level rollback blocking hints.
- Extended `agentworld_app/src/agentworld_app/domain/acceptance_services.py` so rollback creation auto-generates an upstream acceptance item with `source_type=\"rollback\"`; resolving the rollback auto-archives that generated item when it was created by the rollback flow itself.
- Added end-to-end API coverage in `agentworld_app/tests/test_api.py` for creating hard rollback requests, upstream focus enforcement, downstream activation blocking, and rollback resolution recovery.

### Verification
- `python -m pytest d:\V2\agentworld_app\tests\test_api.py -q` -> `30 passed`
- `python -m pytest d:\V2\agentworld_app\tests -q` -> `37 passed`
- `npm run build` -> success; generated `index-BjpTlU5v.js` and `index-DJ3J-gJ0.css`

### Notes
- This slice intentionally stops short of reviewer-driven automatic recovery. Resolution is explicit through the rollback API, and only auto-generated rollback acceptance items are archived automatically on resolve.
- The remaining stage-4 gap is the tighter coupling between upstream reviewer pass/fail signals and downstream resume rules, plus richer rollback presentation in the frontend.

### Next
- Connect rollback resolution more tightly to acceptance reviewer results so “upstream fixed and reviewer passed” can close the loop without a separate manual resolve step.
- Decide whether rollback requests should also be created from runtime tools / agent actions, instead of only through the web API surface.

## 2026-04-01 Stage 4 Follow-up: Auto-Resolve On Rollback Item Completion

### Completed
- Extended `agentworld_app/src/agentworld_app/domain/rollback_services.py` so an open rollback request can be resolved automatically when its generated upstream rollback acceptance item is completed.
- Added `list_open_by_target_acceptance_item()` to `agentworld_app/src/agentworld_app/storage/repositories.py` so the auto-resolve hook can map a completed rollback item back to its open rollback request cheaply and explicitly.
- Updated `agentworld_app/src/agentworld_app/runtime/product_processors.py` so `complete_acceptance_item` now resolves the linked rollback automatically and returns an `active_room_stage` hint when focus should return downstream.
- Updated `agentworld_app/src/agentworld_app/web/studio.py` to honor processor-level `active_room_stage` overrides, so the snapshot returned by the same chat request already shows the downstream room after the upstream rollback item is completed.
- Added a regression test in `agentworld_app/tests/test_api.py` that simulates owner tool-calling completion of a rollback-generated acceptance item and verifies rollback auto-resolution plus downstream focus recovery.

### Verification
- `python -m pytest d:\V2\agentworld_app\tests\test_api.py -q` -> `31 passed`
- `python -m pytest d:\V2\agentworld_app\tests -q` -> `38 passed`

### Notes
- This closes the first practical “review passed -> owner completes item -> rollback auto-resolves -> focus returns downstream” loop.
- The remaining open design choice is whether rollback creation and resolution should also be surfaced as first-class runtime tools, instead of staying primarily on the web/API side.
## 2026-04-01 Stage 4 Follow-up: Runtime Rollback Tools

### Completed
- Extended `agentworld_app/src/agentworld_app/runtime/agents.py` so owner runtime permissions now include `create_rollback_request` and `resolve_rollback_request`.
- Added `CreateRollbackRequestProcessor` and `ResolveRollbackRequestProcessor` in `agentworld_app/src/agentworld_app/runtime/product_processors.py`.
- Wired the new rollback processors into `agentworld_app/src/agentworld_app/runtime/workspace_factory.py` shared processor registration and owner call-target registration.
- Added activity summaries for rollback tool responses in `agentworld_app/src/agentworld_app/web/snapshot_builder.py`.
- Added chat-flow regression coverage in `agentworld_app/tests/test_api.py` for:
- owner creates a hard rollback request via runtime tool call
- owner resolves a rollback request via runtime tool call
- Cleaned the new rollback tool schema text in `agentworld_app/src/agentworld_app/runtime/product_processors.py` to keep it ASCII-safe.

### Verification
- `python -m pytest d:\V2\agentworld_app\tests\test_api.py -k "rollback" -q` -> `5 passed`
- `python -m pytest d:\V2\agentworld_app\tests\test_api.py -q` -> `33 passed`
- `python -m pytest d:\V2\agentworld_app\tests -q` -> `40 passed`

### Notes
- The new runtime-tool flow is working end to end through real owner chat requests, not just direct API endpoints.
- The current tool-call path does not appear to auto-propagate `acceptance_item_id` metadata into tool packets reliably, so the regression test uses the id exposed in the owner context and passes it explicitly in the tool call.
- That metadata propagation gap is now a clear follow-up item rather than an unknown.
## 2026-04-01 Follow-up: Tool Metadata Propagation Fix

### Completed
- Updated `agentflow/agent.py` so tool-call packets inherit upstream request metadata before tool-specific metadata is added.
- Restored the intended default-context path for acceptance-linked tools in real agent chat flows.
- Simplified the rollback creation chat-flow regression in `agentworld_app/tests/test_api.py` so the owner no longer needs to pass `source_acceptance_item_id` explicitly in the scripted tool call.
- Added a low-level regression test in `tests/test_tool_call_flow.py` to verify tool-call packets preserve request metadata such as `acceptance_item_id` and `room_stage`.

### Verification
- `python -m pytest tests/test_tool_call_flow.py -q` -> `17 passed`
- `python -m pytest tests -q` -> `28 passed`
- `python -m pytest d:\V2\agentworld_app\tests\test_api.py -k "rollback" -q` -> `5 passed`

## 2026-04-08 Implementation Track: Room-Level Review Policy

### Completed
- Added real `per_room` review-policy behavior across backend workflow, reviewer tooling, API, snapshot payloads, and frontend checklist UI.
- Added room-stage review request endpoint and reviewer tool wiring for `review_room_stage`.
- Updated `ChannelDiscussion` so checklist items no longer foreground per-item review buttons when the room is using `per_room`.
- Added backend regression coverage for:
- review-policy update accepting `per_room`
- room-stage review request flow
- completion without item-level review under `per_room`
- stage advance consuming room-level review instead of owner-provided quality
- Added frontend regression coverage for:
- switching review policy to `per_room`
- requesting room-stage review from the checklist panel

### Verification
- `node .\\node_modules\\typescript\\lib\\tsc.js -p d:\\V2\\react\\tsconfig.app.json --noEmit` -> success
- `python -m pytest d:\\V2\\agentworld_app\\tests\\test_api.py` -> `93 passed`
- `npm.cmd run test -- --run src/components/ChannelDiscussion.rollback.test.tsx` -> `22 passed`
- `npm.cmd run test` -> `59 passed`
- `npm.cmd run build` -> success, generated `agentworld_app/src/agentworld_app/web/static/assets/index-B03eZdlT.js`

### Notes
- The main bug fixed in this slice was not just missing UI wiring.
- The deeper issue was that room-review freshness originally depended on timestamp changes and that `per_room` was still reopening a system `quality` acceptance item, which made room review impossible to keep current.

## 2026-04-07 Implementation Track: AgentFlow SDK Skill Support

### Completed

## 2026-04-08 Implementation Track: Live Browser Validation For Send/Regenerate/Tool Calls

### Completed
- 复用并核对了最近一轮真实浏览器验证工程目录：`d:\V2\tmp\browser-validation\20260408-live`
- 核对了真实运行服务：`http://127.0.0.1:8011`
- 复核了最近一轮用于页面验证的浏览器会话：`codex-validation-20260408`
- 复核了最近一轮测试项目：`project-f2cae52fa4b2`
- 核对并确认以下真实页面链路已被实际操作验证：
- 普通发送正常
- 回车发送正常
- 重新生成会弹确认框，确认后不再长期卡在“回复中”
- 强制工具调用会真实落 `call/response` 包，并在活动区看到完成记录
- assistant 会在工具调用后正常总结回复，而不是只保留用户消息

### Verification
- `python -m pytest tests -q` -> `33 passed`
- `python -m pytest agentworld_app/tests -q` -> `132 passed`
- `npm run test` in `d:\V2\react` -> `62 passed`
- `npm run build` in `d:\V2\react` -> success

### Evidence
- 关键截图位于 `d:\V2\tmp\browser-validation\20260408-live\`
- 重点证据包括：
- `screenshot-1775626419518.png`
- `screenshot-1775626529817.png`
- `screenshot-1775626595422.png`
- `screenshot-1775626679712.png`

### Current Position
- 当前这批“发送 / 重新生成 / 工具调用”修复已进入提交前收口阶段。
- 剩余工作不应再理解为“主要还在找根因”，而是：
- 补齐文档记录
- 复跑必要校验
- 整理并提交当前跟踪改动

## 2026-04-08 Follow-up: Project Entry And URL Sync Closure

### Completed
- 在真实浏览器里额外发现并确认了入口问题：
- 创建作品后虽然能进入工作台，但 URL 一度丢失 `project` 参数
- 这会让地址栏和当前实际页面状态不一致，也会放大刷新回退类问题
- 更新 `react/src/pages/Index.tsx`：
- 创建、选择、返回、删除当前项目时，统一通过 React Router 更新 `project` 查询参数
- 不再依赖 `window.history` 和 `WorkDetail` 的 Router 状态各自写 URL
- 保留创建后对 `projects` 列表的即时回填，避免刚创建项目时被旧列表清掉
- 新增 `react/src/pages/Index.test.tsx`，覆盖“创建后立即进入工作台”的入口竞态

### Browser Verification
- 使用 `agent-browser` 新开会话复测创建入口
- 通过页面 DOM 提交创建后，真实页面进入工作台，标题正确，URL 现为：
- `http://127.0.0.1:8011/?project=project-b4d1804af8fb&tab=channels&room=stage1_world`
- 关键截图：
- `d:\V2\tmp\browser-validation\20260408-live\screenshot-1775628384606.png`
- 备注：
- `agent-browser` 直接点作品卡的 accessibility ref 仍不稳定
- 但页面 DOM 直接触发同一卡片点击后，项目进入与 URL 同步都正常，说明产品逻辑已通

### Verification
- `npm run test -- src/pages/Index.test.tsx src/lib/api.test.ts` -> `3 passed`
- `npm run test` in `d:\V2\react` -> `63 passed`
- `npm run build` in `d:\V2\react` -> success, generated `index-cduE-_Aw.js`
- Added `agentflow/skills.py` as the shared Codex-style skill parsing layer.
- Added `agentflow/plugins/skill_plugin.py` as an agent-level skill context plugin.
- Updated `agentflow/agent.py` so plugins can inject per-turn system messages and so skill plugins round-trip through `AgentSpec`.
- Updated `agentflow/builtin_processors.py` so `SkillCatalogProcessor` and `SkillReadProcessor` now reuse the shared skill parser and return structured skill data.
- Exported `SkillPlugin`, `SkillSpec`, and skill helpers from `agentflow/__init__.py` and `agentflow/plugins/__init__.py`.
- Declared `PyYAML>=6.0` in `pyproject.toml`.
- Extended `tests/test_sdk_features.py` to cover skill parsing, structured builtin outputs, plugin prompt injection, and spec round-trip.
- Updated `README.md` and `docs/API.md` with the new skill support surface.

### Verification
- `python -m py_compile agentflow\skills.py agentflow\plugins\skill_plugin.py agentflow\agent.py agentflow\builtin_processors.py agentflow\__init__.py`
- `python -m pytest tests\test_sdk_features.py -q` -> `7 passed`
- `python -m pytest tests\test_tool_call_flow.py -q` -> `17 passed`

### Next
- Run the full `python -m pytest tests -q` suite to confirm there is no regression across the broader SDK surface.
- After the SDK layer is stable, decide how upper application layers should declare default skills and project-specific skill roots.
- `python -m pytest d:\V2\agentworld_app\tests\test_api.py -q` -> `33 passed`
- `python -m pytest d:\V2\agentworld_app\tests -q` -> `40 passed`

### Notes
- This follow-up closes the metadata gap discovered while testing rollback runtime tools.
- The fix lives in the shared `agentflow` layer, so it should benefit other context-sensitive tools beyond rollback handling.
## 2026-04-01 Stage 4 Follow-up: Frontend Rollback Visibility

### Completed
- Extended `react/src/lib/types.ts` with `RollbackRequest` / `RollbackSummary`, added rollback fields to `ProjectSnapshot`, and updated `AcceptanceItem.source_type` to include `rollback`.
- Updated `react/src/components/ChannelDiscussion.tsx` so the UI now shows:
- rollback summary cards in the main channel header
- rollback status badges in the room list
- rollback status in the right-side channel details panel
- quick actions to open linked source/target acceptance items and jump to the repair discussion
- Added rollback-related activity keywords so rollback tool responses are surfaced in the visible activity/feed stream.
- Updated acceptance source labels so rollback-generated checklist items are rendered as `回退项` rather than generic custom items.

### Verification
- `npm run build` in `d:\V2\react` -> success
- Generated frontend assets:
- `agentworld_app/src/agentworld_app/web/static/assets/index-CWmeJyFJ.js`
- `agentworld_app/src/agentworld_app/web/static/assets/index-CzpaB-M9.css`

### Notes
- This slice keeps the prompt side untouched, so phase 5 prompt optimization still remains the right place for owner-guidance improvements.
- The current UI focuses on open rollback requests and immediate recovery actions; it does not yet provide a dedicated resolved-history view.
## 2026-04-01 Stage 4 Follow-up: Rollback Detail Dialog And Resolved History

### Completed
- Finished the pending `DetailItem.kind === "rollback"` UI branch in `react/src/components/ChannelDiscussion.tsx`, so rollback requests now open in their own detail dialog instead of falling through the artifact/canon renderer.
- Added rollback detail panels for source room, target repair room, reason, expected fix, resolution note, timestamps, and linked source/target acceptance items.
- Added direct actions from the rollback detail dialog to jump to the repair room, return to the source room, open the linked acceptance item, or jump straight back into the linked discussion.
- Surfaced recent resolved rollback requests alongside the existing open rollback cards, so completed repair loops remain visible and inspectable.
- Rebuilt the frontend bundle and refreshed the static web assets consumed by the backend app.

### Verification
- `npm run build` in `d:\V2\react` -> success
- Generated frontend assets:
- `agentworld_app/src/agentworld_app/web/static/assets/index-BUO4yt7-.js`

## 2026-04-01 Stage 5 Slice: Independent Optimizer Layer

### Completed
- Added `agentworld_app/src/agentworld_app/domain/agent_optimizer.py` as a dedicated optimizer layer instead of keeping all synthesis logic inside `optimize_agent()`.
- The optimizer now aggregates a recent evaluation window, filters repeated low-score issue families, and reads the current effective prompt before deciding what should be promoted into the prompt patch.
- Repeated issue families now route into three output tracks:
- `agent` recommendations for prompt-level behavior changes
- `code` recommendations for product/runtime changes
- `human` recommendations for manual prompt, knowledge, or workflow intervention
- Added `agentworld_app/src/agentworld_app/runtime/optimizer_reports.py` plus new metadata fields so optimizer reports are stored separately from the prompt patch itself.
- Updated `agentworld_app/src/agentworld_app/runtime/prompts/project_prompt_patch.md` so the patch renders compact active rules instead of raw review prose.
- Exposed `optimizer_report`, `optimizer_report_source`, and `optimizer_report_updated_at` in snapshot payloads and surfaced them in `react/src/components/ChannelDiscussion.tsx`.
- Extended regression coverage in:
- `agentworld_app/tests/test_agent_optimization.py`
- `agentworld_app/tests/test_api.py`
- `react/src/components/ChannelDiscussion.rollback.test.tsx`

### Verification
- `python -m pytest d:\V2\agentworld_app\tests\test_agent_optimization.py -q` -> `1 passed`
- `python -m pytest d:\V2\agentworld_app\tests\test_api.py -k "prompt_patch and governance" -q` -> `1 passed`
- `python -m pytest d:\V2\agentworld_app\tests -q` -> `47 passed`
- `python -m pytest d:\V2\tests -q` -> `28 passed`
- `npm run test` in `d:\V2\react` -> `8 passed`
- `npm run lint` in `d:\V2\react` -> success
- `npm run build` in `d:\V2\react` -> success; generated `index-BLeUhx64.js` and updated `index.html`

### Notes
- This slice intentionally keeps the new optimizer layer rule-based so we can first stabilize the data contract and visibility before deciding whether to let a real optimizer agent or LLM own the final synthesis.
- Prompt changes are now narrower: repeated low-score issue families are promoted into prompt rules, while `code` and `human` suggestions stay in the optimizer report instead of being stuffed into the prompt patch.
- `agentworld_app/src/agentworld_app/web/static/assets/index-BmNmpJvM.css`

### Notes
- This closes the main UI gap from the previous rollback visibility slice: rollback requests are now first-class detail records, not just summary cards.
- Stage 4 still remains `in_progress` overall because the broader plan still tracks remaining workflow/testing follow-up beyond this UI pass.
- Phase 5 prompt optimization remains intentionally untouched in this batch, matching the current plan ordering.
## 2026-04-01 Stage 6 Follow-up: Frontend Rollback Helper Tests

### Completed
- Added a minimal frontend test entrypoint in `react/package.json` with `vitest run`.
- Installed the smallest new dev dependency set needed for this track: `vitest` plus `jsdom`.
- Extracted rollback presentation helpers from `react/src/components/ChannelDiscussion.tsx` into `react/src/lib/rollback-ui.ts`.
- Added `react/src/lib/rollback-ui.test.ts` to cover rollback ordering, room-badge priority, route labels, relation labels, severity labels, and status labels.
- Updated `react/src/components/ChannelDiscussion.tsx` to consume the shared helper module so the tested logic is the same logic used by the UI.

### Verification
- `npm run test` in `d:\V2\react` -> `5 passed`
- `npm run build` in `d:\V2\react` -> success
- `npm run lint` in `d:\V2\react` -> 0 errors, 15 warnings
- Current frontend assets after this rebuild:
- `agentworld_app/src/agentworld_app/web/static/assets/index-Dy6S5cs_.js`
- `agentworld_app/src/agentworld_app/web/static/assets/index-BmNmpJvM.css`

### Notes
- The lint warnings are pre-existing style/maintenance warnings, mainly `react-hooks/exhaustive-deps` suggestions in `ChannelDiscussion.tsx` and `react-refresh/only-export-components` warnings in shared UI primitive files.
- This gives Stage 6 a real frontend regression foothold without introducing the heavier setup cost of full component-render tests yet.
## 2026-04-01 Stage 6 Follow-up: Frontend Rollback Interaction Tests

### Completed
- Added rendered rollback interaction coverage in `react/src/components/ChannelDiscussion.rollback.test.tsx`.
- Added `react/src/test/setup.ts` for shared jsdom polyfills and automatic cleanup between tests.
- Installed `@testing-library/react` and `@testing-library/user-event` so the rollback UI can be exercised through real button clicks instead of helper-only assertions.
- Covered two key user-facing flows:
- opening rollback detail from an active rollback card and jumping into the repair room
- opening rollback detail from resolved-history fallback cards when no open rollback remains

### Verification
- `npm run test` in `d:\V2\react` -> `7 passed`
- `npm run build` in `d:\V2\react` -> success
- `npm run lint` in `d:\V2\react` -> 0 errors, 15 warnings

### Notes
- The current warnings still come from the previously identified hook-dependency and fast-refresh rules, not from the new tests.
- This moves Stage 6 beyond helper-level regression coverage into actual rendered rollback interaction coverage.
## 2026-04-01 Maintenance Follow-up: ChannelDiscussion Lint And Dialog Cleanup

### Completed
- Replaced the unstable fallback literals in `react/src/components/ChannelDiscussion.tsx` with shared empty constants for acceptance-room maps, rollback request arrays, and room acceptance lists.
- Added hidden `DialogDescription` text to the ChannelDiscussion dialogs so the rendered rollback interaction tests no longer trigger Radix accessibility warnings for missing descriptions.
- Rebuilt the frontend bundle after the cleanup pass.

### Verification
- `npm run test` in `d:\V2\react` -> `7 passed`
- `npm run build` in `d:\V2\react` -> success
- `npm run lint` in `d:\V2\react` -> 0 errors, 6 warnings
- Current frontend assets after this rebuild:
- `agentworld_app/src/agentworld_app/web/static/assets/index-DQV_mmFe.js`
- `agentworld_app/src/agentworld_app/web/static/assets/index-BmNmpJvM.css`

### Notes
- The 9 `ChannelDiscussion.tsx` hook-dependency warnings are now gone.
- The remaining 6 warnings are all `react-refresh/only-export-components` warnings in shared UI primitive files, so the next cleanup slice can be much narrower and more mechanical.
## 2026-04-01 Maintenance Follow-up: UI Primitive Warning Cleanup

### Completed
- Finished the previously pending `react-refresh/only-export-components` cleanup slice in shared UI primitive files.
- Extracted `buttonVariants` and `toggleVariants` into standalone files under `react/src/components/ui/`.
- Fixed the remaining broken imports in `react/src/components/ui/pagination.tsx` and `react/src/components/ui/toggle-group.tsx`.
- Removed the remaining non-component exports that were only there to support the warning cleanup pass.
- Ignored and removed local `tmp-test-data/` and `tmp-test-data2/` directories after confirming they were temporary local test data.

### Verification
- `npm run lint` in `d:\V2\react` -> success, 0 warnings
- `node ./node_modules/typescript/lib/tsc.js -p tsconfig.app.json --noEmit` in `d:\V2\react` -> success
- `npm run build` in `d:\V2\react` -> success
- Commit checkpoint: `87c807d fix: finish ui refresh cleanup`

### Notes
- This closes the warning-cleanup follow-up that earlier progress entries still described as pending.
- The remaining frontend note after this slice is the existing Vite large-chunk warning, not lint debt.
## 2026-04-01 Prompt Externalization Follow-up: Managed Specialist Presets

### Completed
- Moved the managed preset specialist prompts out of `agentworld_app/src/agentworld_app/domain/presets.py`.
- Added prompt files under `agentworld_app/src/agentworld_app/runtime/prompts/specialists/` for:
- `historical_consultant`
- `faction_designer`
- `location_designer`
- `character_strategist`
- Updated `agentworld_app/src/agentworld_app/domain/agent_services.py` so managed specialist creation now loads prompt text from prompt files instead of Python string literals.
- Updated `agentworld_app/src/agentworld_app/runtime/prompt_loader.py` so `AGENTWORLD_PROMPT_DIR` can partially override prompts while missing files still fall back to the builtin prompt directory.
- Added `agentworld_app/src/agentworld_app/runtime/prompts/README.md` to make the prompt file inventory and override rules discoverable in the repo.

### Verification
- `python -m pytest agentworld_app/tests/test_prompt_loader.py -q` -> `4 passed`
- `python -m pytest agentworld_app/tests/test_backend_mvp.py -q` -> `2 passed`
- `npm run lint` in `d:\V2\react` -> success

### Notes
- The earlier “prompt externalization” work already covered builtin runtime agents; this slice closes the remaining gap for managed preset specialists.
- Phase 5 stays pending because the remaining work is prompt optimization policy and signal feedback, not prompt-file storage.

## 2026-04-01 Stage 6 Completion: Owner Coverage And Agent Resource Detail Tests

### Completed
- Added backend coverage in `agentworld_app/tests/test_api.py` for:
- runtime owner tool registration narrowing by owner role
- stage-specific owner prompt snapshot content and fully resolved prompt rendering
- Extended rendered interaction coverage in `react/src/components/ChannelDiscussion.rollback.test.tsx` so Agent 详情 now verifies:
- effective system prompt visibility
- resource-detail panel default selection
- clicking another resource card switches the detail panel to the matching project data

### Verification
- `python -m pytest agentworld_app/tests/test_api.py -k "owner_runtime_tool_targets_are_narrowed_by_owner_role or snapshot_owner_prompt_and_permissions_are_stage_specific or snapshot_agent_permissions_are_structured_and_stage_specific" -q` -> `3 passed`
- `npx vitest run src/components/ChannelDiscussion.rollback.test.tsx` -> `3 passed`
- `python -m pytest agentworld_app/tests -q` -> `44 passed`
- `npm run test` in `d:\V2\react` -> `8 passed`
- `npm run lint` in `d:\V2\react` -> success

### Notes
- Stage 6 is now complete relative to the current plan.
- The remaining planned work is now centered on Stage 5 prompt optimization/governance and the still-open reviewer-driven parts of Stage 4.

## 2026-04-01 Stage 5 Slice: Prompt Patch And Governance Signal Foundation

### Completed
- Added `agentworld_app/src/agentworld_app/runtime/prompt_patches.py` so project-level prompt optimization is stored as metadata patch data instead of mutating `system_prompt`.
- Updated `agentworld_app/src/agentworld_app/runtime/agents.py` so `resolve_agent_prompt()` now composes the effective prompt from the existing base prompt plus any stored prompt patch.
- Added `agentworld_app/src/agentworld_app/runtime/prompts/project_prompt_patch.md` so the optimization patch template remains file-based and configurable.
- Updated `agentworld_app/src/agentworld_app/domain/agent_services.py` so `optimize_agent()` persists prompt patch metadata and keeps builtin owner prompts externally managed.
- Updated `agentworld_app/src/agentworld_app/runtime/product_processors.py` so `review_project_agent` and `optimize_project_agent` collect minimal owner governance signals from runtime packet history and rollback state.
- Added regression coverage in `agentworld_app/tests/test_prompt_loader.py` and `agentworld_app/tests/test_agent_optimization.py`.

### Verification
- `python -m pytest d:\V2\agentworld_app\tests\test_prompt_loader.py -q` -> `5 passed`
- `python -m pytest d:\V2\agentworld_app\tests\test_agent_optimization.py -q` -> `1 passed`
- `python -m pytest d:\V2\agentworld_app\tests -q` -> `46 passed`
- `python -m pytest d:\V2\tests -q` -> `28 passed`

### Notes
- Builtin owner prompts remain file-based; optimization now adds a project patch layer rather than replacing the baseline prompt source.
- The current governance signal set is intentionally small: staffing-related tool usage, review rejections, blocked stage advances, and rollback count by owner room.
- This is the first Stage 5 delivery slice, not the full optimization loop.

## 2026-04-01 Stage 5 Slice: Governance Signal Visibility

### Completed
- Updated `agentworld_app/src/agentworld_app/web/snapshot_builder.py` so agent snapshot payloads now expose prompt-patch metadata and normalized governance-signal data.
- Updated `react/src/lib/types.ts` and `react/src/components/ChannelDiscussion.tsx` so Agent 详情 now shows:
- the latest project-level prompt patch
- prompt patch source / timestamp
- governance signal source / timestamp
- summarized collaboration actions and negative outcomes
- Updated `agentworld_app/tests/test_api.py` with a snapshot regression covering prompt patch and governance signal visibility.
- Extended `react/src/components/ChannelDiscussion.rollback.test.tsx` so the rendered Agent 详情 path verifies the new prompt patch and governance signal sections.
- Rebuilt frontend static assets:
- `agentworld_app/src/agentworld_app/web/static/assets/index-DriRi_t2.js`
- `agentworld_app/src/agentworld_app/web/static/assets/index-DPLzrSY5.css`

### Verification
- `python -m pytest d:\V2\agentworld_app\tests\test_api.py -k "snapshot_owner_exposes_prompt_patch_and_governance_signals" -q` -> `1 passed`
- `npx vitest run src/components/ChannelDiscussion.rollback.test.tsx` in `d:\V2\react` -> `3 passed`
- `python -m pytest d:\V2\agentworld_app\tests -q` -> `47 passed`
- `npm run test` in `d:\V2\react` -> `8 passed`
- `npm run lint` in `d:\V2\react` -> success
- `npm run build` in `d:\V2\react` -> success

### Notes
- The visibility slice intentionally reuses the already stored agent metadata rather than introducing a new API family.
- Vite still reports the existing large-chunk warning on build; this remains a maintenance/perf follow-up, not a correctness blocker.

## 2026-04-02 Stage 5 Slice: Proposal / Executor Split

### Completed
- Added `agentworld_app/src/agentworld_app/domain/agent_optimization_execution.py` so prompt-patch rendering and selective auto-apply logic are no longer embedded directly inside `AgentEvaluationService`.
- Updated `agentworld_app/src/agentworld_app/domain/agent_services.py` so `optimize_agent()` now runs an optimizer pass first and an executor pass second.
- Extended `agentworld_app/src/agentworld_app/domain/agent_optimizer.py` so the report now emits `layer_proposals` for `project_patch`, `experience_pack`, `base_prompt_review`, `code`, and `human`.
- Kept automatic execution limited to `project_patch`; the other layers are now persisted as `review_required` proposals instead of being mixed into auto prompt changes.
- Extended the Agent detail optimizer panel in `react/src/components/ChannelDiscussion.tsx` to display the proposed change layers plus execution status.
- Updated regression coverage in:
- `agentworld_app/tests/test_agent_optimization.py`
- `agentworld_app/tests/test_api.py`
- `react/src/components/ChannelDiscussion.rollback.test.tsx`

### Verification
- `python -m pytest agentworld_app/tests/test_agent_optimization.py -q` -> `3 passed`
- `python -m pytest agentworld_app/tests/test_api.py -k "prompt_patch and governance" -q` -> `1 passed`
- `python -m pytest agentworld_app/tests -q` -> `49 passed`
- `npm run test -- ChannelDiscussion.rollback.test.tsx` in `d:\V2\react` -> `3 passed`
- `npm run test` in `d:\V2\react` -> `8 passed`
- `npm run build` in `d:\V2\react` -> success, generated `index-CYkqbS4G.js`

### Notes
- This slice intentionally stops short of auto-writing `experience_pack` or `base_prompt` assets.
- The new report structure now makes it explicit that diagnosis can point to a higher layer even when only the project patch is safe to auto-apply today.

## 2026-04-02 Stage 5 Slice: Experience Pack Runtime Layer And Manual Curation

### Completed
- Added `agentworld_app/src/agentworld_app/runtime/experience_packs.py` plus file-based pack assets under `agentworld_app/src/agentworld_app/runtime/prompts/experience/`.
- Added `agentworld_app/src/agentworld_app/runtime/prompts/experience_layer.md` and wired prompt resolution so the merged prompt order is now `base -> experience -> project patch`.
- Added backend service / API support for listing available packs and manually applying them to an agent.
- Extended snapshot serialization so Agent detail payloads now include `experience_packs`, `experience_pack_source`, and `experience_pack_updated_at`.
- Extended `react/src/components/ChannelDiscussion.tsx` with:
- active experience-pack visibility
- manual curation controls to list, select, clear, and save packs
- dialog-state sync so the selected agent refreshes from the newest snapshot after save
- Added frontend API helpers in `react/src/lib/api.ts`.
- Fixed the existing rendered regression fixture so `experience_packs` fields are preserved in `createAgentMember(...)`.
- Added a new rendered interaction test covering manual experience-pack curation from Agent detail.

### Verification
- `npm run test -- ChannelDiscussion.rollback.test.tsx` in `d:\V2\react` -> `4 passed`
- `python -m pytest agentworld_app/tests -q` -> `52 passed`
- `npm run test` in `d:\V2\react` -> `9 passed`
- `npm run lint` in `d:\V2\react` -> success
- `npm run build` in `d:\V2\react` -> success

### Notes
- This slice keeps `experience_pack` authoring file-based and outside Python prompt strings, matching the current prompt-management direction.
- The current apply path is intentionally manual-first from the UI/API; optimizer proposals still stop at "suggest this layer" rather than auto-writing pack content.
- Vite still reports the existing large-chunk warning on build. It remains a performance follow-up, not a correctness blocker.

## 2026-04-02 Stage 5 Slice: Experience Pack Curator Review Flow

### Completed
- Added `agentworld_app/src/agentworld_app/domain/experience_pack_review.py` to normalize pending review artifacts, map optimizer proposals to suggested packs, and write review decisions back into the optimizer report.
- Updated `agentworld_app/src/agentworld_app/domain/agent_services.py` so `optimize_agent()` stages pending `experience_pack_reviews` and `review_experience_pack_proposal()` can approve/apply or reject them.
- Extended snapshot and web wiring in:
- `agentworld_app/src/agentworld_app/web/snapshot_builder.py`
- `agentworld_app/src/agentworld_app/web/schemas.py`
- `agentworld_app/src/agentworld_app/web/api.py`
- `agentworld_app/src/agentworld_app/web/studio.py`
- Added the review endpoint `POST /api/projects/{project_id}/agents/{agent_id}/experience-pack-proposals/{proposal_id}/review`.
- Extended `react/src/lib/types.ts` and `react/src/lib/api.ts` for `experience_pack_reviews` plus proposal review calls.
- Updated `react/src/components/ChannelDiscussion.tsx` so the existing “经验包 / 方法论” panel now shows pending proposals, lets curator select packs, and supports apply/reject review actions.
- Rebuilt `react/src/components/ChannelDiscussion.rollback.test.tsx` from scratch after the interrupted file became corrupted, and added stable rendered coverage for:
- rollback detail flow
- resolved rollback history
- agent detail optimizer/governance/resource sections
- manual experience-pack curation
- experience-pack proposal review/apply

### Verification
- `npm run test -- src/components/ChannelDiscussion.rollback.test.tsx` in `d:\V2\react` -> `5 passed`
- `npm run test` in `d:\V2\react` -> `10 passed`
- `npm run lint` in `d:\V2\react` -> success, 0 warnings
- `npm run build` in `d:\V2\react` -> success, generated `index-CP2JpcU7.js` and `index-Bv8mfOz7.css`
- `python -m pytest agentworld_app/tests -q` -> `54 passed`

### Notes
- This closes the previously documented gap where optimizer `experience_pack` proposals only surfaced as “review_required” hints.
- The current design is still manual-first: the optimizer proposes the layer and suggested pack names, but curator review decides whether to apply or reject.
- The remaining open design question is whether `base_prompt_review` should get the same review pipeline and whether reusable experience should stay app-local first or later sync outward to SDK / skill assets.
## 2026-04-02
- Added `agentworld_app/src/agentworld_app/domain/base_prompt_review.py` to stage, review, apply, and reject optimizer-driven base-prompt proposals.
- Added `agentworld_app/src/agentworld_app/runtime/base_prompt_supplements.py` plus `agentworld_app/src/agentworld_app/runtime/prompts/base_prompt_review_patch.md` so approved base-prompt changes land in a managed runtime supplement instead of mutating prompt files.
- Updated `agentworld_app/src/agentworld_app/runtime/agents.py` so the effective prompt order is now `base prompt -> base_prompt_supplement -> experience packs -> project patch`.
- Updated `agentworld_app/src/agentworld_app/domain/agent_optimizer.py` so `base_prompt_review` proposals now carry prompt-line candidates for curator review.
- Updated `agentworld_app/src/agentworld_app/domain/agent_services.py` so `optimize_agent()` stages pending `base_prompt_reviews` and `review_base_prompt_proposal()` can approve/apply or reject them.
- Updated `agentworld_app/src/agentworld_app/web/snapshot_builder.py`, `schemas.py`, `api.py`, and `studio.py` to expose the new base-prompt review flow through snapshot payloads and a dedicated review endpoint.
- Updated `react/src/lib/types.ts`, `react/src/lib/api.ts`, and `react/src/components/ChannelDiscussion.tsx` so Agent detail now shows the active base-prompt supplement and supports reviewing base-prompt proposals.
- Extended `react/src/components/ChannelDiscussion.rollback.test.tsx` with base-prompt review coverage.
- `python -m pytest d:\V2\agentworld_app\tests -q` -> `56 passed`
- `npm run test -- src/components/ChannelDiscussion.rollback.test.tsx` in `d:\V2\react` -> `6 passed`
- `npm run test` in `d:\V2\react` -> `11 passed`
- `npm run lint` in `d:\V2\react` -> success
- `npm run build` in `d:\V2\react` -> success, generated `index-CvUepPW2.js`
## 2026-04-02 Implementation Track: Channel Post + Public Materials Dual-Layer Workspace

### Completed
- Landed the core backend slice for the new dual-layer novel-creation workflow:
- added `ChannelPost`, `PublicMaterial`, `PublicMaterialRevision`, and `MaterialImpactLink`
- wired repositories, snapshot serialization, post-specific chain routing, and API endpoints for create/review-request/publish/objection/impact-resolve
- added the missing objection-dismiss path through `close_channel_post`, so unresolved objections can now be closed and the current active material restored without publishing a replacement revision
- Extended the React app with:
- `ChannelPostWorkspace.tsx`
- `PublicMaterialsView.tsx`
- `WorkDetail.tsx` tab wiring for `频道讨论` and `公共资料`
- Added backend regression tests in `agentworld_app/tests/test_api.py` covering:
- independent post-chain snapshots that do not pollute the room main chain
- review-request auto-creation of linked acceptance items
- publish gating on review state
- material publication, revision creation, and impact-link creation
- impact resolution
- objection supersede flow
- objection close + material restore flow
- Added lightweight frontend regression coverage in `react/src/components/PostMaterialViews.test.tsx` covering:
- post filtering + selection in `ChannelPostWorkspace`
- public-material filtering + source-post jump + impact resolution in `PublicMaterialsView`

### Verification
- `python -m pytest d:\V2\agentworld_app\tests\test_api.py -k "channel_post or material_impact or close_objection" -q` -> `6 passed`
- `python -m py_compile d:\V2\agentworld_app\src\agentworld_app\domain\channel_post_services.py d:\V2\agentworld_app\src\agentworld_app\web\api.py d:\V2\agentworld_app\src\agentworld_app\web\schemas.py d:\V2\agentworld_app\src\agentworld_app\web\studio.py` -> success
- `node ./node_modules/typescript/lib/tsc.js -p d:\V2\react\tsconfig.app.json --noEmit` -> success
- `npm run test -- src/components/PostMaterialViews.test.tsx` in `d:\V2\react` -> `2 passed`

### Notes
- The previously documented gap “objection concludes with no content change, restore the active material instead of publishing a new revision” is no longer open in code.
- The current React workspace is intentionally `v1`: it covers the new dual-layer structure and key actions, but it does not yet inherit every advanced behavior from the older monolithic discussion surface.

## 2026-04-02 Implementation Track: Chat History Rewind / Truncate

### Completed
- Added `truncate_chain_after_packet()` to `agentflow/manager.py` so workspace history can be truncated after a concrete message anchor.
- Added `POST /api/projects/{project_id}/chat-history/truncate` plus `AgentWorldStudio.truncate_chat_history(...)`.
- Added current-chain rewind actions in:
- `react/src/components/ChannelDiscussion.tsx`
- `react/src/components/ChannelPostWorkspace.tsx`
- Added backend regression coverage in `agentworld_app/tests/test_api.py` for:
- room-chain rewind
- post-chain rewind
- rejecting packets from another chain
- Added rendered frontend coverage in:
- `react/src/components/ChannelDiscussion.rollback.test.tsx`
- `react/src/components/PostMaterialViews.test.tsx`

### Verification
- `python -m pytest agentworld_app/tests/test_api.py -k "truncate_chat_history" -q` -> `3 passed`
- `python -m pytest agentworld_app/tests -q` -> `74 passed`
- `npm run test -- src/components/PostMaterialViews.test.tsx src/components/ChannelDiscussion.rollback.test.tsx` -> `11 passed`
- `npm run test` in `d:\V2\react` -> `21 passed`
- `npm run build` in `d:\V2\react` -> success, generated `index-BqpYmvas.js` and `index-CYACBYtP.css`

### Notes
- `npm run lint` in `d:\V2\react` is still failing, but on pre-existing unrelated files:
- `react/src/components/ChapterDetail.tsx`
- `react/src/lib/story.ts`
- `react/src/pages/WorkDetail.tsx`
- This slice did not touch those files.

## 2026-04-03 Implementation Track: Frontend State Management Convergence

### Completed
- Re-read the planning files and confirmed this refactor should be tracked as a new execution lane rather than folded into the older rollback/prompt tracks.
- Re-checked the current frontend entry points:
- `react/src/pages/Index.tsx`
- `react/src/App.tsx`
- `react/src/pages/WorkDetail.tsx`
- Confirmed the current root problems before editing:
- `WorkDetail` still uses `sessionStorage` as live state persistence
- view state is split across multiple local states
- `mergeSnapshotPreservingViewedContext(...)` still merges old visible context into fresh snapshots
- `applySnapshot` still behaves like "overwrite current visible snapshot" instead of "update the requested target cache"
- Completed the required safety checkpoint commit before refactoring:
- `0d40f7f chore: checkpoint before frontend state refactor`

### In Progress
- Slice 1 has started conceptually and the implementation target is now fixed:
- make URL query the primary `WorkDetail` view state source
- keep `sessionStorage` only as one-time migration fallback
- remove compatibility merging that preserves stale viewed context
- make snapshot cache writes target-aware

### Next
- Implement the `WorkDetailViewState` parse/serialize/normalize layer.
- Refactor `WorkDetail` to read and write only through that unified view-state path.
- Add focused `WorkDetail` URL/view-state tests before moving on to the shared conversation controller.

## 2026-04-03 Slice 1 Complete: URL-Led WorkDetail View State

### Completed
- Added `react/src/pages/work-detail-view-state.ts` to hold:
- `WorkDetailViewState`
- `SnapshotTarget`
- URL parse/serialize helpers
- one-time legacy `sessionStorage` migration read
- snapshot-based normalization rules
- the `useWorkDetailViewState(...)` hook
- Refactored `react/src/pages/WorkDetail.tsx` so:
- URL query is now the live view-state source
- `sessionStorage` is no longer written during runtime
- `mergeSnapshotPreservingViewedContext(...)` is gone
- snapshot writes now target the correct `{ roomStage, postId }` cache entry
- background auto-run snapshots update cache without mutating the current URL
- Added `react/src/pages/WorkDetail.test.tsx` with coverage for:
- direct posts URL open
- invalid query normalization
- one-time legacy migration from `sessionStorage`
- room/post/chapter URL sync
- browser back/forward restoration

### Verification
- `node ./node_modules/typescript/lib/tsc.js -p tsconfig.app.json --noEmit` -> success
- `npx vitest run src/pages/WorkDetail.test.tsx` -> `5 passed`
- `npm run build` -> success, generated `index-BMGq8VbN.js`

### Next
- Commit slice 1 as `refactor: unify work detail view state with url sync`.
- Start slice 2 by extracting shared send/rollback/regenerate state into a conversation controller used by both room-chain and post-chain views.

## 2026-04-03 Slice 2 Complete: Shared Conversation Controller

### Completed
- Added `react/src/hooks/use-conversation-controller.ts`.
- Unified the shared chat-chain behaviors for both room-chain and post-chain screens:
- draft state
- streaming preview state
- send
- rollback
- regenerate
- quote
- fallback snapshot resync
- explicit conversation status
- Refactored both:
- `react/src/components/ChannelDiscussion.tsx`
- `react/src/components/ChannelPostWorkspace.tsx`
- so they now reuse the controller instead of each keeping a separate copy of the send/rollback/regenerate flow.
- Kept screen-specific UI behavior local:
- mention UX and composer cursor handling stay in `ChannelDiscussion`
- post-selection follow-up stays in `ChannelPostWorkspace`
- Added `react/src/hooks/use-conversation-controller.test.tsx` for:
- room-chain send success
- post-chain send success
- persisted-but-stream-error draft behavior
- rollback current-chain scope
- regenerate current-chain scope

### Verification
- `node ./node_modules/typescript/lib/tsc.js -p tsconfig.app.json --noEmit` -> success
- `npx vitest run src/hooks/use-conversation-controller.test.tsx src/pages/WorkDetail.test.tsx src/components/PostMaterialViews.test.tsx src/components/ChannelDiscussion.rollback.test.tsx` -> `30 passed`
- `npm run test` -> `40 passed`
- `npm run build` -> success, generated `index-C8n17NGR.js`

### Result
- This refactor track is now functionally complete.
- The frontend view-state source and the conversation-state source are both narrowed to explicit single-owner paths instead of scattered local patches.

## 2026-04-07 Implementation Track: Runtime Skill Library And Controlled Skill Reading

### Completed
- Added `agentflow/skills.py` as the shared SDK layer for:
- skill parsing
- skill catalog loading
- controlled resource resolution inside a skill directory
- Added `list_skills` / `read_skill` support in `agentflow/builtin_processors.py`.
- Updated `read_skill` so it supports both:
- `skill_name`
- `skill_name/filename`
- Added current readable skill names and descriptions into the `read_skill` tool description so agents can infer when to call it.
- Added `agentflow/plugins/skill_plugin.py`.
- Updated skill injection so the selected skill's full raw text is placed into system context.
- Added `PromptPlugin` as a compatibility alias.
- Added runtime skill-root helpers in `agentworld_app/src/agentworld_app/runtime/skills.py`.
- Wired runtime `read_skill` / `list_skills` processors in `agentworld_app/src/agentworld_app/runtime/workspace_factory.py`.
- Narrowed novel-agent permissions in `agentworld_app/src/agentworld_app/runtime/agents.py`:
- owner gets `read_skill` and `list_skills`
- specialist gets `read_skill`
- no default file-read or code-execution expansion
- Added initial app-owned runtime skills under `agentworld_app/src/agentworld_app/runtime/prompts/skills/`:
- `novel_channel_workflow`
- `script_to_novel_conversion`
- `chapter_quality_gate`
- Added or updated regression coverage in:
- `tests/test_sdk_features.py`
- `agentworld_app/tests/test_prompt_loader.py`
- `agentworld_app/tests/test_api.py`

### Verification
- `python -m py_compile agentflow/skills.py agentflow/plugins/skill_plugin.py agentflow/builtin_processors.py agentworld_app/src/agentworld_app/runtime/skills.py agentworld_app/src/agentworld_app/runtime/agents.py agentworld_app/src/agentworld_app/runtime/workspace_factory.py`
- `python -m pytest tests/test_sdk_features.py -q` -> `8 passed`
- `python -m pytest tests -q` -> `32 passed`
- `python -m pytest agentworld_app/tests/test_prompt_loader.py -q` -> `9 passed`
- `python -m pytest agentworld_app/tests/test_api.py -q -k "owner_runtime_tool_targets_are_narrowed_by_owner_role or snapshot_agent_permissions_are_structured_and_stage_specific"` -> `2 passed`
- `python -m pytest agentworld_app/tests -q` -> `103 passed`

### Current Position
- The SDK now has a reusable skill abstraction instead of only app-local prompt hacks.
- The app runtime now has a bounded skill library that agents can query deliberately.
- This slice is functionally complete, but documentation and final commit/cleanup were still pending when the implementation stopped.

### Next
- Finish README / API / runtime prompt docs so the abstraction boundary is explicit to future contributors.
- Decide whether the app-level `list_skills` surface should remain runtime-library-only or later expose a wider catalog for selected agents.
- If accepted, commit the slice independently as `feat: add controlled runtime skill library support`.

## 2026-04-07 Implementation Track: Prompt Packs, Source Refs Protocol, And Tool Memory

### Completed
- Added `agentworld_app/src/agentworld_app/runtime/prompt_packs.py` as the app-level direct-injection prompt-pack loader.
- Added `agentworld_app/src/agentworld_app/runtime/prompts/prompt_pack_layer.md`.
- Added built-in prompt packs:
- `prompt_packs/source_refs_protocol.md`
- `prompt_packs/tool_memory/owner_workflow_tools.md`
- `prompt_packs/tool_memory/chapter_writer_tools.md`
- `prompt_packs/tool_memory/acceptance_reviewer_tools.md`
- Updated `agentworld_app/src/agentworld_app/runtime/agents.py` so prompt resolution now composes:
- base prompt
- base prompt supplement
- prompt packs
- experience packs
- project prompt patch
- Added default prompt-pack attachment by role without requiring new APIs.
- Added `agentflow/content_protocol.py` for lightweight `REFS/TRACE` block handling.
- Updated `agentflow/agent.py` history-message construction to keep `REFS` but strip `TRACE` from non-user content.
- Updated `agentworld_app/src/agentworld_app/web/snapshot_builder.py` so conversation, activity detail payloads, and stream preview hide `TRACE` while preserving `REFS`.
- Exposed `prompt_packs` in serialized agent snapshot payloads for later UI surfacing.
- Updated runtime prompt docs in `agentworld_app/src/agentworld_app/runtime/prompts/README.md`.

### Verification
- `python -m py_compile agentflow/content_protocol.py agentflow/agent.py agentworld_app/src/agentworld_app/runtime/prompt_packs.py agentworld_app/src/agentworld_app/runtime/agents.py agentworld_app/src/agentworld_app/web/snapshot_builder.py`
- `python -m pytest tests/test_sdk_features.py -q` -> `9 passed`
- `python -m pytest agentworld_app/tests/test_prompt_loader.py -q` -> `10 passed`
- `python -m pytest agentworld_app/tests/test_api.py -q -k "snapshot_conversation_keeps_refs_but_hides_trace_blocks or snapshot_stream_preview_hides_trace_blocks or snapshot_owner_prompt_and_permissions_are_stage_specific"` -> `3 passed`
- `python -m pytest tests -q` -> `33 passed`
- `python -m pytest agentworld_app/tests -q` -> `106 passed`

### Current Position
- Runtime now has two distinct knowledge-loading lanes:
- prompt packs for direct injection
- skills for on-demand reading
- Content protocol is lightweight and packet-compatible:
- `REFS` stays visible for coordination
- `TRACE` is hidden in normal display/history paths
- No new heavy persistence model or extra packet type was introduced in this slice.

### Next
- Decide whether to add explicit prompt-pack review/apply APIs, or keep prompt packs builtin/config-driven for now.
- Decide whether source-aware optimization should later read raw `REFS/TRACE` blocks directly or promote repeated patterns into structured source-index data.

## 2026-04-07 Implementation Track: Unified Content Network v1

### Completed
- Added `agentworld_app/src/agentworld_app/domain/content_network_models.py` and `agentworld_app/src/agentworld_app/storage/content_network_repositories.py` as the unified content-network persistence layer.
- Completed `agentworld_app/src/agentworld_app/domain/content_network_services.py` with:
- legacy backfill for canon / character / artifact / foreshadow / public_material
- native save flows for `save_entity_doc`, `save_state_sheet`, `save_production_doc`, `publish_consensus_doc`
- query/read helpers for `query_content_documents`, `read_content_document`, `query_related_content`
- scope-index and snapshot payload generation
- Integrated `ContentNetworkService` into `agentworld_app/src/agentworld_app/app.py`, `agentworld_app/src/agentworld_app/domain/service_container.py`, and `agentworld_app/src/agentworld_app/domain/services.py`.
- Wired new runtime processors and workspace registration in `agentworld_app/src/agentworld_app/runtime/product_processors.py`, `agentworld_app/src/agentworld_app/runtime/workspace_factory.py`, and `agentworld_app/src/agentworld_app/runtime/agents.py`.
- Added prompt routing guidance in `agentworld_app/src/agentworld_app/runtime/prompts/prompt_packs/content_network_routing.md`.
- Exposed `content_documents`, `content_blocks`, `content_relations`, and `content_scope_index` from `agentworld_app/src/agentworld_app/web/snapshot_builder.py` and updated `react/src/lib/types.ts` accordingly.
- Added `agentworld_app/tests/test_content_network.py`.

### Verification
- `python -m pytest agentworld_app/tests/test_content_network.py -q` -> `5 passed`
- `python -m pytest agentworld_app/tests -q` -> `111 passed`
- `python -m pytest tests -q` -> `33 passed`
- `npm run build` in `d:\V2\react` -> success, generated `index-q4BjyxLt.js`

### Current Position
- Unified content-network v1 backend is now wired end to end.
- Legacy workflow/pages are still supported through compatibility projections and backfill.
- Dedicated frontend content-network views are still a later slice.

### Next
- Decide whether `consensus_doc` should also project into legacy `public_material` views, or whether future UI should read unified content directly.
- Design the first real UI consumers for chapter / entity / time / location filtering on top of the new scope index.
## 2026-04-07 Implementation Track: Content Network Frontend Explorer

### Started
- Re-read the planning files and confirmed this should be tracked as a new execution lane rather than folded into the earlier prompt/state-management tracks.
- Re-checked the current frontend entry points:
- `react/src/pages/WorkDetail.tsx`
- `react/src/pages/work-detail-view-state.ts`
- `react/src/lib/types.ts`
- Re-checked the current backend/frontend handoff for the unified content network:
- snapshot already exposes `content_documents`, `content_blocks`, `content_relations`, and `content_scope_index`
- no dedicated frontend consumer exists yet
- Confirmed the current user-approved direction before editing:
- add a top-level content-network workspace
- let `entity_doc` browse by type/area
- treat `state_doc` as a dedicated 状态台 instead of only another flat list

### In Progress
- Updating plan files for this track.
- Preparing the frontend slice that adds:
- a new `content` tab
- URL/view-state support
- a new content-network browser component
- focused tests for the new workspace

### Next
- Implement `WorkDetail` and `work-detail-view-state.ts` support for the new `content` tab.
- Add `ContentNetworkView.tsx` with v1 family/type/scope browsing.
- Run focused frontend tests and `npm run build`.
- Commit the slice with a detailed message once verification passes.

### Completed
- Added `react/src/components/ContentNetworkView.tsx`.
- Added a new top-level `content` tab in `react/src/pages/WorkDetail.tsx`.
- Extended `react/src/pages/work-detail-view-state.ts` so `content` is a first-class URL-backed tab.
- Implemented v1 browsing behavior:
- entity documents: type/search/list/detail
- state documents: chapter/checkpoint/entity filtering plus slice detail
- production/consensus documents: same content-browser surface
- Added focused frontend coverage in:
- `react/src/components/ContentNetworkView.test.tsx`
- `react/src/pages/WorkDetail.test.tsx`

### Verification
- `node .\node_modules\typescript\lib\tsc.js -p tsconfig.app.json --noEmit` -> success
- `npm run test -- src\components\ContentNetworkView.test.tsx src\pages\WorkDetail.test.tsx` -> `8 passed`
- `npm run test` -> `55 passed`
- `npm run build` -> success, generated `index-DGKo647-.js` and `index-4Pau3Fky.css`

### Current Position
- This frontend content-explorer slice is functionally landed.
- The current UI is list/detail driven and scope-first; graph / timeline / map views remain future slices.

## 2026-04-07 Implementation Track: Acceptance Review Trigger Loop

### Completed
- Finished the previously half-applied backend slice around reviewer triggering.
- Added `AgentWorldStudio.update_review_policy(...)`.
- Added `AgentWorldStudio.request_acceptance_review(...)`.
- Kept snapshot review-policy exposure and reviewer visibility wiring as part of the landed behavior.
- Extended `react/src/lib/types.ts` and `react/src/lib/api.ts` for:
- `workflow.review_policy`
- `requestAcceptanceReview(...)`
- `updateReviewPolicy(...)`
- Updated `react/src/components/ChannelDiscussion.tsx` so the checklist panel now shows:
- current review mode
- manual/auto switching
- per-item `发起复核 / 重新复核` actions
- clearer reviewer mention guidance in the composer
- Added backend regression coverage in `agentworld_app/tests/test_api.py` for:
- direct acceptance-review endpoint
- review-policy API
- `@复核` routing
- auto per-item review
- manual mode not auto-reviewing
- Added frontend regression coverage in `react/src/components/ChannelDiscussion.rollback.test.tsx` for:
- switching review policy from the checklist panel
- requesting review from the current acceptance item

### Verification
- `python -m py_compile agentworld_app/src/agentworld_app/web/studio.py agentworld_app/src/agentworld_app/web/api.py agentworld_app/src/agentworld_app/web/snapshot_builder.py agentworld_app/src/agentworld_app/domain/review_policy.py` -> success
- `python -m pytest agentworld_app/tests/test_api.py -k "request_acceptance_review or review_policy or auto_per_item_review or manual_review_policy or mention_routes_to_acceptance_reviewer" -q` -> `5 passed`
- `python -m pytest agentworld_app/tests -q` -> `118 passed`
- `npm run test -- src/components/ChannelDiscussion.rollback.test.tsx` -> `20 passed`
- `npm run test` -> `57 passed`
- `npm run build` -> success, generated `index-CFMeNbZb.js` and `index-4Pau3Fky.css`

### Current Position
- Acceptance review is no longer implicit-only.
- Reviewer is now both visible and triggerable from the room workflow.
- The remaining open design question is still future `per_room` review, not the current `per_item` closure.
