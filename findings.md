# 协作治理与阶段回退 - 关键发现

## 需求摘要
- 用户当前关注点已经从“阶段验收清单是否独立”转向“频道主是否真的会协作治理”。
- 频道主现在更像一个高权限的单体 agent，而不是会判断是否该拉人、该回退、该补资料的主持者。
- 用户希望：
- owner 不要总是自己回答
- 需要时能主动创建 / 邀请 specialist
- 后续阶段发现上游不足时可以打回
- Agent 权限里的资料项可以点开看，不只是说明文案

## 当前实现事实
- owner prompt 中已经提到：
- 先看现有 agent
- 没有合适的再创建
- 需要加入房间再邀请
- 对应位置在 [agents.py](d:/V2/agentworld_app/src/agentworld_app/runtime/agents.py)。
- 当前 owner 的工具展示来自 `describe_agent_permissions()`，并已经改为按 `owner_tool_permissions_for(profile.name)` 输出分角色权限。
- 当前 owner 的真实工具可调用范围来自 [workspace_factory.py](d:/V2/agentworld_app/src/agentworld_app/runtime/workspace_factory.py)，并已经按 owner 名称收窄到对应工具集。
- 这意味着三个 owner 不再在真实能力层面共享同一整套大工具箱，世界观 owner 保留 `approve_canon`，outline / director owner 不再暴露这一能力。
- 当前系统已经存在这些协作相关工具：
- `list_project_agents`
- `create_project_agent`
- `ensure_specialist_agent`
- `review_project_agent`
- `optimize_project_agent`
- `invite_agent_to_room`
- 当前系统已经存在 reviewer 闭环：
- `save_acceptance_result`
- `review_acceptance_result`
- `complete_acceptance_item`
- 当前系统允许重开验收项：
- `reopen_acceptance_item`
- 但还没有正式的“下游打回上游阶段”领域模型与状态流。
- 当前 `active_room_stage` 的维护逻辑偏向保持在不低于已到达阶段的房间，不是天然支持阶段回退。
- 当前前端 Agent 详情页已经能展示：
- 系统提示词
- 可访问资料
- 写入范围
- 可调用工具
- 可协作对象
- 当前 `readable_resources / writable_resources` 已经升级为结构化资源对象，包含 `key / label / description / scope / resource_kind / supports_detail / detail_key`。
- 当前 Agent 详情页里的“可访问资料 / 写入范围”已经改为可点击资源卡，并可直接查看：
- canon 概览与设定详情入口
- artifacts 列表与产物详情入口
- characters / foreshadows 列表
- history / workflow 概览

## 关键判断
### 1. 真正的问题不是“工具太多”，而是“owner 在同一时刻看到的工具边界太宽”
- 三个 owner 现在都接近全能型。
- 模型在宽工具集下更容易选择“自己先答”，而不是先做协作治理判断。
- 所以优化方向应是“按频道职责 + 按当前状态”动态收窄，而不是简单砍工具数量。

### 2. prompt 里虽然已经写了要拉人，但缺少明确触发条件
- 这个问题已经做了第一批修正：
- 新增了“跨多个创作维度 / 需要较长正式产物 / 验收项存在专项缺口 / 即将 review 或 advance 前”这些强触发条件。
- owner 判断当前不需要 specialist 时，也被要求给出一句理由，避免无声跳过协作判断。

### 3. 阶段打回不能只靠把 active room 切回去
- 如果没有结构化返工记录，回退会变成不可追踪的跳转。
- 真正需要的是：
- 谁发现的问题
- 问题影响哪个阶段
- 打回哪一个频道
- 要补什么结果
- 是否阻塞当前阶段

### 4. 资料权限详情最适合作为本轮第一批可见优化
- 它直接回应用户“能不能点击查看详情”。
- 前端已有 artifact / canon / acceptance detail 体系可以复用。
- snapshot 已经带有 canon / artifacts / characters / foreshadows / activity 等数据，不必先做重后端。

## 产品决策
| 决策 | 理由 |
|------|------|
| owner 权限按角色细分 | world / outline / director 的职责本来就不同 |
| 权限收窄要同时改运行时与展示层 | 避免 UI 和真实能力不一致 |
| 资料权限升级为结构化资源 | 才能支持点击查看详情和后续跳转 |
| 阶段打回使用结构化返工记录 | 才能形成可追踪、可阻塞、可恢复的状态流 |
| prompt 优化先做硬触发条件 | 比单纯增加文案更有效 |

## 资源详情设计方向
- `readable_resources / writable_resources` 从 `string[]` 升级为对象数组。
- 每个资源对象建议包含：
- `key`
- `label`
- `description`
- `scope`
- `resource_kind`
- `supports_detail`
- 对应前端行为：
- canon 类：打开设定详情或设定列表
- artifact 类：打开产物列表或最新产物
- character / foreshadow 类：展示当前条目列表
- history / workflow 类：展示说明 + 可跳转侧栏

## owner 权限分层方向
- `world_spirit_agent`
- 保留 canon、agent staffing、acceptance、stage advance 相关能力
- 不暴露与章节执行强绑定的能力
- `outline_agent`
- 保留 outline / chapter_plan / staffing / acceptance / stage advance
- 不暴露 canon approval 这类更偏世界观确认的能力
- `director_agent`
- 保留 director notes、writer 协作、staffing、acceptance、stage advance
- 不暴露 canon approval

## prompt 强化方向
- 在 owner 协调指南中新增“必须先判断协作”的触发场景。
- 要求 owner 在以下情况优先调用 `ensure_specialist_agent` 或 `list_project_agents`：
- 任务跨多个创作维度
- 需要较长正式产物
- 验收项存在专项知识缺口
- 即将进入 review / completion / advance 前的关键决策
- 如果 owner 判断当前不需要 specialist，需要明确给出一句理由。

## 阶段打回设计方向
- 新增一个“阶段返工 / rollback request”实体。
- 最终建议字段：
- `rollback_id`
- `project_id`
- `source_room_stage`
- `target_room_stage`
- `source_acceptance_item_id`
- `target_acceptance_item_id`
- `severity(soft|hard)`
- `reason`
- `expected_fix`
- `status(open|resolved|archived)`
- `source_chain_id`
- `source_packet_id`
- hard rollback：
- 阻塞当前频道完结或阶段推进
- soft rollback：
- 只生成补充讨论项，不阻塞当前频道

## 风险
- 如果只改 prompt，不改真实工具边界，owner 仍然可能继续“自己全干”。
- 如果只做前端资料点击，不把资源结构化，后续会出现大量硬编码映射。
- 如果阶段打回没有阻塞级别，会让返工和补充建议混在一起，失去优先级。

## 本轮优先级结论
1. 先做 owner 权限分层。
2. 再做 owner prompt 协作触发强化。
3. 同步做资源详情点击。
4. 阶段打回进入下一轮主开发。

## 2026-04-01 当前未提交改动的新发现

### 1. relay 链路已经补到“同请求内新建 specialist 后继续接力”，但仍不等于正式阶段打回
- `agentworld_app/src/agentworld_app/web/studio.py` 新增了在 relay 目标 processor 不存在时刷新 session 的逻辑。
- 这意味着 owner 先调用 `ensure_specialist_agent` 创建协作者，再立即 `@agent` 接力，链路可以在同一次请求里打通。
- 这属于协作调度稳定性补强，不是“下游结构化打回上游阶段”的状态机落地。

### 2. rollover handoff 已被视为内部技术消息，前台对话需要彻底隐藏
- `agentworld_app/src/agentworld_app/app.py` 与 `agentworld_app/src/agentworld_app/web/snapshot_builder.py` 都新增了更细的隐藏判断。
- `hidden_from_snapshot` 不再是无差别全隐藏，而是结合 `target_processor` 与 sender 前缀判断“只对谁可见”。
- 额外的 `[Rollover] Continue on chain ...` 文本也被识别为内部接力内容，不再应出现在用户可见对话里。

### 3. shared processor 的注册顺序会直接影响工具响应是否被重复持久化
- `agentworld_app/src/agentworld_app/runtime/workspace_factory.py` 将 shared processor 注册移动到了 callback target wiring 之后。
- 这个顺序调整解决的是“原始 processor 响应”和“callback 包装后的响应”同时被写入 workspace 历史的问题。
- 说明 callback 包装与持久化顺序是当前 runtime 的一个关键隐性耦合点，后续做阶段打回事件时也要避开重复写入。

### 4. 后台任务当前更缺的是“活着”的心跳，而不是更多状态种类
- `agentworld_app/src/agentworld_app/web/studio.py` 为 chat / auto-run worker 增加了 10 秒一次的 heartbeat upsert。
- 这轮实现优先缓解的是前端把长任务误看成卡死的问题。
- 如果后续引入阶段打回异步流，最好复用这套心跳思路，而不是再发明另一套并行中的保活机制。

### 5. 前端已经开始出现“thinking / reasoning”可视化需求
- `react/src/components/ChannelDiscussion.tsx` 现在会把 `<think>` 或 `[reasoning]` 片段拆成可折叠区块。
- 这说明对话 UI 正在从“只展示最终答案”转向“适度展示过程片段但弱化干扰”。
- 后续如果阶段打回要展示诊断原因，可以优先复用这种折叠容器，而不是新造一种说明面板。

## 边界判断
- 当前代码已经形成 `rollback request` 领域模型、阻塞级别、snapshot 汇总和基础恢复路径，但 reviewer 驱动的自动恢复闭环仍未完成。
- 因此规划状态仍然应该保持为“阶段 4 in_progress，阶段 6 回归验证同步推进”，而不是把阶段 4 标记为最终完成。

## 2026-04-01 结构化 rollback request 第一版落地后的发现

### 1. rollback 最适合同时落在 workflow metadata 和 acceptance item 两条线上
- 仅有 `rollback_requests` 表还不够，因为用户真正感知的是“当前被打回了哪里”和“上游有什么待补齐项”。
- 这次实现里，hard rollback 负责 workflow 焦点与阻塞，rollback acceptance item 负责把上游补齐动作落成可追踪条目。
- 这说明后续继续深化时，状态机和验收清单不能拆开做。

### 2. hard rollback 的最小阻塞闭环是“默认聚焦上游 + 阻止继续激活下游”
- 这次在 `studio.py` 里把 hard rollback 接进了 `activate_room` 和 `_apply_stage_advance`。
- 结果是：即使用户尝试切回下游频道，系统也会把 mutating 的激活动作重新钉回被打回的上游频道。
- 这已经比“只在 snapshot 里显示一个 blocker”更接近真实阻塞行为。

### 3. 自动生成的 rollback acceptance item 需要和普通 custom item 区分来源
- 如果继续复用 `custom`，后续很难判断哪些条目应该在 rollback resolve 时自动收口。
- 这次单独用了 `source_type=\"rollback\"` 和 `source_key=\"rollback:<id>\"`。
- 这个来源标识后面还能继续用于前端展示、筛选和 reviewer 关联。

### 4. resolve 仍然是当前第一版里最薄弱的人工节点
- 现在 rollback 可以创建、阻塞、聚焦、列出，也能在 resolve 时归档自动生成的 rollback 项并恢复频道焦点。
- 但 resolve 还没有直接绑定“上游 reviewer 已通过”的事实来源，仍然依赖显式 API 调用。
- 这会是下一步最值得补齐的闭环缺口。

### 5. snapshot 层已经可以稳定承载 rollback summary，不必急着先做前端大改
- 这次把 `rollback_requests` 和 `rollback_summary` 直接注入 snapshot。
- 说明我们后续可以先让前端按需消费已有字段，而不需要倒逼后端再补一层专门查询接口。
- 对当前阶段来说，这能让迭代节奏保持在“先打通后端闭环，再逐步补 UI”。

### 6. 真正顺手的恢复闭环不是“review 通过”，而是“review 通过后 owner 完结该项”
- acceptance reviewer 仍然只负责写入 review 结果，不直接完结验收项，这个职责边界没有变。
- 这次把自动 resolve 挂在了 `complete_acceptance_item`，也就是 owner 明确完成 rollback 验收项的那个时刻。
- 这样既保留了 reviewer / owner 的分工，又把“上游修好后回到下游”从手动操作减少成了自然的最后一步。
## 2026-04-01 Runtime Rollback Tool Findings

### 1. Runtime registration was the real missing piece after the API and auto-resolve slices
- Once rollback create/resolve existed in the domain and web layers, the main remaining gap was owner runtime access.
- Adding the processors to `workspace_factory.py` and owner permission lists is enough to expose the feature in real chat flows.

### 2. Chat-flow regression tests are more valuable here than direct processor unit tests
- The risk was not just processor correctness.
- The risk was whether owner agents could actually see the tools, call them, and have the resulting `active_room_stage` override reflected in the same chat response snapshot.
- End-to-end `TestClient` chat tests cover that full integration path.

### 3. `acceptance_item_id` context is visible to the LLM, but not reliably auto-propagated to tool packets
- The owner chat context includes `acceptance_item_id=...` in the internal request text.
- The new rollback create test showed that this id did not arrive automatically in the tool packet metadata for `create_rollback_request`.
- The current safe path is for the owner agent to read the id from context and pass it explicitly in tool arguments.

### 4. This metadata-propagation behavior likely affects other tools that rely on packet metadata defaults
- `save_acceptance_result`, `review_acceptance_result`, `complete_acceptance_item`, and now `create_rollback_request` all have metadata-based fallback behavior.
- Existing successful flows may already be relying on explicit ids in tool arguments rather than the metadata fallback.
- If we want truly frictionless owner prompts, fixing tool-packet metadata propagation is a worthwhile follow-up slice.

## 2026-04-07 AgentFlow Skill Support Findings

### 1. `agentflow` already had only the thinnest possible skill surface
- `list_skills` and `read_skill` existed, but they were hand-parsing `SKILL.md` as loose text.
- There was no reusable structured skill model, no agent-level skill plugin, and no `AgentSpec` support.

### 2. The right SDK abstraction is "skill as a prompt layer", not "skill as another raw tool"
- Codex-style skills are mainly operating instructions plus local conventions.
- Treating them as an agent plugin keeps the runtime model clean: base role + per-turn active skills + normal history.

### 3. Skill activation needs two modes
- explicit activation through configured `skill_names`
- automatic activation from current-turn relevance matching
- both should resolve to the same canonical parsed `SkillSpec`

### 4. Builtin skill processors should share one parser with the plugin layer
- If the builtin tools and runtime plugin use separate parsing logic, drift is guaranteed.
- Unifying them in `agentflow/skills.py` makes the SDK behavior predictable and testable.

### 5. `AgentSpec` support is required for skill support to be real
- Without `to_spec()` / `from_spec()` support, skills would only work in ad-hoc code paths.
- Adding `PluginConfig(kind="skill")` makes skill-enabled agents exportable and recreatable.
## 2026-04-01 Tool Metadata Propagation Findings

### 1. The metadata loss happened in the shared agent layer, not the rollback feature code
- `InfoPacket.create_child()` already supports metadata inheritance.
- The actual loss point was `agentflow/agent.py` when building tool-call packets from an LLM response.

### 2. Preserving request metadata is the right abstraction level
- Fixing the shared tool-call packet builder restores metadata defaults for multiple tools at once.
- That is better than teaching each processor to recover context from message text or chain history.

### 3. The rollback create flow was a good canary for broader tool-context issues
- The failing rollback regression exposed a more general problem with tool-call context propagation.
- Adding one low-level `agentflow` regression plus one high-level product regression gives better protection against future regressions.
## 2026-04-01 Frontend Rollback Visibility Findings

### 1. The backend already had enough rollback data; the real gap was frontend affordance
- `rollback_requests` and `rollback_summary` were already present in snapshot payloads.
- The frontend simply was not treating them as first-class UI state.

### 2. Room-list visibility matters as much as detail-panel visibility
- Showing rollback state only inside a deep detail panel is too late.
- Adding per-room badges makes it obvious which room is waiting on upstream work and which room is the active repair target.

### 3. Linking rollback cards to acceptance items is more useful than showing raw ids
- Users care about “which discussion item triggered this” and “which repair item should I finish now”.
- Quick actions to open or jump to linked acceptance items create a much clearer repair path than exposing ids or metadata alone.

## 2026-04-01 Rollback Detail Dialog Findings

### 1. Rollback records cannot safely reuse the generic detail renderer
- Once `DetailItem` gained a `rollback` variant, the old two-branch dialog logic became structurally incomplete.
- A dedicated rollback branch is the cleanest way to avoid type errors and to present rollback-specific fields without forcing fake `title/subtitle/status/content` data onto the model.

### 2. Resolved history belongs next to the live rollback panel
- Users need to see what was just repaired without leaving the current workflow context.
- Surfacing a short recent-resolved list in the same rollback area gives enough continuity for now, without paying the complexity cost of a separate history page.

### 3. The most valuable rollback actions are navigational, not descriptive
- The real user task after opening a rollback is usually “take me to the right room” or “show me the linked discussion item”.
- Jump actions for source room, target room, and linked acceptance items create a more useful recovery loop than exposing raw ids alone.

### 4. `source_type="rollback"` needs explicit UI treatment
- If rollback-generated acceptance items are rendered as generic custom items, users lose an important workflow cue.
- A dedicated `回退项` label makes the checklist easier to scan and explains why that item exists.
## 2026-04-01 Frontend Rollback Test Coverage Findings

### 1. Helper extraction is the cheapest reliable test seam in the current frontend
- `ChannelDiscussion.tsx` is still a very large stateful component.
- Extracting pure rollback display helpers gives us meaningful regression coverage without first paying the cost of component-test scaffolding and heavy mocking.

### 2. The highest-value rollback rules are priority and labeling rules
- Badge priority, status labels, relation labels, and route labels are easy to regress during UI refactors.
- These rules directly affect what users see in the room list and rollback cards, so locking them with fast unit tests is worthwhile even before dialog-level render tests exist.

### 3. Lint is currently green enough for shipping, but not yet clean
- `npm run lint` returns success with warnings only.
- The remaining warnings are maintenance debt rather than release blockers, so they should be tracked as a follow-up cleanup slice instead of being folded into every feature change.
## 2026-04-01 Frontend Rollback Interaction Test Findings

### 1. A small jsdom setup layer is enough to render the current rollback flows
- The main blockers were browser-ish APIs such as `requestAnimationFrame`, scroll helpers, `ResizeObserver`, `IntersectionObserver`, and `PointerEvent`.
- A narrow setup file is sufficient; we do not need a much heavier custom test environment yet.

### 2. Dialog assertions need scoped queries because rollback text is intentionally repeated
- The rollback UI repeats route and reason text in both summary cards and detail sections.
- Using dialog-scoped queries is the stable way to test the rendered experience without turning the UI copy itself into a brittle selector contract.

### 3. Rendered tests now cover the highest-value user interaction path
- Helper tests already protected sorting and labeling rules.
- The new rendered tests add confidence that users can actually open rollback detail and navigate into the repair room, which is the core workflow outcome of this feature.
## 2026-04-01 ChannelDiscussion Cleanup Findings

### 1. Stable empty constants are enough to silence the local hook-dependency warnings
- The noisy `react-hooks/exhaustive-deps` warnings in `ChannelDiscussion.tsx` were caused by inline `?? {}` and `?? []` fallbacks creating fresh references every render.

## 2026-04-08 Room-Level Review Findings

### 1. `per_room` cannot reuse the old per-item quality item as-is
- If the system checklist still keeps a `quality` item open in `per_room` mode, the room can never stably enter room-level review.
- The correct boundary is:
- per-item checklist handles deliverable completeness
- room-level reviewer handles final handoff quality

### 2. Room-review freshness must be based on semantic state, not timestamps
- Using `updated_at` inside the room-review basis signature made fresh reviews become stale immediately after harmless system-item resyncs.
- The signature now tracks item identity / result identity / status only.

### 3. Frontend review affordance must follow the active policy
- Leaving "发起复核" on every checklist item while the room is in `per_room` mode creates contradictory guidance.
- The UI now shifts emphasis to room-review state and room-review actions when `per_room` is selected.
- Lifting those defaults to module-level constants removes the warning without changing behavior.

### 2. Dialog accessibility descriptions are worth adding even when they are visually hidden
- The rendered tests surfaced Radix warnings whenever dialog content lacked a description.
- A short `sr-only` description keeps the UI unchanged visually while making the dialog contract cleaner for both tooling and accessibility.

### 3. The remaining frontend lint debt is now better isolated
- After the `ChannelDiscussion.tsx` cleanup, the remaining warnings are all in shared UI primitive files.
- That means the next warning-cleanup slice can target a small, well-defined set of reusable components instead of the main discussion screen.
## 2026-04-01 UI Primitive Cleanup Findings

### 1. The half-finished variant extraction was the direct source of the frontend breakage
- `buttonVariants` and `toggleVariants` had already been moved out of the component files.
- The app only broke because `pagination.tsx` and `toggle-group.tsx` were still importing those symbols from the old component modules.

## 2026-04-08 Browser Validation Findings

### 1. 这轮剩余高风险问题的真正根因在适配器层，不在前端显示层
- OpenAI-compatible provider 在部分响应里会把工具调用伪装成普通文本。
- 如果不在 `agentflow/llm/openai_adapter.py` 统一识别并归一化，前端再怎么补展示，也只会看到“像工具调用的文本”，不会有真实工具执行结果。

### 2. “刷新后正常”本身就是一个故障信号
- 这类现象说明运行期状态和持久化状态没有在同一时刻被前端正确消费。
- 当前已验证通过的修复路径表明，问题不只是流式渲染，而是“assistant/tool 结果有没有真正落链、有没有被前端及时拿到”。

### 3. 真实浏览器验证比单测更能暴露发送链和流式链的组合问题
- 单测可以证明接口和组件局部逻辑正确。
- 但像“重新生成后一直转圈”“工具看起来调用了其实没执行”“assistant 回复半截卡住”这类问题，只有真实页面联调才能有效发现。

### 4. 当前最重要的交付标准已经变化
- 之前的默认完成标准更偏向代码和测试通过。
- 用户现在明确把“真实浏览器验证 + 截图复核”提升为交付门槛。
- 这意味着后续每次涉及会话、流式、工具调用、前端状态切换的改动，都要默认带一轮真实浏览器检查。

## 2026-04-08 Router URL Sync Findings

### 1. `Index` 直接写 `window.history` 会和 `WorkDetail` 的 React Router 导航打架
- 进入项目时，`Index` 想补 `project=...`，`WorkDetail` 又会立刻用 Router 写入 `tab/room/post/chapter`。
- 两边不共用同一套 Router 状态时，最终 URL 会丢掉 `project`，表现成“已经进了工作台，但地址栏像没进项目”。

### 2. 正确修法不是继续赌 effect 时序，而是让 `project` 也走 Router
- 选中项目、返回作品库、删除当前项目导致的退出，都应该通过 Router 同步更新查询参数。
- 只要 `project` 不在同一条 Router 状态链里，后续还会继续出现刷新丢上下文的问题。
- This was a true “interrupted maintenance slice”, not a broader architectural regression.

### 2. The shared UI primitive warning cleanup is now complete
- After the final import fixes and export cleanup, `npm run lint` is now clean in `d:\V2\react`.
- The previously documented “remaining 6 warnings” state is now stale historical context, not the current repo state.

### 3. Temporary local test databases should stay ignored
- `tmp-test-data/` and `tmp-test-data2/` were not referenced anywhere in the repo.
- They were pure local runtime/test artifacts and were safe to remove once confirmed unused.
## 2026-04-01 Prompt Externalization Findings

### 1. The repo already had a real prompt-file system before this slice
- Builtin owner/shared agent prompts were already externalized under `agentworld_app/src/agentworld_app/runtime/prompts/`.
- The user-facing confusion came from discoverability, not from those files being absent.

### 2. The real remaining prompt-storage gap was the managed preset specialist library
- `historical_consultant`, `faction_designer`, `location_designer`, and `character_strategist` still kept their prompt text in `agentworld_app/src/agentworld_app/domain/presets.py`.
- Those strings were not dead config: `AgentRegistryService.ensure_specialists_for_request()` used them in the real creation flow.
- That meant prompt optimization/configuration was still partially blocked even though builtin runtime prompts had already been externalized.

### 3. Partial prompt-dir override fallback is the safer operational default
- Once preset specialists started loading from files too, a custom `AGENTWORLD_PROMPT_DIR` would otherwise need to include every builtin specialist file just to keep the app working.
- Falling back to the builtin prompt directory when an override file is missing keeps prompt customization incremental instead of all-or-nothing.

### 4. Stage 5 is still not “done” just because prompt files are now externalized
- Prompt-file externalization solves storage, discoverability, and configuration.
- The remaining Stage 5 work in `task_plan.md` is still the higher-level loop: recording owner coordination signals, feeding them into `review_project_agent` / `optimize_project_agent`, and defining baseline/patch/guidance policy.

## 2026-04-01 Stage 6 Completion Findings

### 1. Owner tool narrowing is worth testing at the runtime registration layer, not only in snapshot JSON
- The snapshot already showed different permission lists, but the real regression risk was runtime call-target registration drifting away from the UI-facing permission payload.
- Comparing each owner agent’s registered tool targets against `owner_tool_permissions_for(...)` closes that gap directly.

### 2. Owner prompt snapshot tests should verify both stage differences and template resolution
- It is not enough to assert that `effective_system_prompt` exists.
- The higher-value checks are:
- stage-specific prompt markers differ as expected between `world_spirit_agent`, `outline_agent`, and `director_agent`
- placeholder fragments such as `{owner_coordination_guide}` do not leak into snapshot output

### 3. Agent resource-detail interaction is easiest to lock through the existing rollback render harness
- Reusing the jsdom/Radix harness already built for rollback dialogs kept the new frontend test cheap.
- The stable user path is: open Agent 璇︽儏 from the member list, verify the default resource detail, then switch to another resource card and assert the panel content changes.

## 2026-04-01 Stage 5 Foundation Findings

### 1. `optimize_agent()` was still clobbering the baseline prompt source
- Before this slice, optimization wrote the generated notes back into `AgentProfile.system_prompt`.
- For builtin owners, that meant a single optimization pass could replace the file-based baseline prompt with only the optimization text.

## 2026-04-01 Independent Optimizer Layer Findings

### 1. The real missing abstraction was not "more prompt text", but a separate synthesis boundary
- Once prompt patches stopped overwriting the baseline prompt, the next failure mode became obvious: `optimize_agent()` was still directly turning raw review prose into prompt text.
- A dedicated optimizer layer is the right seam because it can read:
- the current effective prompt
- multiple recent evaluations
- governance signals
- and then decide what belongs in prompt, what belongs in code follow-up, and what should stay a human task

### 2. Repeated low-score issue families are a better promotion gate than "latest review wins"
- Using only the latest evaluation makes the system overfit to one-off failures and swing between local fixes.
- Promoting only repeated low-score families gives a cleaner default:
- stable agent rules go into the prompt patch
- one-off issues stay in the optimizer report
- systemic product gaps can be routed to code work instead of bloating the prompt

### 3. `agent` / `code` / `human` routing is a better output model than a single monolithic patch
- Some repeated issues are prompt-level behavior problems.
- Some are product/runtime visibility or guardrail gaps.
- Some clearly need manual prompt, knowledge, or workflow refinement.
- Treating them as separate routes keeps the prompt patch smaller and makes follow-up ownership clearer.

### 4. The current heuristic family buckets are intentionally coarse and should stay that way for now
- The new optimizer layer uses coarse families such as collaboration, acceptance, knowledge, scope control, governance, and prompt stability.
- These are routing buckets, not a claim that every problem can be perfectly taxonomized up front.
- A coarse family + free-text recommendation is flexible enough for the current phase and avoids over-designing a rigid issue ontology too early.

### 5. Snapshot visibility matters because optimizer output is not only for the LLM
- Once the optimizer can emit `code` and `human` recommendations, hiding the report in metadata is not enough.
- Exposing the report in snapshot and Agent detail UI makes it inspectable by humans, which is necessary if we want to trust the optimizer as a decision aid rather than a silent prompt mutator.
- Treating optimization as a separate metadata patch is the safer model because it preserves the external prompt file as the base source of truth.

### 2. Prompt externalization is more convincing when the optimization template is file-based too
- Static baseline prompts were already externalized, but the project-level patch framing text was still a prompt-like policy string.
- Moving that template into `runtime/prompts/project_prompt_patch.md` keeps the repo aligned with the rule that prompt content should be independently editable outside Python code.

### 3. Runtime packet history is already enough for a first governance-signal loop
- We did not need new tracing infrastructure for the first Stage 5 slice.
- Existing call packets and callback-wrapped tool responses already preserve enough metadata to count owner staffing behavior and negative workflow outcomes.
- This makes `review_project_agent` a good first ingestion point for collaboration-governance signals.

### 4. Rollback counts belong beside packet-history signals
- Some governance problems are not best inferred from tool calls alone.
- Counting rollback requests by the owner's room stage gives a direct project-level signal that downstream work is still sending issues back upstream.
- This complements the packet-history signals without needing additional agent prompting changes first.

## 2026-04-01 Stage 5 Visibility Findings

### 1. The plan file needs the primary stage status updated, not only an addendum note
- Even though the earlier addendum said Stage 5 should be treated as `in_progress`, the main checklist still showed `pending`.
- For planning-with-files style tracking, the top-level stage status is what teammates will scan first, so it must stay consistent with the addendum history.

### 2. Snapshot visibility is the cheapest useful observability layer for this loop
- The optimization loop already persists the important data on the agent profile.
- Exposing normalized fields in snapshot payloads is enough to make the loop inspectable from the existing UI without designing a new review dashboard first.

### 3. Agent detail is the right first UI home for governance signals
- Governance signals are agent-centric, not room-message-centric.
- Putting them into Agent 详情 keeps the information close to the effective prompt, tool permissions, and resource scope that the user is already inspecting when they ask “why is this owner behaving like this?”

### 4. The prompt patch should be shown separately from the effective prompt
- The fully resolved prompt is still the most important runtime truth.
- But separating the project patch from the merged effective prompt makes it much easier to debug what changed recently without diffing long prompt bodies by hand.

## 2026-04-02 Stage 5 Proposal / Executor Findings

### 1. "Optimizer says what to change" and "system actually changes it" need to be different responsibilities
- The earlier Stage 5 slice still had one hidden coupling point: `optimize_agent()` both diagnosed the issue and directly wrote the prompt patch.
- Splitting that path makes the architecture much clearer:
- optimizer = diagnosis + routing proposal
- executor = selective auto-apply policy
- This is the minimum clean seam needed before we can safely add `experience_pack` or `base_prompt_review`.

### 2. `project_patch` is the only layer that is currently safe to auto-apply
- It is project-local, already deduped, and already isolated from the file-based baseline prompt.
- That makes it a reasonable auto-execution target today.
- By contrast, `experience_pack` and `base_prompt_review` are higher-impact and still need a curator or review flow.

### 3. The report should say not only "what is wrong" but also "which layer should own the fix"
- `agent/code/human` routing was a good first split, but it still did not answer the more operational question: where should this be changed?
- Adding `layer_proposals` turns the report into something the runtime, UI, and future curator flow can all consume consistently.
- This is especially important for knowledge/methodology gaps, which should not silently collapse back into prompt bloat.

### 4. `experience_pack` should stay a proposal first, not an automatic write target
- Repeated knowledge-method gaps are real, but the right reusable abstraction is not always obvious from two low-score reviews.
- A proposal-first path keeps the system honest: it can say "this smells like missing reusable methodology" without pretending it already knows the final pack shape.
- That matches the user's earlier concern that abstract rules cannot be fixed as a rigid, pre-baked catalog.

### 5. Frontend visibility should mirror the new backend split
- Once the backend distinguishes `applied` versus `review_required`, the Agent detail panel should surface that directly.
- Otherwise the system still looks like "optimizer just changed the prompt again," even though the backend now makes a much finer-grained decision.

## 2026-04-02 Stage 5 Experience Pack Findings

### 1. `experience_pack` should be a separate prompt layer, not more text stuffed into the project patch
- The project patch is good for compact, project-local rule adjustments.
- Reusable methodology, checklist, and few-shot style guidance belong in a different layer with their own lifecycle.
- Putting packs between the base prompt and the project patch keeps that separation explicit in both runtime behavior and debugging.

### 2. Manual curation is the right first operational path for experience packs
- The optimizer can already say "this problem likely belongs to the experience-pack layer."
- But that does not mean the runtime already knows the correct reusable abstraction or final pack wording.
- A manual-first attach flow lets the team operationalize packs now without pretending synthesis is solved.

### 3. UI visibility alone is not enough; operators need an apply path
- Snapshot exposure made experience-pack state inspectable, but not actionable.
- Adding list / toggle / clear / save controls in Agent detail turns the layer into a usable operations surface instead of a passive debug panel.

### 4. Agent detail state should follow the newest snapshot after mutation
- Once Agent detail starts mutating pack state, stale local `selectedAgent` objects become visible immediately.
- Refreshing the selected agent from incoming snapshot data is a small but important robustness fix for future agent-level actions too.

### 5. The existing rendered rollback harness remains a good test seam for agent-detail extensions
- We did not need a brand-new frontend harness just to cover experience-pack curation.
- Extending the existing `ChannelDiscussion.rollback.test.tsx` render path kept the new regression cheap while still covering the user-visible interaction.

## 2026-04-02 Stage 5 Experience Pack Curator Review Findings

### 1. `experience_pack` proposals need a real review artifact, not just a layer label in the optimizer report
- Once `experience_pack` became a real prompt layer, leaving optimizer output at “review_required” was no longer enough.
- Staging a first-class `experience_pack_reviews` artifact in agent metadata gives the system a concrete handoff point between optimizer diagnosis and curator action.

### 2. Curator decisions should update both the review artifact and the optimizer report
- If approval only changed active packs, the optimizer panel would still look stale.
- Writing the decision back into the matching `layer_proposals[*]` entry keeps the diagnosis view and the execution/review view aligned.

### 3. Suggested pack names should stay heuristic, not authoritative
- The new flow can suggest pack names from repeated issue families, but it should not pretend it fully synthesized reusable methodology.
- Keeping curator selection editable in the UI preserves honesty about the current synthesis quality while still making the review flow operational.

### 4. The interrupted frontend test file was safer to rewrite than to patch in place
- `react/src/components/ChannelDiscussion.rollback.test.tsx` had become structurally unreliable after the half-applied edit and mixed garbled text.
- Rebuilding it as a clean fixture was faster and safer than trying to salvage line-by-line patches around corrupted strings.

### 5. The Agent detail panel is still the right home for this first review flow
- Proposal review here stays close to the effective prompt, active experience packs, optimizer report, and governance signals.
- That keeps the first operational loop understandable without introducing a separate review dashboard before the workflow stabilizes.
### 6. Base-prompt fixes need a managed supplement layer before they touch prompt files
- Letting optimizer review directly overwrite file-based prompt assets would couple runtime diagnosis to source-of-truth prompt storage too early.
- A runtime `base_prompt_supplement` layer gives the system a real apply target while preserving explicit human review and keeping the file-based prompts externally managed.
- This also keeps the effective prompt order debuggable: `base prompt -> base_prompt_supplement -> experience packs -> project patch`.
- With that seam in place, a later workflow can decide whether a reviewed supplement should stay app-local or be curated back into SDK / skill / prompt source assets.
## 2026-04-02 Channel Post + Public Materials Findings

### 1. Post-specific chain selection is the cleanest way to stop room-main-chain context bloat
- Reusing the room chain for every setting debate would keep recreating the original context-growth problem.
- Treating `post_id` as a first-class snapshot/chat selector lets the UI keep the room workflow visible while isolating long-running proposal threads into their own chains.

### 2. Reusing the existing acceptance flow was the right review boundary
- The new post/material layer did not need a second reviewer system.
- A post can request review, auto-create a custom acceptance item when missing, and then publish only after that existing review loop passes.
- This keeps reviewer behavior consistent with the rest of the app and avoids a parallel moderation stack.

### 3. Publication and objection are both version-management problems, not just UI states
- Publishing a post is really “create or replace the active public material revision.”
- Objection acceptance is really “supersede the previous active revision with a new one.”
- Objection dismissal is really “close the objection thread and restore the already-active revision.”
- Framing the problem this way made the missing dismissal branch much easier to land cleanly.

### 4. The objection-dismiss path needs to archive its review artifact too
- Closing an objection without changing content is not only a post-status change.
- If the linked custom acceptance item stays open, the review surface becomes misleading.
- Archiving the objection-linked acceptance item on close keeps the review board aligned with the effective material state.

### 5. Lightweight component tests are enough to protect the highest-risk frontend regressions here
- The most valuable UI risks were:
- post filtering/selection accidentally breaking the new workspace navigation
- public-material filtering and impact-resolution actions drifting during later UI cleanup
- Small focused tests against `ChannelPostWorkspace` and `PublicMaterialsView` provide meaningful protection without needing a heavier end-to-end browser harness yet.

## 2026-04-02 Chat History Rewind Findings

### 1. This feature had to be a real chain mutation, not a visibility trick
- The user expectation was “把这些测试消息回退掉”, not merely “暂时看不见”.
- If we only hid messages in the UI, later agent context and snapshot-building would still read them.

### 2. `packet_id` was already the right rewind anchor
- Snapshot conversation items already exposed `packet_id` and `chain_id`.
- The missing part was only the backend ability to delete packets after that anchor safely.

### 3. Current-chain-only rewind is the safest first UI contract
- Room/post snapshots can include packets from rollover ancestors or previous chains.
- Exposing rewind only when `item.chain_id === snapshot.chain_id` avoids ambiguous “回退到这里” semantics across multiple visible chains.

### 4. The correct safety boundary is “packet must belong to the selected active chain”
- The API now rejects using a post-chain packet to truncate a room chain, and vice versa.
- This is the minimum guardrail that prevents accidental cross-chain deletion without inventing a heavier permission model first.

## 2026-04-03 Frontend State Convergence Findings

### 1. `WorkDetail` currently has multiple competing client-side sources of truth
- The current page still tracks `activeTab`, `viewedRoomStage`, `selectedPostId`, and `focusedChapterId` as separate local runtime state.
- It also uses `sessionStorage` as an active runtime persistence layer.
- It also merges newly fetched snapshots with previously viewed context.
- This is the direct reason the page can reopen stale rooms/posts, drift from URL intent, and show old content after refresh.

### 2. `mergeSnapshotPreservingViewedContext(...)` is now harmful, not protective
- That compatibility path may have helped earlier while the page was still room-centric.
- After introducing post-specific chains and richer chapter/material navigation, re-injecting older viewed state into newer snapshots makes the UI look "stable" while actually pointing at stale targets.
- The correct model is:
- view state chooses the target
- snapshot only represents the server truth for that target

### 3. URL query is the right primary view-state home for this screen
- The screen already lives inside a routeable app and users repeatedly hit refresh/back/forward issues.
- URL-backed view state solves refresh persistence, direct linking, and browser history restoration in one place.
- `sessionStorage` should remain only as a one-time migration source for older local state.

### 4. Auto-run snapshot updates and visible view state must be decoupled
- The app currently needs both:
- a way to keep background progress fresh
- a way to avoid forcibly switching what the user is reading
- This means snapshot cache updates should target the correct `{ roomStage, postId }` context without mutating the current URL or visible selection.

### 5. Room-chain and post-chain message flows have diverged too far in the frontend
- `ChannelDiscussion` and `ChannelPostWorkspace` now duplicate send, rollback, regenerate, quote, and stream-preview behavior with slightly different local rules.
- This duplication is a likely source for the recent bugs:
- input stuck in sending state
- sent text bouncing back into the draft box
- rollback/regenerate behavior drifting between chain types

### 6. Draft recovery needs an explicit persisted/not-persisted distinction
- The important failure boundary is not "stream failed".
- The important boundary is whether the backend snapshot already contains the newly persisted message.
- If the message persisted, restoring the draft creates duplicate-send confusion.
- If the message did not persist, restoring the draft is correct.

### 7. The shared controller boundary is small enough to be practical
- `ChannelDiscussion` and `ChannelPostWorkspace` still differ a lot in layout, side panels, and domain actions.
- But the actual chat-chain control surface is the same:
- draft text
- streaming preview
- send
- rollback
- regenerate
- quote
- latest-snapshot resync
- That made `useConversationController(...)` a good shared seam without forcing the two screens into a larger premature abstraction.

### 8. Explicit conversation status is more useful than a single `sending` boolean
- The recent bugs were not only about "is it sending right now?"
- They were also about "did it fail before persistence?" versus "did it persist but fail to sync back?"
- A five-state status model is enough to separate those cases without building a much heavier state machine library.

### 9. Room-chain and post-chain API payloads should only differ where the backend truly needs it
- Room-chain requests should not send `post_id: null` as noise.
- Post-chain requests should include `post_id` explicitly.
- Keeping that distinction in the shared controller preserved the existing API expectations and avoided regressions in older rendered tests.

## 2026-04-07 Runtime Skill Library Findings

### 1. `list_skills` and `read_skill` should not be treated as the same abstraction
- `list_skills` is a discovery/catalog surface.
- `read_skill` is the real controlled knowledge-loading surface.
- Keeping them separate makes agent behavior easier to reason about and makes permissions more precise.

### 2. Agents need the available skill names in the tool description, or they may never call `read_skill`
- A generic "read a skill" description is too abstract.
- Advertising current `name + description` pairs directly in the `read_skill` schema gives the model a concrete retrieval menu at the moment of tool choice.

### 3. App-level skills should behave like a bounded resource library, not filesystem access
- The novel-writing agents do not need `read_file`, `run_bash`, or `run_python` just to consult workflow or writing guidance.
- A dedicated runtime skill directory gives a controlled middle layer between "hard-coded prompt text" and "open local files".

### 4. `read_skill("skill_name/filename")` is the right first expansion point
- `SKILL.md` alone is not enough once a skill needs checklists, workflow notes, or conversion heuristics.
- Supporting one level of top-file attachment reads covers most practical cases without turning the API into a generic directory browser.

### 5. `SkillPlugin` is effectively a prompt-injection layer
- Once the plugin injects the selected skill's full raw text, the name "plugin" becomes more about compatibility than behavior.
- Adding `PromptPlugin` as an alias makes the architectural role clearer without breaking old call sites.

### 6. Runtime skill libraries and global skill catalogs should remain separable decisions
- At the SDK layer, a broader skill catalog is useful.
- At the app runtime layer, narrowing to the app-owned skill library is safer by default.
- Whether owner agents should later see a wider global catalog is a product decision, not a prerequisite for the controlled-read design.

## 2026-04-07 Prompt Packs And Source Refs Findings

### 1. `tool_memory` 更适合作为 prompt-pack 主题，而不是单独资源类型
- 它本身不决定加载机制。
- 真正的一等区分是：
- 直接注入的 `prompt_pack`
- 按需读取的 `skill`

### 2. `REFS` 和 `TRACE` 必须分层
- `REFS` 是协作依据，保留给人和其他 agent 看有价值。
- `TRACE` 是内部控制痕迹，适合在普通视图和普通历史上下文里隐藏。
- 如果不分层，来源标签要么失去协作价值，要么污染长期上下文。

### 3. 这轮更适合做“构建期轻解析”，不适合直接引入重型 annotations 持久化模型
- 当前需求首先是让协议跑起来、让上下文不被 `TRACE` 污染。
- 用单一 `raw_content` 真相，加显示/上下文构建阶段的轻量过滤，风险更低。

### 4. `TRACE` 过滤不能只做在聊天主视图
- 如果活动流结构化 payload 和流式预览不处理，内部标签仍会漏出来。
- 所以这轮把 conversation、activity detail、stream preview 都统一收口到同一套隐藏规则。

### 5. 用户消息里的协议字样不应该被误删
- 用户可能在讨论协议本身，例如直接输入 `[[TRACE]]`。
- 因此过滤规则不能粗暴对所有消息生效，而应主要针对非用户生成内容。

## 2026-04-07 Content Network v1 Findings

### 1. Unified content persistence can land without rewriting workflow gates first
- The workable migration path is:
- backfill legacy rows into the new content network
- keep legacy workflow/pages reading compatibility projections where needed
- let new native tools write the unified model first

### 2. Signature-based resync is safer than only relying on explicit dirty marks
- Some legacy writes still happen through direct service calls and tests.
- Comparing a lightweight legacy signature prevents the content network from going stale after its first sync.

### 3. `ContentBlock.block_subtype` cannot be restricted globally to only state families
- State blocks need a controlled subtype list.
- Production/entity summary blocks still need room for semantic subtypes like `outline` or `character_profile`.
- Restricting subtype validation only for `block_type="state"` avoids false failures during backfill.

### 4. Native `production_doc` writes must project back to legacy artifacts for now
- Existing chapter pages, workflow gates, and chapter-sequence tracking still depend on `artifacts`.
- Projecting `save_production_doc` into legacy artifacts keeps the current workflow usable while the new model becomes the source of truth.

### 5. Snapshot exposure needs the whole graph, not just document rows
- `content_documents` alone is not enough for later UI work.
- `content_blocks`, `content_relations`, and a scope index are also required so future chapter/time/location/entity views can be built without another storage migration.
## 2026-04-07 Content Network Frontend Findings

### 1. The backend is already exposing enough data for a useful v1 frontend
- `content_documents`, `content_blocks`, `content_relations`, and `content_scope_index` are already present in snapshot payloads.
- The missing piece is not storage or API shape anymore; it is a frontend browsing model that turns these graph-like records into something usable.

### 2. `entity_doc` and `state_doc` should not share exactly the same UI
- `entity_doc` behaves like a stable knowledge library and fits list/detail browsing with type filters.
- `state_doc` is closer to an operational console. The more useful first view is a slice view keyed by chapter / checkpoint / scope, not a flat document list.

### 3. A dedicated `content` workspace is cleaner than hiding content-network UI inside overview or materials
- `overview` is still a mixed summary surface.
- `materials` is specifically about reviewed public materials.
- The unified content network now has enough breadth that it deserves its own top-level workspace.

### 4. The first frontend slice should prioritize scope navigation over relation visualization
- The future model clearly points toward graph, time, geography, and entity cross-links.
- But the current user problem is discoverability and operability.
- A practical v1 should therefore start with family/type/scope filters and a strong detail panel before graph rendering.

### 5. `state_sheet` needs two eventual reading modes, but v1 can land with one
- The accepted product direction has two orthogonal needs:
- “按阶段看所有实体状态”
- “按实体看跨阶段状态”
- For this slice, the safer first cut is the slice view:
- pick chapter / checkpoint / other scope
- show the matching state sheet
- group its blocks by block subtype / entity-related scope

### 6. Scope chips are the most important connective tissue in v1
- The content network model is intentionally “作用域属性优先” rather than “属于哪个对象”.
- The frontend detail panel therefore needs to surface scopes prominently, or the new model will still feel opaque.

### 7. A unified list/detail shell works well across all four content families
- Even though `entity_doc`, `state_doc`, `production_doc`, and `consensus_doc` have different semantics, a shared three-column shell still works:
- left: family + filter controls
- middle: filtered document list
- right: selected document detail
- This keeps the first slice learnable while still allowing `state_doc` to add family-specific filters.

### 8. `state_doc` can share the same shell while still feeling like a 状态台
- The key difference is not a separate page chrome.
- The key difference is state-specific filters:
- chapter
- checkpoint
- entity track
- Once those are in place, `state_doc` already behaves differently enough from plain documents for v1.

## 2026-04-07 Acceptance Review Trigger Findings

### 1. The real blocker was missing trigger closure, not a missing reviewer agent
- `acceptance_reviewer_agent` already existed in runtime and already had the dedicated review tool.
- The reason items stayed in `pending` / `review_pending` was that the room workflow had no clean user-facing way to trigger reviewer dispatch.

### 2. Reviewer must be visible at the channel layer, even if it stays a meta agent
- Leaving the reviewer hidden made the system behavior look broken:
- no obvious room member
- no obvious `@` target
- no obvious explanation for how review was supposed to happen
- Exposing reviewer in room-member and available-agent payloads fixes discoverability without changing the underlying agent role split.

### 3. `per_item` is the only honest review granularity in the current model
- The current domain model, workflow blocking rules, and auto-advance semantics are all centered on `AcceptanceItem`.
- Pretending to support `per_room` now would create fake semantics instead of a real room-level review artifact.
- The correct v1 choice is:
- expose `manual` vs `auto`
- keep granularity fixed at `per_item`

### 4. Reviewer and owner should stay separate
- Reviewer should only produce structured review results.
- Owner or later workflow still decides whether to complete the acceptance item and advance the stage.
- Keeping that separation preserves clearer responsibility boundaries and avoids hiding workflow state changes inside review.

### 5. Manual review must have two first-class triggers
- UI button trigger solves discoverability for normal operators.
- `@复核` / reviewer mention solves ad-hoc conversational control inside the room chain.
- Supporting both makes the workflow understandable without forcing all review requests through one UX surface.
