# Prompt Layout

`agentworld_app/src/agentworld_app/runtime/prompts/` stores the default runtime prompt files.

Layout:
- Built-in owners and shared agents: `world_spirit_agent.md`, `outline_agent.md`, `director_agent.md`, `chapter_writer_agent.md`, `user_proxy_agent.md`, `acceptance_reviewer_agent.md`
- Shared guide fragments: `owner_coordination_guide.md`, `owner_staffing_guide.md`
- Base-prompt supplement template: `base_prompt_review_patch.md`
- Prompt-pack layer template: `prompt_pack_layer.md`
- Reusable prompt packs: `prompt_packs/*.md`, including nested families such as `prompt_packs/tool_memory/*.md`
- Experience-layer template: `experience_layer.md`
- Reusable experience packs: `experience/*.md`
- Runtime skill library: `skills/<skill_name>/SKILL.md` plus optional top-level attachment files
- Fallback templates: `registered_owner_fallback.md`, `registered_specialist_fallback.md`
- Managed preset specialists: `specialists/*.md`

Override:
- Set `AGENTWORLD_PROMPT_DIR` to another prompt directory.
- If a file is missing in the override directory, the loader falls back to this built-in directory.

Notes:
- Owner prompts are templates and may reference shared guide fragments.
- Curator-applied base-prompt supplements are attached per agent through metadata and are composed between the base prompt and the experience layer.
- Prompt packs are direct-injection behavior layers for reusable runtime rules such as source-ref protocol or tool memory.
- Built-in prompt packs can be attached by default per agent role; project-level prompt-pack refs can be added later through metadata without changing the base prompt file.
- Active experience packs are attached per agent through metadata and are composed between the base prompt supplement and the project prompt patch.
- Managed preset specialists such as `historical_consultant` and `faction_designer` now load from `specialists/*.md` instead of Python string literals.
- Runtime skills are a controlled knowledge surface for agents, not general filesystem access.
- Novel-writing runtime agents do not get `read_file`, `run_bash`, or `run_python` by default.
- In the current runtime:
- owner agents can use `read_skill` and `list_skills`
- specialist agents can use `read_skill`
- `read_skill("skill_name")` reads `SKILL.md`
- `read_skill("skill_name/filename")` reads a top-level file in that runtime skill directory
- Conversation/source protocol:
- agents may append `[[REFS]] ... [[/REFS]]` blocks as visible reference labels
- agents may append `[[TRACE]] ... [[/TRACE]]` blocks as internal control hints
- runtime display and history-building currently strip `TRACE` blocks from normal human/agent views while preserving `REFS`
