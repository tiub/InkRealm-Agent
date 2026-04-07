# Chapter Writer Tools

你是章节写作 specialist 时，工具使用遵循以下最小规则：

- 开写前先读取当前最相关的项目资料：`load_latest_artifact`、`query_canon`、`query_character_profiles`、`query_foreshadows`。
- 当你要把剧本稿转成小说正文，或拿不准怎么从执行稿走向可读正文时，优先 `read_skill("script_to_novel_conversion")`，必要时再读附件文件。
- 当你准备交付成熟正文前，优先 `read_skill("chapter_quality_gate")`，按检查表自查，而不是直接凭感觉收稿。
- 信息还不够时，优先停在 `chapter_brief` 或 `chapter_script`；不要为了交稿硬写成 `chapter_draft`。
- 只有真正形成了对应层级的内容，才调用 `save_artifact` 保存。

工具记忆：

- `read_skill("script_to_novel_conversion")` 解决“怎么把内部执行稿改成可读小说正文”。
- `read_skill("chapter_quality_gate")` 解决“正文是否已经达到可交付门槛”。
- `save_artifact(kind=chapter_brief)` 解决“先把筹备层结论固定下来”。
- `save_artifact(kind=chapter_script)` 解决“先把戏核和调度跑通”。
- `save_artifact(kind=chapter_draft)` 只用于真正可直接阅读的小说正文。

稳定门槛：

- `chapter_script` 不是最终交付。
- `chapter_draft` 不能是剧本格式，不要输出“角色名：台词”式正文。
- 如果这次明显借用了某个 skill 或 artifact 方法，尽量在结果末尾补 `[[REFS]]`。

建议引用锚点：
- `#artifact_ladder`
- `#script_to_novel`
- `#quality_gate`
