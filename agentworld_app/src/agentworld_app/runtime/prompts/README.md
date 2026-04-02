# Prompt Layout

`agentworld_app/src/agentworld_app/runtime/prompts/` stores the default runtime prompt files.

Layout:
- Built-in owners and shared agents: `world_spirit_agent.md`, `outline_agent.md`, `director_agent.md`, `chapter_writer_agent.md`, `user_proxy_agent.md`, `acceptance_reviewer_agent.md`
- Shared guide fragments: `owner_coordination_guide.md`, `owner_staffing_guide.md`
- Base-prompt supplement template: `base_prompt_review_patch.md`
- Experience-layer template: `experience_layer.md`
- Reusable experience packs: `experience/*.md`
- Fallback templates: `registered_owner_fallback.md`, `registered_specialist_fallback.md`
- Managed preset specialists: `specialists/*.md`

Override:
- Set `AGENTWORLD_PROMPT_DIR` to another prompt directory.
- If a file is missing in the override directory, the loader falls back to this built-in directory.

Notes:
- Owner prompts are templates and may reference shared guide fragments.
- Curator-applied base-prompt supplements are attached per agent through metadata and are composed between the base prompt and the experience layer.
- Active experience packs are attached per agent through metadata and are composed between the base prompt supplement and the project prompt patch.
- Managed preset specialists such as `historical_consultant` and `faction_designer` now load from `specialists/*.md` instead of Python string literals.
