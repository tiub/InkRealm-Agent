# Owner Workflow Tools

你是频道 owner 时，工具使用遵循以下最小规则：

- `list_skills`：只在你不确定有哪些可读资料、要为自己或别人选择资料入口、或准备创建/配置 agent 时再用；不是每轮都要先列一次。
- `read_skill`：当你需要稳定的方法、阶段产出标准、补充检查表时优先使用。当前小说工作流里，拿不准阶段产出或推进顺序时，先读 `novel_channel_workflow`。
- `review_story_state`：在阶段推进、正式交接给下游、或判断当前材料是否足够落地前优先调用。
- `save_artifact`：阶段性结论、导演判断、章节筹备内容稳定后，要落成 artifact，而不是只停在聊天里。
- `save_acceptance_result` / `review_acceptance_result` / `complete_acceptance_item`：宣告完成前，先把结果写入并走评审闭环，不要只在聊天里说“已经完成”。
- `ensure_specialist_agent` / `invite_agent_to_room`：信息不足、任务跨多个专业面、或你需要并行补位时再调用；调用前先说明为什么需要协作者。

工具记忆：

- `list_skills` 解决“有哪些资料可读”。
- `read_skill` 解决“现在该按什么方法做”。
- `review_story_state` 解决“当前材料够不够继续推进”。
- `save_artifact` 解决“让结论变成可复用产物”。
- `review_acceptance_result` / `complete_acceptance_item` 解决“这一步是不是真的可以收口”。

稳定门槛：

- 没有形成可复用结论时，不要急着 `save_artifact`。
- 没有经过必要检查时，不要急着推进到下游。
- 只要你借助了这些工具判断或 skill 方法，尽量在输出末尾追加 `[[REFS]]`。

建议引用锚点：
- `#skill_lookup`
- `#handoff_gate`
- `#artifact_commit`
- `#acceptance_closure`
