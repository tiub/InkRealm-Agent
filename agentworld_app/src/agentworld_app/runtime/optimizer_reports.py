from __future__ import annotations

from typing import Any, Mapping

OPTIMIZER_REPORT_METADATA_KEY = "optimizer_report"
OPTIMIZER_REPORT_UPDATED_AT_METADATA_KEY = "optimizer_report_updated_at"
OPTIMIZER_REPORT_SOURCE_METADATA_KEY = "optimizer_report_source"


def extract_optimizer_report(metadata: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if metadata is None:
        return None
    report = metadata.get(OPTIMIZER_REPORT_METADATA_KEY)
    if not isinstance(report, dict):
        return None
    return dict(report)


__all__ = [
    "OPTIMIZER_REPORT_METADATA_KEY",
    "OPTIMIZER_REPORT_SOURCE_METADATA_KEY",
    "OPTIMIZER_REPORT_UPDATED_AT_METADATA_KEY",
    "extract_optimizer_report",
]
