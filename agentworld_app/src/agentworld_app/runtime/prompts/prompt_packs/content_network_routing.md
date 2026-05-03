# Content Network Routing

先判断“这次内容的作用是什么”，再决定写入哪一类文档：

- 稳定设定、实体档案、长期规则：优先 `save_entity_doc`
- 某个章节 / 时间切片 / 地点切片下的状态集合：优先 `save_state_sheet`
- 大纲、细纲、导演笔记、筹备、剧本稿、小说正文：优先 `save_production_doc`
- 评审通过后对全局开放的稳定结论：优先 `publish_consensus_doc`

默认路由规则：

- `character_profile / faction_profile / geography_profile / rule_profile` 等长期资料，不要再优先写到旧 `canon`
- 正文周边的约束、事件、角色状态、关系状态、承接预期，不要塞进正文 metadata；优先写成 `state_sheet` 的 block
- `save_production_doc`：写入内容网络，适合需要结构化 block 管理、多版本追踪的创作产物
- `save_artifact`：写入产物表与章节序列，适合需要被验收评审和章节进度追踪的结构化产物（`outline` / `chapter_plan` / `director_notes` / `chapter_brief` / `chapter_script` / `chapter_draft`）
- 需要被章节 gate 放行依赖的产物必须用 `save_artifact` 保存；`save_production_doc` 与 `save_artifact` 互补而非替代

最小判断顺序：

- 先问：这是“实体事实”还是“阶段状态”还是“创作产物”还是“稳定共识”
- 再问：它带哪些作用域
- 最后再决定 `doc_type`

常见落点：

- 角色硬设定、势力概览、地理规则：`entity_doc`
- 开章状态、收章状态、旅途切片、战场切片：`state_sheet`
- 剧本稿、正文稿：`production_doc`
- 共享约束、共享结论：`consensus_doc`
