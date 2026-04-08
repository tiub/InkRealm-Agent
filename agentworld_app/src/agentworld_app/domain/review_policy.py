from __future__ import annotations

from typing import Any


REVIEW_POLICY_METADATA_KEY = "review_policy"
DEFAULT_REVIEW_POLICY = {
    "granularity": "per_item",
    "trigger": "manual",
}
REVIEW_POLICY_GRANULARITY_ENUM = ("per_item", "per_room")
REVIEW_POLICY_TRIGGER_ENUM = ("manual", "auto")


def normalize_review_policy(raw: Any) -> dict[str, str]:
    base = dict(DEFAULT_REVIEW_POLICY)
    if not isinstance(raw, dict):
        return base

    granularity = str(raw.get("granularity") or "").strip()
    if granularity in REVIEW_POLICY_GRANULARITY_ENUM:
        base["granularity"] = granularity

    trigger = str(raw.get("trigger") or "").strip()
    if trigger in REVIEW_POLICY_TRIGGER_ENUM:
        base["trigger"] = trigger

    return base


def read_review_policy(metadata: dict[str, Any] | None) -> dict[str, str]:
    if not isinstance(metadata, dict):
        return dict(DEFAULT_REVIEW_POLICY)
    return normalize_review_policy(metadata.get(REVIEW_POLICY_METADATA_KEY))


def merge_review_policy(
    *,
    current_metadata: dict[str, Any] | None,
    granularity: str | None = None,
    trigger: str | None = None,
) -> dict[str, str]:
    current = read_review_policy(current_metadata)
    payload = dict(current)
    if granularity is not None:
        payload["granularity"] = granularity
    if trigger is not None:
        payload["trigger"] = trigger
    return normalize_review_policy(payload)


__all__ = [
    "DEFAULT_REVIEW_POLICY",
    "REVIEW_POLICY_GRANULARITY_ENUM",
    "REVIEW_POLICY_METADATA_KEY",
    "REVIEW_POLICY_TRIGGER_ENUM",
    "merge_review_policy",
    "normalize_review_policy",
    "read_review_policy",
]
