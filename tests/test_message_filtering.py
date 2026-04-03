from agentflow.llm.base import BaseLLM, ChatMessage, MessageRole


def test_base_llm_convert_messages_skips_blank_entries():
    converted = BaseLLM._convert_messages(
        [
            ChatMessage(role=MessageRole.SYSTEM, content="system prompt"),
            ChatMessage(role=MessageRole.USER, content="   "),
            ChatMessage(role=MessageRole.ASSISTANT, content="\n\t"),
            ChatMessage(role=MessageRole.USER, content="继续推进"),
        ]
    )

    assert converted == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "继续推进"},
    ]
