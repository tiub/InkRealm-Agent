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
