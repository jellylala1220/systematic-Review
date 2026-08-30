#!/usr/bin/env python3
"""Build a PDF/markdown download tracker for PRISMA v2 core candidates.

This tracker is only an operational checklist for retrieving full texts. It
does not change screening decisions, method-family labels, or PRISMA counts.
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED = PROJECT_ROOT / "data" / "processed" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"
FULL_TEXT_DIR = PROJECT_ROOT / "data" / "full_text"
PDF_DIR = FULL_TEXT_DIR / "pdfs"
MARKDOWN_DIR = FULL_TEXT_DIR / "markdowns"

FULL_TEXT_WORKLIST = PROCESSED / "full_text_eligibility_worklist_prisma_v2.csv"
TRACKER_CSV = PROCESSED / "pdf_download_tracker_core_226_prisma_v2.csv"
TRACKER_XLSX = PROCESSED / "pdf_download_tracker_core_226_prisma_v2.xlsx"
VALIDATION_MD = LOGS / "pdf_download_tracker_core_226_validation_prisma_v2.md"


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def priority_rank(row: dict[str, str]) -> tuple[int, str]:
    if clean(row.get("near_duplicate_manual_check_required")) == "yes":
        return 1, "P0_duplicate_group_check_before_download"
    if clean(row.get("medium_low_confidence_manual_check_required")) == "yes":
        return 2, "P1_medium_low_confidence_check"
    ft_priority = clean(row.get("full_text_review_priority"))
    if ft_priority == "FT1_extract_exact_equation_and_modified_terms":
        return 3, "P2_equation_extraction_priority"
    if ft_priority == "FT2_check_calibration_parameters_data_and_metrics":
        return 4, "P3_calibration_metrics_priority"
    if ft_priority == "FT3_check_theoretical_property_and_function_assumptions":
        return 5, "P4_theory_assumption_priority"
    return 6, "P5_boundary_or_general_full_text_check"


def build_tracker() -> pd.DataFrame:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    MARKDOWN_DIR.mkdir(parents=True, exist_ok=True)
    worklist = pd.read_csv(FULL_TEXT_WORKLIST, dtype=str).fillna("")
    rows = []
    generated_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    for raw in worklist.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        rank, label = priority_rank(row)
        expected_pdf = clean(row.get("expected_pdf_filename")) or f"{row.get('primary_review_record_id')}.pdf"
        expected_md = clean(row.get("expected_markdown_filename")) or f"{row.get('primary_review_record_id')}.md"
        rows.append(
            {
                "download_order": rank,
                "download_priority": label,
                "study_id": row.get("study_id", ""),
                "primary_review_record_id": row.get("primary_review_record_id", ""),
                "assistant_pre_full_text_decision": row.get("assistant_pre_full_text_decision", ""),
                "assistant_pre_full_text_confidence": row.get("assistant_pre_full_text_confidence", ""),
                "full_text_review_priority": row.get("full_text_review_priority", ""),
                "near_duplicate_group_candidate_id": row.get("near_duplicate_group_candidate_id", ""),
                "near_duplicate_manual_check_required": row.get("near_duplicate_manual_check_required", ""),
                "medium_low_confidence_manual_check_required": row.get("medium_low_confidence_manual_check_required", ""),
                "title": row.get("title", ""),
                "authors": row.get("authors", ""),
                "year": row.get("year", ""),
                "venue": row.get("venue", ""),
                "doi": row.get("doi", ""),
                "source_pools": row.get("source_pools", ""),
                "source_databases": row.get("source_databases", ""),
                "expected_pdf_filename": expected_pdf,
                "expected_pdf_path": str(PDF_DIR / expected_pdf),
                "expected_markdown_filename": expected_md,
                "expected_markdown_path": str(MARKDOWN_DIR / expected_md),
                "pdf_file_available": row.get("pdf_file_available", ""),
                "markdown_file_available": row.get("markdown_file_available", ""),
                "full_text_retrieval_status": row.get("full_text_retrieval_status", ""),
                "full_text_eligibility_status": row.get("full_text_eligibility_status", ""),
                "full_text_reviewer_question": row.get("full_text_reviewer_question", ""),
                "abstract_evidence_terms_or_short_phrase": row.get("abstract_evidence_terms_or_short_phrase", ""),
                "abstract_for_screening": row.get("abstract_for_screening", ""),
                "keywords_for_screening": row.get("keywords_for_screening", ""),
                "manual_pdf_download_status": "",
                "manual_pdf_source_or_url": "",
                "manual_pdf_downloaded_by": "",
                "manual_pdf_downloaded_at": "",
                "manual_markdown_created_status": "",
                "manual_markdown_created_by": "",
                "manual_markdown_created_at": "",
                "manual_download_notes": "",
                "tracker_status": "download_tracker_only_no_screening_decision",
                "tracker_generated_by": "ai_screening_assistant",
                "tracker_model_or_tool": "codex",
                "tracker_generated_at": generated_at,
            }
        )
    tracker = pd.DataFrame(rows)
    tracker["_year"] = pd.to_numeric(tracker["year"], errors="coerce").fillna(9999)
    tracker = tracker.sort_values(["download_order", "_year", "primary_review_record_id"]).drop(columns=["_year"])
    tracker.insert(0, "download_queue_position", range(1, len(tracker) + 1))
    return tracker


def write_outputs() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    tracker = build_tracker()
    tracker.to_csv(TRACKER_CSV, index=False)
    with pd.ExcelWriter(TRACKER_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "Operational checklist for downloading PDFs/markdowns for the 226 AI core candidates."},
                {"item": "status", "value": "No screening decisions or PRISMA counts are changed."},
                {"item": "records", "value": len(tracker)},
                {"item": "target_pdf_folder", "value": str(PDF_DIR)},
                {"item": "target_markdown_folder", "value": str(MARKDOWN_DIR)},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        tracker.to_excel(writer, sheet_name="pdf_download_tracker_226", index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    validate(tracker)


def validate(tracker: pd.DataFrame) -> None:
    errors = []
    if len(tracker) != 226:
        errors.append(f"tracker rows {len(tracker)} != 226")
    if tracker["primary_review_record_id"].duplicated().any():
        errors.append("primary_review_record_id is not unique")
    for col in [
        "manual_pdf_download_status",
        "manual_pdf_source_or_url",
        "manual_pdf_downloaded_by",
        "manual_pdf_downloaded_at",
        "manual_markdown_created_status",
        "manual_markdown_created_by",
        "manual_markdown_created_at",
        "manual_download_notes",
    ]:
        if tracker[col].astype(str).str.strip().ne("").any():
            errors.append(f"manual field is not blank: {col}")
    if tracker["tracker_status"].ne("download_tracker_only_no_screening_decision").any():
        errors.append("tracker_status contains unexpected values")
    if not TRACKER_CSV.exists() or not TRACKER_XLSX.exists():
        errors.append("tracker output missing")

    lines = [
        "# PDF Download Tracker Validation",
        "",
        f"- Tracker rows: {len(tracker)}",
        f"- PDF folder: `{PDF_DIR.relative_to(PROJECT_ROOT)}`",
        f"- Markdown folder: `{MARKDOWN_DIR.relative_to(PROJECT_ROOT)}`",
        f"- Tracker CSV: `{TRACKER_CSV.relative_to(PROJECT_ROOT)}`",
        f"- Tracker workbook: `{TRACKER_XLSX.relative_to(PROJECT_ROOT)}`",
        "- Screening decisions changed: no",
        "- Final human-verified PRISMA counts generated: no",
        "",
    ]
    if errors:
        lines.append("## FAIL")
        lines.extend(f"- {error}" for error in errors)
    else:
        lines.append("## PASS")
        lines.extend(
            [
                "- Tracker covers all 226 core candidates.",
                "- Manual download fields are blank.",
                "- This output is only a retrieval checklist.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("PDF download tracker validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    write_outputs()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
