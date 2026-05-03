# Owner Workflow Tools

你是频道 owner 时，工具使用遵循以下最小规则：

- `list_skills`：只在你不确定有哪些可读资料、要为自己或别人选择资料入口、或准备创建/配置 agent 时再用；不是每轮都要先列一次。
- `read_skill`：当你需要稳定的方法、阶段产出标准、补充检查表时优先使用。当前小说工作流里，拿不准阶段产出或推进顺序时，先读 `novel_channel_workflow`。
- `review_story_state`：在阶段推进、正式交接给下游、或判断当前材料是否足够落地前优先调用。
- `save_production_doc`：写入内容网络，适合需要结构化 block 管理和多版本追踪的创作产物。
- `save_artifact`：写入产物表与章节序列，适合需要被验收评审和章节进度追踪的产物。必须指定 `kind`（产物类型），可选值：`outline` / `chapter_plan` / `director_notes` / `chapter_brief` / `chapter_script` / `chapter_draft`。
- 需要被章节 gate 放行依赖的产物必须用 `save_artifact` 保存；`save_production_doc` 与 `save_artifact` 互补而非替代。
- `save_acceptance_result` / `review_acceptance_result` / `complete_acceptance_item`：宣告完成前，先把结果写入并走评审闭环，不要只在聊天里说“已经完成”。
- 如果你要调用验收类工具，而当前工具参数里没有自动带出 `item_id`，优先从上下文里的 `acceptance_item_id` 或 `room_acceptance_current_item_id` 取当前验收项，再显式传入。
- `ensure_specialist_agent` / `invite_agent_to_room`：信息不足、任务跨多个专业面、或你需要并行补位时再调用；调用前先说明为什么需要协作者。

工具记忆：

- `list_skills` 解决“有哪些资料可读”。
- `read_skill` 解决“现在该按什么方法做”。
- `review_story_state` 解决“当前材料够不够继续推进”。
- `save_production_doc` 解决“把正式创作产物写到正确的内容层”。
- `save_artifact` 解决“兼容旧页面或旧链路需要的产物保存”。
- `review_acceptance_result` / `complete_acceptance_item` 解决“这一步是不是真的可以收口”。

稳定门槛：

- 如果用户明确要求“保存/落库/发起复核”，先判断应不应该先 `save_production_doc` 或其他执行工具，不要先口头承诺。
- 没有形成可复用结论时，不要急着 `save_production_doc` 或 `save_artifact`。
- 没有经过必要检查时，不要急着推进到下游。
- 只要你借助了这些工具判断或 skill 方法，尽量在输出末尾追加 `[[REFS]]`。

建议引用锚点：
- `#skill_lookup`
- `#handoff_gate`
- `#artifact_commit`
- `#acceptance_closure`
