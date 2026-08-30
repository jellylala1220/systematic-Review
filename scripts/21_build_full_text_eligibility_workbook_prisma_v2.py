#!/usr/bin/env python3
"""Build PRISMA v2 full-text eligibility workbook and retrieval manifest.

This script prepares the next review phase for the BPR/VDF systematic review.
It does not download full text, does not mark any record as human verified, and
does not generate final included counts.
"""

from __future__ import annotations

import argparse
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA = PROJECT_ROOT / "data"
PROCESSED = DATA / "processed" / "prisma_v2"
EXTRACTED = DATA / "extracted" / "prisma_v2"
FULL_TEXT = DATA / "full_text"
PDF_DIR = FULL_TEXT / "pdfs"
MARKDOWN_DIR = FULL_TEXT / "markdowns"
TABLES = PROJECT_ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"

METHOD_MATRIX = EXTRACTED / "core_abstract_method_review_matrix_prisma_v2.csv"
NEAR_DUPLICATES = LOGS / "core_near_duplicate_audit_prisma_v2.csv"
CORE_AUDIT = LOGS / "core_candidate_deep_audit_prisma_v2.csv"

ELIGIBILITY_CSV = PROCESSED / "full_text_eligibility_worklist_prisma_v2.csv"
ELIGIBILITY_XLSX = PROCESSED / "full_text_eligibility_workbook_prisma_v2.xlsx"
RETRIEVAL_MANIFEST_CSV = LOGS / "full_text_retrieval_manifest_prisma_v2.csv"
RETRIEVAL_MANIFEST_XLSX = LOGS / "full_text_retrieval_manifest_prisma_v2.xlsx"
SUMMARY_CSV = TABLES / "full_text_eligibility_preparation_summary_prisma_v2.csv"
VALIDATION_MD = LOGS / "full_text_eligibility_preparation_validation_prisma_v2.md"

ALLOWED_PRE_DECISIONS = {
    "include_core_A_original_method",
    "include_core_B_method_evidence",
}
ALLOWED_STATUS = {"full_text_not_retrieved"}
ALLOWED_ELIGIBILITY_STATUS = {"pending_full_text"}


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def ascii_slug(text: str, max_len: int = 60) -> str:
    text = clean(text).lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return (text[:max_len].rstrip("_") or "untitled")


def duplicate_membership() -> dict[str, tuple[str, str]]:
    if not NEAR_DUPLICATES.exists():
        return {}
    df = pd.read_csv(NEAR_DUPLICATES, dtype=str).fillna("")
    members: dict[str, set[str]] = defaultdict(set)
    for row in df.to_dict("records"):
        group = clean(row.get("duplicate_group_candidate_id", ""))
        a = clean(row.get("record_id_a", ""))
        b = clean(row.get("record_id_b", ""))
        if group and a and b:
            members[group].update([a, b])
    out: dict[str, tuple[str, str]] = {}
    for group, ids in members.items():
        joined = ";".join(sorted(ids))
        for rid in ids:
            out[rid] = (group, joined)
    return out


def retrieval_status(path: Path) -> str:
    return "yes" if path.exists() and path.is_file() else "no"


def eligibility_reason_prompt(decision: str) -> str:
    if decision == "include_core_A_original_method":
        return (
            "At full text, include only if the paper presents a new/modified BPR/VDF/link-performance/road-impedance "
            "function, changes parameters/capacity/VOC/variables, or formulates a reusable method family."
        )
    return (
        "At full text, include as Core B only if calibration, validation, comparison, uncertainty, transferability, "
        "or theoretical evidence is methodologically informative beyond a one-off application."
    )


def build_worklist() -> pd.DataFrame:
    matrix = pd.read_csv(METHOD_MATRIX, dtype=str).fillna("")
    dup_map = duplicate_membership()
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows = []
    for raw in matrix.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        rid = row.get("primary_review_record_id", "")
        study_id = row.get("study_id", "")
        year = row.get("year", "") or "no_year"
        slug = ascii_slug(row.get("title", ""))
        stem = f"{study_id}_{rid}_{year}_{slug}"
        pdf_path = PDF_DIR / f"{stem}.pdf"
        md_path = MARKDOWN_DIR / f"{stem}.md"
        dup_group, dup_members = dup_map.get(rid, ("", ""))
        pre_decision = row.get("assistant_abstract_core_decision", "")
        priority = row.get("full_text_review_priority", "")
        confidence = row.get("core_audit_confidence", "")
        duplicate_flag = "yes" if dup_group else "no"
        medium_low_flag = "yes" if confidence in {"medium", "low"} else "no"

        if duplicate_flag == "yes":
            retrieval_priority = "R0_duplicate_group_verify_before_counting"
        elif confidence == "low":
            retrieval_priority = "R1_low_confidence_retrieve_first"
        elif confidence == "medium":
            retrieval_priority = "R2_medium_confidence_retrieve_first"
        elif priority == "FT1_extract_exact_equation_and_modified_terms":
            retrieval_priority = "R3_core_equation_retrieve"
        elif priority == "FT2_check_calibration_parameters_data_and_metrics":
            retrieval_priority = "R4_calibration_validation_retrieve"
        else:
            retrieval_priority = "R5_standard_core_retrieve"

        out = {
            "study_id": study_id,
            "primary_review_record_id": rid,
            "duplicate_record_ids": row.get("duplicate_record_ids", ""),
            "duplicate_record_count": row.get("duplicate_record_count", ""),
            "near_duplicate_group_candidate_id": dup_group,
            "near_duplicate_group_members": dup_members,
            "near_duplicate_manual_check_required": duplicate_flag,
            "title": row.get("title", ""),
            "authors": row.get("authors", ""),
            "year": row.get("year", ""),
            "venue": row.get("venue", ""),
            "doi": row.get("doi", ""),
            "source_pools": row.get("source_pools", ""),
            "source_databases": row.get("source_databases", ""),
            "assistant_pre_full_text_decision": pre_decision,
            "assistant_pre_full_text_role": row.get("assistant_abstract_core_role", ""),
            "assistant_pre_full_text_confidence": confidence,
            "core_false_positive_risk": row.get("core_false_positive_risk", ""),
            "medium_low_confidence_manual_check_required": medium_low_flag,
            "bpr_vdf_method_novelty_level": row.get("bpr_vdf_method_novelty_level", ""),
            "bpr_vdf_modification_type_audit": row.get("bpr_vdf_modification_type_audit", ""),
            "method_family_from_core_queue": row.get("method_family_from_core_queue", ""),
            "method_contribution_from_core_queue": row.get("method_contribution_from_core_queue", ""),
            "road_environment_from_core_queue": row.get("road_environment_from_core_queue", ""),
            "data_source_type_audit": row.get("data_source_type_audit", ""),
            "application_boundary_context_audit": row.get("application_boundary_context_audit", ""),
            "full_text_review_priority": priority,
            "full_text_retrieval_priority": retrieval_priority,
            "full_text_reviewer_question": row.get("full_text_reviewer_question", ""),
            "eligibility_reason_prompt": eligibility_reason_prompt(pre_decision),
            "abstract_evidence_terms_or_short_phrase": row.get("abstract_evidence_terms_or_short_phrase", ""),
            "expected_pdf_filename": pdf_path.name,
            "expected_markdown_filename": md_path.name,
            "expected_pdf_path": str(pdf_path),
            "expected_markdown_path": str(md_path),
            "pdf_file_available": retrieval_status(pdf_path),
            "markdown_file_available": retrieval_status(md_path),
            "full_text_retrieval_status": "full_text_not_retrieved",
            "full_text_eligibility_status": "pending_full_text",
            "full_text_eligibility_decision": "",
            "full_text_eligibility_reason": "",
            "full_text_exclusion_reason_if_any": "",
            "confirmed_core_tier_after_full_text": "",
            "confirmed_synthesis_role_after_full_text": "",
            "exact_function_equation_to_extract": "",
            "bpr_vdf_modified_terms_to_extract": "",
            "parameter_values_to_extract": "",
            "capacity_or_voc_treatment_to_extract": "",
            "calibration_data_to_extract": "",
            "road_environment_to_extract": "",
            "evaluation_metrics_to_extract": "",
            "key_full_text_quote_or_evidence": "",
            "transferability_or_limitations_to_extract": "",
            "full_text_reviewed_by": "",
            "full_text_reviewed_at": "",
            "human_full_text_notes": "",
            "assistant_eligibility_prepared_by": "ai_screening_assistant",
            "assistant_eligibility_model_or_tool": "codex",
            "assistant_eligibility_prepared_at": reviewed_at,
            "assistant_eligibility_status": "ai_prepared_unverified",
            "abstract_for_screening": row.get("abstract_for_screening", ""),
            "keywords_for_screening": row.get("keywords_for_screening", ""),
        }
        rows.append(out)
    return pd.DataFrame(rows)


def build_retrieval_manifest(worklist: pd.DataFrame) -> pd.DataFrame:
    cols = [
        "study_id",
        "primary_review_record_id",
        "title",
        "authors",
        "year",
        "doi",
        "source_pools",
        "source_databases",
        "full_text_retrieval_priority",
        "near_duplicate_group_candidate_id",
        "near_duplicate_manual_check_required",
        "medium_low_confidence_manual_check_required",
        "expected_pdf_filename",
        "expected_markdown_filename",
        "expected_pdf_path",
        "expected_markdown_path",
        "pdf_file_available",
        "markdown_file_available",
        "full_text_retrieval_status",
        "full_text_review_priority",
        "full_text_reviewer_question",
    ]
    return worklist[cols].copy()


def build_summary(worklist: pd.DataFrame) -> pd.DataFrame:
    rows = [{"metric": "full_text_eligibility_worklist_records", "records": len(worklist)}]
    for col in [
        "assistant_pre_full_text_decision",
        "assistant_pre_full_text_confidence",
        "full_text_review_priority",
        "full_text_retrieval_priority",
        "near_duplicate_manual_check_required",
        "medium_low_confidence_manual_check_required",
        "pdf_file_available",
        "markdown_file_available",
        "full_text_retrieval_status",
        "full_text_eligibility_status",
    ]:
        for value, count in sorted(Counter(worklist[col]).items()):
            rows.append({"metric": f"{col}:{value}", "records": count})
    rows.append({"metric": "full_text_records_downloaded_by_this_script", "records": 0})
    rows.append({"metric": "final_human_verified_counts_generated", "records": 0})
    return pd.DataFrame(rows)


def write_outputs(worklist: pd.DataFrame) -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    MARKDOWN_DIR.mkdir(parents=True, exist_ok=True)

    manifest = build_retrieval_manifest(worklist)
    summary = build_summary(worklist)
    duplicate_records = worklist[worklist["near_duplicate_manual_check_required"].eq("yes")].copy()
    medium_low = worklist[worklist["medium_low_confidence_manual_check_required"].eq("yes")].copy()

    worklist.to_csv(ELIGIBILITY_CSV, index=False)
    manifest.to_csv(RETRIEVAL_MANIFEST_CSV, index=False)
    summary.to_csv(SUMMARY_CSV, index=False)

    with pd.ExcelWriter(ELIGIBILITY_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "PRISMA v2 full-text eligibility workbook for BPR/VDF core candidates."},
                {"item": "status", "value": "prepared for full-text review; no full texts downloaded; no final included counts."},
                {"item": "records", "value": str(len(worklist))},
                {"item": "duplicate_manual_check_records", "value": str(len(duplicate_records))},
                {"item": "medium_low_confidence_records", "value": str(len(medium_low))},
                {"item": "pdf_directory", "value": str(PDF_DIR)},
                {"item": "markdown_directory", "value": str(MARKDOWN_DIR)},
                {"item": "final_human_verified_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        worklist.to_excel(writer, sheet_name="eligibility_worklist", index=False)
        manifest.to_excel(writer, sheet_name="retrieval_manifest", index=False)
        medium_low.to_excel(writer, sheet_name="medium_low_priority", index=False)
        duplicate_records.to_excel(writer, sheet_name="duplicate_check", index=False)
        for priority, part in worklist.groupby("full_text_retrieval_priority", sort=True):
            part.to_excel(writer, sheet_name=priority[:31], index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions

    with pd.ExcelWriter(RETRIEVAL_MANIFEST_XLSX, engine="openpyxl") as writer:
        manifest.to_excel(writer, sheet_name="retrieval_manifest", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions

    validate(worklist, manifest)


def validate(worklist: pd.DataFrame, manifest: pd.DataFrame) -> None:
    errors = []
    if len(worklist) != 226:
        errors.append(f"worklist rows {len(worklist)} != 226")
    if len(manifest) != len(worklist):
        errors.append("retrieval manifest row count does not match worklist")
    if worklist["primary_review_record_id"].duplicated().any():
        errors.append("duplicate primary_review_record_id in full-text worklist")
    bad_pre = sorted(set(worklist["assistant_pre_full_text_decision"]) - ALLOWED_PRE_DECISIONS)
    if bad_pre:
        errors.append("invalid assistant pre-full-text decisions: " + ", ".join(bad_pre))
    bad_retrieval = sorted(set(worklist["full_text_retrieval_status"]) - ALLOWED_STATUS)
    if bad_retrieval:
        errors.append("invalid retrieval statuses: " + ", ".join(bad_retrieval))
    bad_eligibility_status = sorted(set(worklist["full_text_eligibility_status"]) - ALLOWED_ELIGIBILITY_STATUS)
    if bad_eligibility_status:
        errors.append("invalid eligibility statuses: " + ", ".join(bad_eligibility_status))
    blank_expected = worklist["expected_pdf_filename"].astype(str).str.strip().eq("").any() or worklist["expected_markdown_filename"].astype(str).str.strip().eq("").any()
    if blank_expected:
        errors.append("blank expected full-text filenames found")
    human_cols = [
        "full_text_eligibility_decision",
        "full_text_eligibility_reason",
        "full_text_exclusion_reason_if_any",
        "confirmed_core_tier_after_full_text",
        "confirmed_synthesis_role_after_full_text",
        "full_text_reviewed_by",
        "full_text_reviewed_at",
        "human_full_text_notes",
    ]
    for col in human_cols:
        if worklist[col].astype(str).str.strip().any():
            errors.append(f"{col} is not blank")
    if worklist["pdf_file_available"].ne("no").any() or worklist["markdown_file_available"].ne("no").any():
        errors.append("full-text availability should be no before files are placed in the manifest paths")

    duplicate_records = int(worklist["near_duplicate_manual_check_required"].eq("yes").sum())
    medium_low = int(worklist["medium_low_confidence_manual_check_required"].eq("yes").sum())
    lines = [
        "# Full-Text Eligibility Preparation Validation",
        "",
        f"- Full-text eligibility worklist records: {len(worklist)}",
        f"- Retrieval manifest records: {len(manifest)}",
        f"- Duplicate manual-check records: {duplicate_records}",
        f"- Medium/low confidence records: {medium_low}",
        f"- PDF directory: `{PDF_DIR.relative_to(PROJECT_ROOT)}`",
        f"- Markdown directory: `{MARKDOWN_DIR.relative_to(PROJECT_ROOT)}`",
        f"- Eligibility workbook: `{ELIGIBILITY_XLSX.relative_to(PROJECT_ROOT)}`",
        f"- Retrieval manifest: `{RETRIEVAL_MANIFEST_CSV.relative_to(PROJECT_ROOT)}`",
        "- Full texts downloaded by this script: no",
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
                "- Every study-level core candidate is represented once.",
                "- Expected PDF/markdown paths are assigned for reproducible retrieval.",
                "- Full-text eligibility and human decision fields remain blank.",
                "- Outputs prepare full-text review without changing PRISMA included counts.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("full-text eligibility preparation validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    worklist = build_worklist()
    write_outputs(worklist)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
