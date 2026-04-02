from __future__ import annotations

from hashlib import sha1
import json
from typing import Any, Mapping, Sequence
from uuid import uuid4

from ..runtime.base_prompt_supplements import build_base_prompt_supplement

BASE_PROMPT_REVIEWS_METADATA_KEY = "base_prompt_reviews"

_VALID_REVIEW_STATUSES = {"pending_review", "applied", "rejected"}


def _non_empty_strings(values: Sequence[Any]) -> list[str]:
    items: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = str(value or "").strip()
        if not text or text in seen:
            continue
        items.append(text)
        seen.add(text)
    return items


def _proposal_signature(
    *,
    summary: str,
    source_families: Sequence[str],
    recommendation_summaries: Sequence[str],
    suggested_prompt_lines: Sequence[str],
) -> str:
    payload = {
        "summary": summary.strip(),
        "source_families": _non_empty_strings(source_families),
        "recommendation_summaries": _non_empty_strings(recommendation_summaries),
        "suggested_prompt_lines": _non_empty_strings(suggested_prompt_lines),
    }
    return sha1(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def normalize_base_prompt_review(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, Mapping):
        return None
    proposal_id = str(item.get("proposal_id") or "").strip()
    status = str(item.get("status") or "").strip()
    if not proposal_id or status not in _VALID_REVIEW_STATUSES:
        return None
    return {
        "proposal_id": proposal_id,
        "signature": str(item.get("signature") or "").strip() or proposal_id,
        "layer": str(item.get("layer") or "base_prompt_review").strip() or "base_prompt_review",
        "status": status,
        "summary": str(item.get("summary") or "").strip(),
        "reason": str(item.get("reason") or "").strip() or None,
        "source_families": _non_empty_strings(item.get("source_families") or []),
        "source_family_labels": _non_empty_strings(item.get("source_family_labels") or []),
        "recommendation_summaries": _non_empty_strings(item.get("recommendation_summaries") or []),
        "suggested_prompt_lines": _non_empty_strings(item.get("suggested_prompt_lines") or []),
        "selected_prompt_lines": _non_empty_strings(item.get("selected_prompt_lines") or []),
        "applied_prompt_lines": _non_empty_strings(item.get("applied_prompt_lines") or []),
        "applied_patch_text": str(item.get("applied_patch_text") or "").strip() or None,
        "created_at": str(item.get("created_at") or "").strip() or None,
        "updated_at": str(item.get("updated_at") or "").strip() or None,
        "optimized_at": str(item.get("optimized_at") or "").strip() or None,
        "reviewed_at": str(item.get("reviewed_at") or "").strip() or None,
        "optimizer_source": str(item.get("optimizer_source") or "").strip() or None,
        "review_source": str(item.get("review_source") or "").strip() or None,
        "review_note": str(item.get("review_note") or "").strip() or None,
    }


def extract_base_prompt_reviews(metadata: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    if metadata is None:
        return []
    value = metadata.get(BASE_PROMPT_REVIEWS_METADATA_KEY)
    if not isinstance(value, list):
        return []
    items = [normalize_base_prompt_review(item) for item in value]
    return [item for item in items if item is not None]


def stage_base_prompt_reviews(
    *,
    metadata: Mapping[str, Any] | None,
    optimizer_report: Mapping[str, Any] | None,
    optimized_at: str,
    optimizer_source: str,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    existing_reviews = extract_base_prompt_reviews(metadata)
    if not isinstance(optimizer_report, Mapping):
        return existing_reviews, dict(optimizer_report) if isinstance(optimizer_report, dict) else None

    staged_reviews = [dict(item) for item in existing_reviews]
    pending_by_signature = {
        item["signature"]: item
        for item in staged_reviews
        if item.get("status") == "pending_review" and item.get("signature")
    }
    updated_report = dict(optimizer_report)
    updated_proposals: list[dict[str, Any]] = []

    for raw_proposal in list(updated_report.get("layer_proposals") or []):
        if not isinstance(raw_proposal, dict):
            continue
        proposal = dict(raw_proposal)
        if str(proposal.get("layer") or "").strip() != "base_prompt_review":
            updated_proposals.append(proposal)
            continue

        source_families = _non_empty_strings(proposal.get("source_families") or [])
        recommendation_summaries = _non_empty_strings(proposal.get("recommendation_summaries") or [])
        summary = str(proposal.get("summary") or "").strip()
        suggested_prompt_lines = _non_empty_strings(proposal.get("candidate_prompt_lines") or [])
        if not suggested_prompt_lines:
            suggested_prompt_lines = recommendation_summaries

        signature = _proposal_signature(
            summary=summary,
            source_families=source_families,
            recommendation_summaries=recommendation_summaries,
            suggested_prompt_lines=suggested_prompt_lines,
        )
        existing_review = pending_by_signature.get(signature)
        if existing_review is None:
            existing_review = {
                "proposal_id": f"base-prompt-review-{uuid4().hex[:12]}",
                "signature": signature,
                "layer": "base_prompt_review",
                "status": "pending_review",
                "summary": summary,
                "reason": str(proposal.get("reason") or "").strip() or None,
                "source_families": source_families,
                "source_family_labels": _non_empty_strings(proposal.get("source_family_labels") or []),
                "recommendation_summaries": recommendation_summaries,
                "suggested_prompt_lines": suggested_prompt_lines,
                "selected_prompt_lines": suggested_prompt_lines,
                "applied_prompt_lines": [],
                "applied_patch_text": None,
                "created_at": optimized_at,
                "updated_at": optimized_at,
                "optimized_at": optimized_at,
                "reviewed_at": None,
                "optimizer_source": optimizer_source.strip() or None,
                "review_source": None,
                "review_note": None,
            }
            staged_reviews.append(existing_review)
            pending_by_signature[signature] = existing_review
        else:
            existing_review["summary"] = summary
            existing_review["reason"] = str(proposal.get("reason") or "").strip() or existing_review.get("reason")
            existing_review["source_families"] = source_families
            existing_review["source_family_labels"] = _non_empty_strings(proposal.get("source_family_labels") or [])
            existing_review["recommendation_summaries"] = recommendation_summaries
            existing_review["suggested_prompt_lines"] = suggested_prompt_lines
            if not existing_review.get("selected_prompt_lines"):
                existing_review["selected_prompt_lines"] = suggested_prompt_lines
            existing_review["updated_at"] = optimized_at
            existing_review["optimized_at"] = optimized_at
            existing_review["optimizer_source"] = optimizer_source.strip() or existing_review.get("optimizer_source")

        proposal["review_proposal_id"] = existing_review["proposal_id"]
        proposal["review_status"] = existing_review["status"]
        proposal["candidate_prompt_lines"] = list(existing_review["suggested_prompt_lines"])
        proposal["selected_prompt_lines"] = list(existing_review["selected_prompt_lines"])
        updated_proposals.append(proposal)

    updated_report["layer_proposals"] = updated_proposals
    return staged_reviews, updated_report


def review_base_prompt_proposal(
    reviews: Sequence[Mapping[str, Any]],
    *,
    proposal_id: str,
    decision: str,
    prompt_lines: Sequence[str],
    note: str,
    reviewed_at: str,
    review_source: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    normalized_decision = str(decision or "").strip().lower()
    if normalized_decision not in {"apply", "reject"}:
        raise ValueError("Unsupported base-prompt review decision.")

    updated_reviews = [dict(item) for item in reviews]
    target: dict[str, Any] | None = None
    for item in updated_reviews:
        if str(item.get("proposal_id") or "").strip() == proposal_id:
            target = item
            break
    if target is None:
        raise ValueError(f"Unknown base-prompt proposal: {proposal_id}")
    if str(target.get("status") or "").strip() != "pending_review":
        raise ValueError("This base-prompt proposal is no longer pending review.")

    normalized_prompt_lines = _non_empty_strings(prompt_lines)
    if normalized_decision == "apply" and not normalized_prompt_lines:
        raise ValueError("At least one base-prompt line must be selected when applying a proposal.")

    target["status"] = "applied" if normalized_decision == "apply" else "rejected"
    target["selected_prompt_lines"] = normalized_prompt_lines
    target["applied_prompt_lines"] = normalized_prompt_lines if normalized_decision == "apply" else []
    target["applied_patch_text"] = (
        build_base_prompt_supplement(prompt_lines=normalized_prompt_lines, curator_note=note)
        if normalized_decision == "apply"
        else None
    )
    target["review_note"] = str(note or "").strip() or None
    target["review_source"] = str(review_source or "").strip() or None
    target["reviewed_at"] = reviewed_at
    target["updated_at"] = reviewed_at
    return updated_reviews, target


def apply_base_prompt_review_to_report(
    optimizer_report: Mapping[str, Any] | None,
    *,
    review_item: Mapping[str, Any],
) -> dict[str, Any] | None:
    if not isinstance(optimizer_report, Mapping):
        return dict(optimizer_report) if isinstance(optimizer_report, dict) else None

    updated_report = dict(optimizer_report)
    updated_proposals: list[dict[str, Any]] = []
    target_layer = str(review_item.get("layer") or "base_prompt_review").strip() or "base_prompt_review"
    target_status = str(review_item.get("status") or "").strip()
    target_proposal_id = str(review_item.get("proposal_id") or "").strip()
    reviewed_at = str(review_item.get("reviewed_at") or "").strip() or None
    selected_prompt_lines = _non_empty_strings(review_item.get("selected_prompt_lines") or [])
    applied_prompt_lines = _non_empty_strings(review_item.get("applied_prompt_lines") or [])
    review_note = str(review_item.get("review_note") or "").strip() or None
    applied_patch_text = str(review_item.get("applied_patch_text") or "").strip() or None

    for raw_proposal in list(updated_report.get("layer_proposals") or []):
        if not isinstance(raw_proposal, dict):
            continue
        proposal = dict(raw_proposal)
        if str(proposal.get("review_proposal_id") or "").strip() == target_proposal_id:
            proposal["review_status"] = target_status
            proposal["selected_prompt_lines"] = selected_prompt_lines
            proposal["candidate_prompt_lines"] = _non_empty_strings(
                review_item.get("suggested_prompt_lines") or proposal.get("candidate_prompt_lines") or []
            )
            if target_status == "applied":
                proposal["status"] = "applied"
                proposal["applied_at"] = reviewed_at
                proposal["applied_artifact"] = "base_prompt_supplement"
                proposal["applied_prompt_lines"] = applied_prompt_lines
                proposal["applied_patch_text"] = applied_patch_text
                proposal.pop("hold_reason", None)
            elif target_status == "rejected":
                proposal["status"] = "rejected"
                proposal["hold_reason"] = review_note or "Curator rejected this base-prompt proposal."
        updated_proposals.append(proposal)

    updated_report["layer_proposals"] = updated_proposals
    execution_summary = updated_report.get("execution_summary")
    if isinstance(execution_summary, dict):
        applied_layers = _non_empty_strings(execution_summary.get("applied_layers") or [])
        held_layers = _non_empty_strings(execution_summary.get("held_layers") or [])
        review_required_layers = [
            layer for layer in _non_empty_strings(execution_summary.get("review_required_layers") or []) if layer != target_layer
        ]
        if target_status == "applied" and target_layer not in applied_layers:
            applied_layers.append(target_layer)
        if target_status == "rejected" and target_layer not in held_layers:
            held_layers.append(target_layer)
        execution_summary["applied_layers"] = applied_layers
        execution_summary["held_layers"] = held_layers
        execution_summary["review_required_layers"] = review_required_layers
        updated_report["execution_summary"] = execution_summary
    return updated_report


__all__ = [
    "BASE_PROMPT_REVIEWS_METADATA_KEY",
    "apply_base_prompt_review_to_report",
    "extract_base_prompt_reviews",
    "review_base_prompt_proposal",
    "stage_base_prompt_reviews",
]
