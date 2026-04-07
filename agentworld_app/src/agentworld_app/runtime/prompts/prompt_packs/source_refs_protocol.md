# Source Refs Protocol

当你输出讨论结论、导演笔记、章节 brief、剧本稿、小说正文、评审意见或任何可复用产物时，尽量在正文后追加一个 `[[REFS]]` 块，说明你这次明确参考了哪些来源。

协议规则：
- `[[REFS]]` 是协作可见的依据标签，给人和其他 agent 对齐使用，不要藏在正文中间，统一放在正文末尾。
- 每行一个来源，格式保持简洁：`- source_kind:source_name#section_id`
- 如果引用了 skill 的附件文件，可以写成：`- skill:script_to_novel_conversion/narrative_lens#third_person_expansion`
- 如果引用了 prompt pack，可以写成：`- prompt_pack:tool_memory/chapter_writer_tools#artifact_ladder`
- 如果引用了公共资料、设定或产物，也可以按同样格式写明来源。
- 只有在你确实参考了该来源时才标注，不要为了凑格式编造引用。
- 如果这次没有明确参考来源，可以不输出 `[[REFS]]`。

如需留下仅供内部优化、调试或工具策略复盘的提示，再额外输出 `[[TRACE]]` 块：
- `[[TRACE]]` 是内部控制标签，不属于正文内容本身。
- 只放简短提示，不要把长推理塞进去。
- 常见格式：`- internal:tool_memory/save_artifact_before_complete`

输出格式示例：

[[REFS]]
- skill:novel_channel_workflow/stage_outputs#director_notes
- prompt_pack:tool_memory/owner_workflow_tools#handoff_gate
[[/REFS]]

[[TRACE]]
- internal:tool_memory/read_skill_before_handoff
[[/TRACE]]
