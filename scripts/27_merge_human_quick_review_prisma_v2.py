#!/usr/bin/env python3
"""Merge human quick review decisions from the Chinese helper table into PRISMA v2.

This creates new human-quick-review outputs only. It does not overwrite AI
screening outputs, the translation helper table, or full-text eligibility files.
The resulting Core A queue is for full-text retrieval/assessment, not final
included studies.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED = PROJECT_ROOT / "data" / "processed" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"

TRANSLATION_XLSX = PROCESSED / "manual_review_translation_table_core_226_prisma_v2.xlsx"
TRANSLATION_SHEET = "manual_review_core_226_zh"
TRACKER_CSV = PROCESSED / "pdf_download_tracker_core_226_prisma_v2.csv"

MERGED_CSV = PROCESSED / "human_quick_screening_merged_prisma_v2.csv"
MERGED_XLSX = PROCESSED / "human_quick_screening_merged_prisma_v2.xlsx"
CORE_A_CSV = PROCESSED / "human_core_A_full_text_download_queue_prisma_v2.csv"
CORE_A_XLSX = PROCESSED / "human_core_A_full_text_download_queue_prisma_v2.xlsx"
COUNTS_CSV = PROCESSED / "human_prisma_v2_counts_after_quick_review.csv"
VALIDATION_MD = LOGS / "human_quick_screening_merge_validation.md"

STATUS = "human_quick_screened_not_full_text_verified"
SOURCE_LABEL = "manual_review_translation_table_core_226_prisma_v2.xlsx::manual_review_core_226_zh"

ALLOWED_HUMAN_DECISIONS = {
    "include_core_A_original_method",
    "include_core_B_method_evidence",
    "structured_secondary",
    "contextual_background",
    "exclude_application_only",
    "exclude_out_of_scope",
    "maybe_full_text_required",
}

SCOPE_MAP = {
    "include_core_A_original_method": "primary_core_A_full_text_scope",
    "include_core_B_method_evidence": "method_evidence_reserve",
    "structured_secondary": "structured_secondary_non_primary",
    "contextual_background": "contextual_background_non_primary",
    "exclude_application_only": "excluded_application_only_after_human_quick",
    "exclude_out_of_scope": "excluded_out_of_scope_after_human_quick",
    "maybe_full_text_required": "uncertain_retain_for_manual_or_full_text_check",
}


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame]:
    translation = pd.read_excel(TRANSLATION_XLSX, sheet_name=TRANSLATION_SHEET, dtype=str).fillna("")
    tracker = pd.read_csv(TRACKER_CSV, dtype=str).fillna("")
    translation = translation.applymap(clean)
    tracker = tracker.applymap(clean)
    return translation, tracker


def decision_change(ai_decision: str, human_decision: str) -> str:
    if ai_decision == human_decision:
        return "unchanged"
    if ai_decision == "include_core_A_original_method" and human_decision != ai_decision:
        return "downgraded_from_ai_core_A"
    if ai_decision == "include_core_B_method_evidence" and human_decision == "include_core_A_original_method":
        return "upgraded_from_ai_core_B_to_human_core_A"
    if human_decision in {"exclude_application_only", "exclude_out_of_scope"}:
        return "human_excluded_from_ai_core_candidate"
    return "human_reclassified"


def build_merged(translation: pd.DataFrame, tracker: pd.DataFrame) -> pd.DataFrame:
    human_cols = [
        "primary_review_record_id",
        "title_en",
        "title_zh",
        "abstract_en",
        "abstract_zh",
        "keywords_en",
        "keywords_zh",
        "human_quick_decision",
        "human_notes",
    ]
    merged = tracker.merge(
        translation[human_cols],
        on="primary_review_record_id",
        how="left",
        validate="one_to_one",
    ).fillna("")
    merged["human_quick_decision"] = merged["human_quick_decision"].map(clean)
    merged["human_quick_review_status"] = STATUS
    merged["human_quick_review_source"] = SOURCE_LABEL
    merged["human_quick_review_scope"] = merged["human_quick_decision"].map(SCOPE_MAP).fillna("invalid_or_unmapped")
    merged["ai_human_decision_change"] = [
        decision_change(ai, human)
        for ai, human in zip(merged["assistant_pre_full_text_decision"], merged["human_quick_decision"])
    ]
    merged["full_text_assessment_status"] = "pending_full_text"
    merged["final_inclusion_status"] = "not_final_until_full_text_eligibility"
    merged["human_quick_merged_by"] = "ai_screening_assistant"
    merged["human_quick_merge_model_or_tool"] = "codex"
    merged["human_quick_merged_at"] = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")

    front = [
        "download_queue_position",
        "primary_review_record_id",
        "study_id",
        "human_quick_decision",
        "human_quick_review_scope",
        "human_quick_review_status",
        "human_quick_review_source",
        "ai_pre_full_text_decision",
        "assistant_pre_full_text_decision",
        "ai_human_decision_change",
        "title_en",
        "title_zh",
        "abstract_en",
        "abstract_zh",
        "keywords_en",
        "keywords_zh",
        "year",
        "authors",
        "venue",
        "doi",
        "full_text_review_priority",
        "download_priority",
        "expected_pdf_filename",
        "expected_pdf_path",
        "expected_markdown_filename",
        "expected_markdown_path",
        "pdf_file_available",
        "markdown_file_available",
        "full_text_retrieval_status",
        "full_text_eligibility_status",
        "full_text_reviewer_question",
        "abstract_evidence_terms_or_short_phrase",
        "human_notes",
        "full_text_assessment_status",
        "final_inclusion_status",
    ]
    merged["ai_pre_full_text_decision"] = merged["assistant_pre_full_text_decision"]
    for col in front:
        if col not in merged.columns:
            merged[col] = ""
    rest = [col for col in merged.columns if col not in front]
    merged = merged[front + rest]
    merged["_download_order_num"] = pd.to_numeric(merged["download_queue_position"], errors="coerce").fillna(99999)
    merged = merged.sort_values(["_download_order_num", "primary_review_record_id"]).drop(columns=["_download_order_num"])
    return merged


def build_counts(translation: pd.DataFrame, merged: pd.DataFrame, core_a: pd.DataFrame) -> pd.DataFrame:
    counts = Counter(merged["human_quick_decision"])
    ai_human = pd.crosstab(merged["assistant_pre_full_text_decision"], merged["human_quick_decision"])
    rows: list[dict[str, object]] = [
        {
            "stage": "records_assessed_by_ai_assisted_title_abstract_screening_study_level_candidate_set",
            "records": len(merged),
            "status": "ai_screened_candidate_set_used_for_human_quick_review",
        },
        {
            "stage": "records_human_quick_screened_for_core_method_scope",
            "records": len(translation),
            "status": STATUS,
        },
        {
            "stage": "records_retained_for_full_text_assessment_as_core_A",
            "records": len(core_a),
            "status": "human_quick_core_A_not_full_text_verified",
        },
        {
            "stage": "records_not_retained_for_primary_core_A_full_text_queue",
            "records": len(merged) - len(core_a),
            "status": "human_quick_non_primary_or_excluded",
        },
    ]
    for decision in [
        "include_core_A_original_method",
        "include_core_B_method_evidence",
        "structured_secondary",
        "contextual_background",
        "exclude_application_only",
        "exclude_out_of_scope",
        "maybe_full_text_required",
    ]:
        rows.append(
            {
                "stage": f"human_quick_decision:{decision}",
                "records": counts.get(decision, 0),
                "status": "human_quick_screened_not_final",
            }
        )
    rows.extend(
        [
            {
                "stage": "ai_core_A_retained_as_human_core_A",
                "records": int(ai_human.get("include_core_A_original_method", pd.Series()).get("include_core_A_original_method", 0)),
                "status": "cross_tab",
            },
            {
                "stage": "ai_core_B_upgraded_to_human_core_A",
                "records": int(ai_human.get("include_core_A_original_method", pd.Series()).get("include_core_B_method_evidence", 0)),
                "status": "cross_tab",
            },
            {
                "stage": "final_included_core_records",
                "records": 0,
                "status": "not_available_until_full_text_eligibility",
            },
        ]
    )
    return pd.DataFrame(rows)


def write_xlsx(path: Path, readme: pd.DataFrame, sheets: dict[str, pd.DataFrame]) -> None:
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        readme.to_excel(writer, sheet_name="README", index=False)
        for sheet_name, df in sheets.items():
            df.to_excel(writer, sheet_name=sheet_name[:31], index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            if ws.max_column >= 2:
                ws.column_dimensions["A"].width = 18
                ws.column_dimensions["B"].width = 24
            for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
                for cell in row:
                    cell.alignment = cell.alignment.copy(wrap_text=True, vertical="top")


def build_outputs() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    translation, tracker = load_inputs()
    merged = build_merged(translation, tracker)
    core_a = merged[merged["human_quick_decision"].eq("include_core_A_original_method")].copy()
    counts = build_counts(translation, merged, core_a)

    merged.to_csv(MERGED_CSV, index=False)
    core_a.to_csv(CORE_A_CSV, index=False)
    counts.to_csv(COUNTS_CSV, index=False)

    readme = pd.DataFrame(
        [
            {"item": "purpose", "value": "Merged human quick screening results for the 226 study-level BPR/VDF core candidates."},
            {"item": "status", "value": "Human quick-screened, not full-text verified; no final included count generated."},
            {"item": "human_quick_source", "value": SOURCE_LABEL},
            {"item": "primary_full_text_scope", "value": "include_core_A_original_method only"},
            {"item": "core_A_records_for_full_text_download", "value": str(len(core_a))},
        ]
    )
    write_xlsx(
        MERGED_XLSX,
        readme,
        {
            "summary_counts": counts,
            "merged_226": merged,
            "human_core_A_104": core_a,
            "method_evidence_reserve": merged[merged["human_quick_decision"].eq("include_core_B_method_evidence")],
            "non_primary_or_excluded": merged[~merged["human_quick_decision"].eq("include_core_A_original_method")],
        },
    )
    write_xlsx(
        CORE_A_XLSX,
        readme,
        {
            "human_core_A_download_queue": core_a,
        },
    )
    validate(translation, tracker, merged, core_a, counts)


def validate(
    translation: pd.DataFrame,
    tracker: pd.DataFrame,
    merged: pd.DataFrame,
    core_a: pd.DataFrame,
    counts: pd.DataFrame,
) -> None:
    errors: list[str] = []
    human_decisions = set(translation["human_quick_decision"].map(clean))
    if len(translation) != 226:
        errors.append(f"translation rows {len(translation)} != 226")
    if translation["primary_review_record_id"].duplicated().any():
        errors.append("translation primary_review_record_id is not unique")
    if translation["human_quick_decision"].map(clean).eq("").any():
        errors.append("translation contains blank human_quick_decision")
    invalid = sorted(human_decisions - ALLOWED_HUMAN_DECISIONS)
    if invalid:
        errors.append("invalid human_quick_decision values: " + ", ".join(invalid))
    if len(tracker) != 226:
        errors.append(f"tracker rows {len(tracker)} != 226")
    if len(merged) != 226:
        errors.append(f"merged rows {len(merged)} != 226")
    if merged["primary_review_record_id"].duplicated().any():
        errors.append("merged primary_review_record_id is not unique")
    if len(core_a) != 104:
        errors.append(f"Core A queue rows {len(core_a)} != 104")
    expected_counts = {
        "include_core_A_original_method": 104,
        "include_core_B_method_evidence": 64,
        "exclude_application_only": 26,
        "contextual_background": 17,
        "structured_secondary": 9,
        "exclude_out_of_scope": 6,
    }
    actual_counts = Counter(merged["human_quick_decision"])
    for decision, expected in expected_counts.items():
        actual = actual_counts.get(decision, 0)
        if actual != expected:
            errors.append(f"{decision} count {actual} != {expected}")
    for path in [MERGED_CSV, MERGED_XLSX, CORE_A_CSV, CORE_A_XLSX, COUNTS_CSV]:
        if not path.exists():
            errors.append(f"missing output: {path}")
    if int(counts.loc[counts["stage"].eq("final_included_core_records"), "records"].iloc[0]) != 0:
        errors.append("counts generated a nonzero final included count")

    lines = [
        "# Human Quick Screening Merge Validation",
        "",
        f"- Translation human review rows: {len(translation)}",
        f"- Merged rows: {len(merged)}",
        f"- Human Core A full-text download queue rows: {len(core_a)}",
        f"- Human Core B reserve rows: {actual_counts.get('include_core_B_method_evidence', 0)}",
        f"- Structured secondary rows: {actual_counts.get('structured_secondary', 0)}",
        f"- Contextual background rows: {actual_counts.get('contextual_background', 0)}",
        f"- Application-only exclusions: {actual_counts.get('exclude_application_only', 0)}",
        f"- Out-of-scope exclusions: {actual_counts.get('exclude_out_of_scope', 0)}",
        f"- Merged CSV: `{MERGED_CSV.relative_to(PROJECT_ROOT)}`",
        f"- Merged workbook: `{MERGED_XLSX.relative_to(PROJECT_ROOT)}`",
        f"- Core A download CSV: `{CORE_A_CSV.relative_to(PROJECT_ROOT)}`",
        f"- Core A download workbook: `{CORE_A_XLSX.relative_to(PROJECT_ROOT)}`",
        f"- Counts CSV: `{COUNTS_CSV.relative_to(PROJECT_ROOT)}`",
        "- Original AI/dashboard/tracker/translation files overwritten: no",
        "- Final included count generated: no",
        "- Validation note: human quick screening merged, no final included count generated.",
        "",
    ]
    if errors:
        lines.append("## FAIL")
        lines.extend(f"- {error}" for error in errors)
    else:
        lines.append("## PASS")
        lines.extend(
            [
                "- Human quick decisions are complete and use approved enumerations.",
                "- Merged output preserves all 226 study-level candidate records.",
                "- Primary Core A full-text queue contains exactly 104 records.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("human quick screening merge validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    build_outputs()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
