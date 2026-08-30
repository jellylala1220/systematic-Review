#!/usr/bin/env python3
"""Consolidate six AI-assisted local Markdown extraction packets for confirmation.

The consolidated workbook is a review aid only. It preserves blank
lead-reviewer confirmation fields and does not modify formal evidence-layer or
PRISMA outputs.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
EXTRACTED = ROOT / "data" / "extracted" / "prisma_v2"
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
CORE_A_MATRIX = EXTRACTED / "validated_core_A_extraction_matrix_prisma_v2.csv"
MERGED_REGISTER = EXTRACTED / "merged_full_text_assessment_register_prisma_v2.csv"
OUTPUT = EXTRACTED / "lead_reviewer_local_markdown_coreA_evidence_confirmation_workbook_prisma_v2.csv"
SUMMARY = TABLES / "local_markdown_coreA_ai_recommendation_summary_prisma_v2.csv"
VALIDATION = LOGS / "local_markdown_coreA_ai_extraction_consolidation_validation_prisma_v2.md"
PACKETS = [
    EXTRACTED / f"ai_assisted_core_A_extraction_batch{number:02d}_model_evolution_prisma_v2.csv"
    for number in range(1, 7)
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    sources = (CORE_A_MATRIX, MERGED_REGISTER)
    before = {str(path.relative_to(ROOT)): sha256(path) for path in sources}
    frames = []
    for batch_no, path in enumerate(PACKETS, start=1):
        if not path.exists():
            raise FileNotFoundError(f"Missing extraction packet: {path}")
        frame = pd.read_csv(path, keep_default_na=False)
        frame.insert(0, "extraction_batch", f"batch_{batch_no:02d}")
        frames.append(frame)
    consolidated = pd.concat(frames, ignore_index=True)
    if len(consolidated) != 71:
        raise ValueError(f"Expected 71 local Markdown packet rows; got {len(consolidated)}.")
    if not consolidated["review_record_id"].is_unique:
        raise ValueError("Consolidated packets contain duplicate review_record_id values.")
    matrix = pd.read_csv(CORE_A_MATRIX, keep_default_na=False)
    local_ids = set(
        matrix.loc[matrix["full_text_access_mode"] == "local_pdf_markdown_available", "review_record_id"]
    )
    if set(consolidated["review_record_id"]) != local_ids:
        missing = sorted(local_ids - set(consolidated["review_record_id"]))
        unexpected = sorted(set(consolidated["review_record_id"]) - local_ids)
        raise ValueError(f"Packet coverage differs from local Core A set; missing={missing}; unexpected={unexpected}.")
    lead_columns = [column for column in consolidated.columns if column.startswith("lead_reviewer_")]
    if consolidated[lead_columns].replace("", pd.NA).notna().any().any():
        raise RuntimeError("Lead-reviewer confirmation fields must remain blank in consolidated workbook.")
    consolidated.insert(1, "confirmation_order", range(1, len(consolidated) + 1))
    consolidated.to_csv(OUTPUT, index=False, encoding="utf-8-sig")
    summary = (
        consolidated.groupby(["extraction_batch", "ai_recommended_evidence_layer_after_full_text_read"])
        .size()
        .reset_index(name="records")
    )
    overall = (
        consolidated.groupby("ai_recommended_evidence_layer_after_full_text_read")
        .size()
        .reset_index(name="records")
    )
    overall.insert(0, "extraction_batch", "all_local_markdown_batches")
    summary = pd.concat([summary, overall], ignore_index=True)
    summary["interpretation"] = "AI full-text recommendation only; lead-reviewer confirmation required"
    summary.to_csv(SUMMARY, index=False, encoding="utf-8-sig")
    after = {str(path.relative_to(ROOT)): sha256(path) for path in sources}
    if before != after:
        raise RuntimeError("Formal evidence source changed during consolidation.")
    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    overall_lines = "\n".join(
        f"- `{row.ai_recommended_evidence_layer_after_full_text_read}`: {row.records}"
        for row in overall.itertuples(index=False)
    )
    VALIDATION.write_text(
        "# Local Markdown Core A AI Extraction Consolidation Validation\n\n"
        f"- Generated: `{timestamp}`\n"
        "- Purpose: provide one lead-reviewer confirmation workbook for the six local Markdown extraction packets.\n"
        f"- Rows: `{len(consolidated)}`; unique `review_record_id`: `{consolidated['review_record_id'].nunique()}`.\n"
        "- Coverage: exactly the `71` local-Markdown records in the current Core A working matrix.\n"
        "- Status: AI-assisted extraction recommendations only; the workbook is not a final eligibility decision register.\n"
        "- Lead-reviewer confirmation columns: blank by construction.\n"
        "- Formal Core A matrix and merged assessment register checksums: unchanged during consolidation.\n\n"
        "## Overall AI Recommendation Distribution\n\n"
        f"{overall_lines}\n\n"
        "These quantities are not final Core A counts and must not be used in the PRISMA included-studies box until confirmed by the lead reviewer.\n",
        encoding="utf-8",
    )
    print(f"consolidated={OUTPUT};rows={len(consolidated)}")
    print(f"summary={SUMMARY}")
    print(f"validation={VALIDATION}")


if __name__ == "__main__":
    main()
