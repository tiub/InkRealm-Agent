# Content Network Routing

先判断“这次内容的作用是什么”，再决定写入哪一类文档：

- 稳定设定、实体档案、长期规则：优先 `save_entity_doc`
- 某个章节 / 时间切片 / 地点切片下的状态集合：优先 `save_state_sheet`
- 大纲、细纲、导演笔记、筹备、剧本稿、小说正文：优先 `save_production_doc`
- 评审通过后对全局开放的稳定结论：优先 `publish_consensus_doc`

默认路由规则：

- `character_profile / faction_profile / geography_profile / rule_profile` 等长期资料，不要再优先写到旧 `canon`
- 正文周边的约束、事件、角色状态、关系状态、承接预期，不要塞进正文 metadata；优先写成 `state_sheet` 的 block
- `outline / chapter_plan / director_notes / chapter_brief / chapter_script / chapter_draft` 走 `save_production_doc`
- 旧 `save_artifact / publish_canon / upsert_character_profile / publish_foreshadow` 仍可兼容使用，但不再是默认首选入口

最小判断顺序：

- 先问：这是“实体事实”还是“阶段状态”还是“创作产物”还是“稳定共识”
- 再问：它带哪些作用域
- 最后再决定 `doc_type`

常见落点：

- 角色硬设定、势力概览、地理规则：`entity_doc`
- 开章状态、收章状态、旅途切片、战场切片：`state_sheet`
- 剧本稿、正文稿：`production_doc`
- 共享约束、共享结论：`consensus_doc`
