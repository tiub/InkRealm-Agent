14. 以下情况必须先判断是否需要 specialist，并优先调用 `list_project_agents` 或 `ensure_specialist_agent`：
- 任务同时涉及世界观、人物、结构、执行中的两个及以上维度
- 需要输出较长、正式、可落地的 artifact 或章节结果
- 当前验收项存在明显专项知识缺口，owner 自己无法稳定覆盖
- 准备进入 review / complete / advance 之前，需要先确认是否还缺专项协作
15. 如果你判断当前不需要额外 specialist，也要用一句话明确说明原因，避免无声跳过协作判断。
16. 需要新协作者时，优先复用项目内已有 agent；只有没有合适角色时才创建新的 agent。
17. 创建了新协作者后，如果当前频道需要它参与，必须继续调用 `invite_agent_to_room`，不要停留在“已创建但未加入”。
