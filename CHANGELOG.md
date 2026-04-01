# Changelog

## 2026-03-29

- Closed the core `Agent -> tool -> callback -> Agent` loop.
- Standardized `CALL` packet metadata such as `requester`, `tool_name`, and `tool_call_id`.
- Reworked message building so LLM history is reconstructed from chain packets.
- Changed `MemoryPlugin` to store lightweight memory notes instead of full history payloads in metadata.
- Added structured aggregation output for `AllModelPlugin`.
- Hardened `InfoPacket` immutability for nested structures.
- Changed `InfoManager.save()` to append-only insert semantics.
- Added workspace-level plugin cloning and shared memory-manager binding.
- Expanded tests and added runnable examples.
- Added configurable builtin processors for file IO, shell, Python execution, history, skills, and agent creation.
- Added `AgentSpec` serialization/deserialization and workspace-driven agent creation/export.
- Added builtin argument extraction from standard `CALL.arguments` payloads.
- Added lightweight call-argument type coercion for common scalar and list parameters.
- Preserved error packets through callback routing so failed tool calls can flow back to callers.
- Added `force_tool_choice_on_first_turn` for more reliable live-model tool-calling demos.
- Added SDK debug helpers: `format_chain_trace`, `get_chain_packets`, and `chain_packets_to_dicts`.
- Added real-model demos for builtin project assistants and integrated multi-agent planning.
- Added `examples/official_sdk_demo.py` as the official minimal getting-started example.
- Added `docs/QUICKSTART.md` for human onboarding.
- Added `docs/AI_GUIDE.md` as an AI-oriented operational guide for building with the library.
