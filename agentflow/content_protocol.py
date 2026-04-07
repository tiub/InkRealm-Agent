from __future__ import annotations

import re

REFS_BLOCK_NAME = "REFS"
TRACE_BLOCK_NAME = "TRACE"


def _compiled_block_pattern(block_name: str, *, allow_unclosed_tail: bool) -> re.Pattern[str]:
    normalized = re.escape(str(block_name or "").strip().upper())
    if allow_unclosed_tail:
        return re.compile(
            rf"(?is)(?:^|\n)\s*\[\[{normalized}\]\]\s*[\r\n]?[\s\S]*?(?:[\r\n]\s*\[\[/{normalized}\]\]|$)"
        )
    return re.compile(rf"(?is)(?:^|\n)\s*\[\[{normalized}\]\]\s*[\r\n]?[\s\S]*?[\r\n]\s*\[\[/{normalized}\]\]")


TRACE_BLOCK_RE = _compiled_block_pattern(TRACE_BLOCK_NAME, allow_unclosed_tail=True)


def strip_protocol_blocks(text: str, *, block_names: list[str] | tuple[str, ...]) -> str:
    normalized = str(text or "")
    if not normalized or not block_names:
        return normalized

    filtered = normalized
    for block_name in block_names:
        pattern = _compiled_block_pattern(block_name, allow_unclosed_tail=True)
        filtered = pattern.sub("", filtered)

    # Collapse only repeated blank lines introduced by block stripping.
    filtered = re.sub(r"\n{3,}", "\n\n", filtered)
    return filtered.strip()


def strip_hidden_trace_blocks(text: str) -> str:
    return strip_protocol_blocks(str(text or ""), block_names=[TRACE_BLOCK_NAME])


def contains_protocol_block(text: str, block_name: str) -> bool:
    if not str(text or "").strip():
        return False
    pattern = _compiled_block_pattern(block_name, allow_unclosed_tail=False)
    return pattern.search(str(text)) is not None


__all__ = [
    "REFS_BLOCK_NAME",
    "TRACE_BLOCK_NAME",
    "contains_protocol_block",
    "strip_hidden_trace_blocks",
    "strip_protocol_blocks",
]
