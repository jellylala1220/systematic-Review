#!/usr/bin/env python3
"""Build a PRISMA v2 AI reviewer dashboard workbook.

The dashboard consolidates the title/abstract first-pass decisions, human
verification queue, study-level core candidates, full-text eligibility worklist,
and abstract-level synthesis evidence. It is an operational review workbook,
not a final PRISMA inclusion table.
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
EXTRACTED = PROJECT_ROOT / "data" / "extracted" / "prisma_v2"
TABLES = PROJECT_ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"

ALL_DECISIONS = PROCESSED / "assistant_final_title_abstract_decisions_prisma_v2.csv"
HUMAN_QUEUE = PROCESSED / "human_verification_queue_prisma_v2.csv"
CORE_REVIEW = EXTRACTED / "core_abstract_method_review_matrix_prisma_v2.csv"
FULL_TEXT = PROCESSED / "full_text_eligibility_worklist_prisma_v2.csv"
CLAIMS = TABLES / "abstract_synthesis_current_status_claims_prisma_v2.csv"
METHOD_DIFF = TABLES / "abstract_synthesis_method_difference_matrix_prisma_v2.csv"
NEAR_DUP = LOGS / "core_near_duplicate_audit_prisma_v2.csv"

DASHBOARD_XLSX = PROCESSED / "prisma_v2_ai_reviewer_dashboard.xlsx"
DASHBOARD_SUMMARY_CSV = TABLES / "prisma_v2_ai_reviewer_dashboard_summary.csv"
VALIDATION_MD = LOGS / "prisma_v2_ai_reviewer_dashboard_validation.md"

AI_STATUS = "ai_first_pass_unverified"
CORE_STATUS = "ai_abstract_method_review_unverified"
SYNTHESIS_STATUS = "ai_abstract_synthesis_unverified"

ALLOWED_DECISIONS = [
    "include_core_A_original_method",
    "include_core_B_method_evidence",
    "structured_secondary",
    "contextual_background",
    "exclude_application_only",
    "exclude_out_of_scope",
    "maybe_full_text_required",
]


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def load_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str).fillna("")


def subset(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    out = df.copy()
    for col in columns:
        if col not in out.columns:
            out[col] = ""
    return out[columns].copy()


def sort_core(core: pd.DataFrame, full_text: pd.DataFrame) -> pd.DataFrame:
    merged = core.merge(
        full_text[
            [
                "primary_review_record_id",
                "near_duplicate_group_candidate_id",
                "near_duplicate_manual_check_required",
                "medium_low_confidence_manual_check_required",
                "full_text_retrieval_priority",
                "expected_pdf_filename",
                "expected_markdown_filename",
                "pdf_file_available",
                "markdown_file_available",
                "full_text_retrieval_status",
            ]
        ],
        on="primary_review_record_id",
        how="left",
        suffixes=("", "_ft"),
    ).fillna("")
    decision_rank = {
        "include_core_A_original_method": 1,
        "include_core_B_method_evidence": 2,
    }
    ft_rank = {
        "FT1_extract_exact_equation_and_modified_terms": 1,
        "FT2_check_calibration_parameters_data_and_metrics": 2,
        "FT3_check_theoretical_property_and_function_assumptions": 3,
        "FT4_check_application_boundary_and_generalizability": 4,
    }
    confidence_rank = {"low": 1, "medium": 2, "high": 3}
    merged["_decision_rank"] = merged["assistant_abstract_core_decision"].map(decision_rank).fillna(9)
    merged["_ft_rank"] = merged["full_text_review_priority"].map(ft_rank).fillna(9)
    merged["_confidence_rank"] = merged["core_audit_confidence"].map(confidence_rank).fillna(9)
    merged["_year"] = pd.to_numeric(merged["year"], errors="coerce").fillna(9999)
    merged = merged.sort_values(
        [
            "near_duplicate_manual_check_required",
            "medium_low_confidence_manual_check_required",
            "_decision_rank",
            "_ft_rank",
            "_confidence_rank",
            "_year",
            "primary_review_record_id",
        ],
        ascending=[False, False, True, True, True, True, True],
    )
    merged.insert(0, "review_order", range(1, len(merged) + 1))
    return merged.drop(columns=[c for c in merged.columns if c.startswith("_")])


def build_review_action_queue(core_sorted: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "review_order",
        "study_id",
        "primary_review_record_id",
        "assistant_abstract_core_decision",
        "core_audit_confidence",
        "core_false_positive_risk",
        "near_duplicate_group_candidate_id",
        "near_duplicate_manual_check_required",
        "medium_low_confidence_manual_check_required",
        "full_text_review_priority",
        "full_text_retrieval_priority",
        "title",
        "authors",
        "year",
        "venue",
        "doi",
        "bpr_vdf_method_novelty_level",
        "bpr_vdf_modification_type_audit",
        "method_family_from_core_queue",
        "method_contribution_from_core_queue",
        "road_environment_from_core_queue",
        "data_source_type_audit",
        "application_boundary_context_audit",
        "application_only_risk_reviewed",
        "abstract_evidence_terms_or_short_phrase",
        "full_text_reviewer_question",
        "expected_pdf_filename",
        "expected_markdown_filename",
        "pdf_file_available",
        "markdown_file_available",
        "full_text_retrieval_status",
        "abstract_for_screening",
        "keywords_for_screening",
        "human_verified_method_review_decision",
        "human_verified_method_review_reason",
        "human_verified_method_review_by",
        "human_verified_method_review_at",
        "human_method_review_override_notes",
    ]
    return subset(core_sorted, columns)


def build_all_decisions_sheet(all_decisions: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "review_record_id",
        "assistant_screening_pool",
        "assistant_final_decision",
        "assistant_final_scope",
        "assistant_core_candidate",
        "assistant_bpr_modification_or_improvement",
        "assistant_decision_basis",
        "strict_method_evolution_decision",
        "strict_method_contribution_type",
        "strict_confidence",
        "screening_priority",
        "audit_flag_decision",
        "decision_status",
        "assistant_screening_status",
        "title",
        "authors",
        "year",
        "venue",
        "doi",
        "database",
        "query_no",
        "source_file",
        "evidence_quote_or_terms",
        "abstract",
        "keywords",
        "human_verified_decision",
        "human_verified_reason",
        "human_verified_by",
        "human_verified_at",
        "human_override_notes",
    ]
    return subset(all_decisions, columns)


def build_human_queue_sheet(human_queue: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "verification_priority_rank",
        "verification_reason",
        "verification_status",
        "review_record_id",
        "assistant_final_decision",
        "assistant_final_scope",
        "assistant_core_candidate",
        "screening_priority",
        "audit_flag_decision",
        "strict_confidence",
        "title",
        "authors",
        "year",
        "venue",
        "doi",
        "evidence_quote_or_terms",
        "assistant_decision_basis",
        "abstract",
        "keywords",
        "human_verified_decision",
        "human_verified_reason",
        "human_verified_by",
        "human_verified_at",
        "human_override_notes",
    ]
    out = subset(human_queue, columns)
    out["_rank"] = pd.to_numeric(out["verification_priority_rank"], errors="coerce").fillna(99)
    out = out.sort_values(["_rank", "review_record_id"]).drop(columns=["_rank"])
    return out


def build_exclusion_audit_sheet(all_decisions: pd.DataFrame) -> pd.DataFrame:
    non_core = all_decisions[
        ~all_decisions["assistant_final_decision"].isin(
            ["include_core_A_original_method", "include_core_B_method_evidence"]
        )
    ].copy()
    mask = (
        non_core["audit_flag_decision"].astype(str).str.strip().ne("")
        | non_core["screening_priority"].isin(["P1_high_priority_core_candidate", "P5_manual_check_required"])
        | non_core["strict_confidence"].eq("low")
        | non_core["assistant_final_decision"].eq("maybe_full_text_required")
    )
    flagged = non_core[mask].copy()
    columns = [
        "review_record_id",
        "assistant_final_decision",
        "assistant_final_scope",
        "strict_method_evolution_decision",
        "strict_method_contribution_type",
        "strict_confidence",
        "screening_priority",
        "audit_flag_decision",
        "title",
        "authors",
        "year",
        "venue",
        "doi",
        "evidence_quote_or_terms",
        "assistant_decision_basis",
        "abstract",
        "keywords",
        "human_verified_decision",
        "human_verified_reason",
        "human_verified_by",
        "human_verified_at",
        "human_override_notes",
    ]
    return subset(flagged, columns)


def build_summary(all_decisions: pd.DataFrame, core: pd.DataFrame, human_queue: pd.DataFrame, full_text: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    generated_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows.extend(
        [
            {"metric": "dashboard_generated_at", "value": generated_at},
            {"metric": "all_ai_first_pass_records", "value": len(all_decisions)},
            {"metric": "manual_database_records", "value": int(all_decisions["assistant_screening_pool"].eq("manual_database_search").sum())},
            {"metric": "supplementary_recovery_records", "value": int(all_decisions["assistant_screening_pool"].eq("supplementary_recovery").sum())},
            {"metric": "human_verification_queue_records", "value": len(human_queue)},
            {"metric": "study_level_core_candidates", "value": len(core)},
            {"metric": "core_A_studies", "value": int(core["assistant_abstract_core_decision"].eq("include_core_A_original_method").sum())},
            {"metric": "core_B_studies", "value": int(core["assistant_abstract_core_decision"].eq("include_core_B_method_evidence").sum())},
            {"metric": "full_text_worklist_records", "value": len(full_text)},
            {"metric": "pdf_available_yes", "value": int(full_text["pdf_file_available"].astype(str).str.lower().eq("yes").sum())},
            {"metric": "markdown_available_yes", "value": int(full_text["markdown_file_available"].astype(str).str.lower().eq("yes").sum())},
            {"metric": "final_human_verified_prisma_counts_generated", "value": "no"},
        ]
    )
    for decision, count in Counter(all_decisions["assistant_final_decision"]).most_common():
        rows.append({"metric": f"ai_first_pass_decision:{decision}", "value": count})
    for decision, count in Counter(core["assistant_abstract_core_decision"]).most_common():
        rows.append({"metric": f"study_level_core_decision:{decision}", "value": count})
    for priority, count in Counter(core["full_text_review_priority"]).most_common():
        rows.append({"metric": f"full_text_review_priority:{priority}", "value": count})
    return pd.DataFrame(rows)


def build_allowed_values() -> pd.DataFrame:
    rows = []
    for value in ALLOWED_DECISIONS:
        rows.append({"field": "ai_recommended_decision_or_human_verified_decision", "allowed_value": value})
    rows.extend(
        [
            {"field": "decision_status", "allowed_value": AI_STATUS},
            {"field": "assistant_method_review_status", "allowed_value": CORE_STATUS},
            {"field": "synthesis_status", "allowed_value": SYNTHESIS_STATUS},
            {"field": "important_rule", "allowed_value": "AI recommendations are not final PRISMA inclusion decisions."},
            {"field": "important_rule", "allowed_value": "Final title/abstract decisions require human_verified or human_overridden status."},
            {"field": "important_rule", "allowed_value": "Full-text eligibility is pending until PDFs or markdown full texts are reviewed."},
        ]
    )
    return pd.DataFrame(rows)


def truncate_excel_cells(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    max_len = 32700
    for col in out.columns:
        if out[col].dtype == object:
            out[col] = out[col].map(lambda x: x[:max_len] if isinstance(x, str) else x)
    return out


def write_workbook() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)

    all_decisions = load_csv(ALL_DECISIONS)
    human_queue = load_csv(HUMAN_QUEUE)
    core = load_csv(CORE_REVIEW)
    full_text = load_csv(FULL_TEXT)
    claims = load_csv(CLAIMS)
    method_diff = load_csv(METHOD_DIFF)
    near_dup = load_csv(NEAR_DUP)

    core_sorted = sort_core(core, full_text)
    review_action = build_review_action_queue(core_sorted)
    all_sheet = build_all_decisions_sheet(all_decisions)
    queue_sheet = build_human_queue_sheet(human_queue)
    exclusion_audit = build_exclusion_audit_sheet(all_decisions)
    summary = build_summary(all_decisions, core, human_queue, full_text)
    allowed_values = build_allowed_values()

    summary.to_csv(DASHBOARD_SUMMARY_CSV, index=False)

    with pd.ExcelWriter(DASHBOARD_XLSX, engine="openpyxl") as writer:
        summary.to_excel(writer, sheet_name="README_summary", index=False)
        allowed_values.to_excel(writer, sheet_name="allowed_values", index=False)
        truncate_excel_cells(review_action).to_excel(writer, sheet_name="core_226_action_queue", index=False)
        truncate_excel_cells(core_sorted).to_excel(writer, sheet_name="core_226_all_columns", index=False)
        truncate_excel_cells(queue_sheet).to_excel(writer, sheet_name="human_verify_queue", index=False)
        truncate_excel_cells(exclusion_audit).to_excel(writer, sheet_name="noncore_audit_queue", index=False)
        truncate_excel_cells(all_sheet).to_excel(writer, sheet_name="all_1448_ai_decisions", index=False)
        truncate_excel_cells(full_text).to_excel(writer, sheet_name="fulltext_worklist_226", index=False)
        truncate_excel_cells(method_diff).to_excel(writer, sheet_name="method_diff_matrix", index=False)
        truncate_excel_cells(claims).to_excel(writer, sheet_name="status_claims", index=False)
        truncate_excel_cells(near_dup).to_excel(writer, sheet_name="near_duplicate_audit", index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions

    validate(all_decisions, human_queue, core, full_text, claims, method_diff, near_dup, review_action, exclusion_audit)


def validate(
    all_decisions: pd.DataFrame,
    human_queue: pd.DataFrame,
    core: pd.DataFrame,
    full_text: pd.DataFrame,
    claims: pd.DataFrame,
    method_diff: pd.DataFrame,
    near_dup: pd.DataFrame,
    review_action: pd.DataFrame,
    exclusion_audit: pd.DataFrame,
) -> None:
    errors: list[str] = []
    if len(all_decisions) != 1448:
        errors.append(f"all decisions rows {len(all_decisions)} != 1448")
    if len(human_queue) != 1141:
        errors.append(f"human queue rows {len(human_queue)} != 1141")
    if len(core) != 226:
        errors.append(f"core rows {len(core)} != 226")
    if len(full_text) != 226:
        errors.append(f"full text worklist rows {len(full_text)} != 226")
    if len(review_action) != 226:
        errors.append(f"review action rows {len(review_action)} != 226")
    if not set(all_decisions["assistant_final_decision"]).issubset(set(ALLOWED_DECISIONS)):
        errors.append("assistant_final_decision contains non-approved values")
    if all_decisions.get("decision_status", pd.Series(dtype=str)).astype(str).str.strip().ne(AI_STATUS).any():
        errors.append("decision_status contains values other than ai_first_pass_unverified")
    if core.get("assistant_method_review_status", pd.Series(dtype=str)).astype(str).str.strip().ne(CORE_STATUS).any():
        errors.append("assistant_method_review_status contains values other than ai_abstract_method_review_unverified")
    for df_name, df, human_cols in [
        (
            "all_decisions",
            all_decisions,
            ["human_verified_decision", "human_verified_reason", "human_verified_by", "human_verified_at", "human_override_notes", "human_final_decision"],
        ),
        (
            "core",
            core,
            [
                "human_verified_method_review_decision",
                "human_verified_method_review_reason",
                "human_verified_method_review_by",
                "human_verified_method_review_at",
                "human_method_review_override_notes",
            ],
        ),
        (
            "full_text",
            full_text,
            [
                "full_text_eligibility_decision",
                "full_text_eligibility_reason",
                "confirmed_core_tier_after_full_text",
                "full_text_reviewed_by",
                "full_text_reviewed_at",
                "human_full_text_notes",
            ],
        ),
    ]:
        for col in human_cols:
            if col in df.columns and df[col].astype(str).str.strip().ne("").any():
                errors.append(f"{df_name} human/final field is not blank: {col}")
    for col in ["pdf_file_available", "markdown_file_available"]:
        if col in full_text.columns and full_text[col].astype(str).str.lower().str.strip().eq("yes").any():
            errors.append(f"{col} unexpectedly has yes values")
    if claims.get("synthesis_status", pd.Series(dtype=str)).astype(str).str.strip().ne(SYNTHESIS_STATUS).any():
        errors.append("claims contain non-unverified synthesis status")
    if method_diff.get("synthesis_status", pd.Series(dtype=str)).astype(str).str.strip().ne(SYNTHESIS_STATUS).any():
        errors.append("method diff contains non-unverified synthesis status")
    if not DASHBOARD_XLSX.exists():
        errors.append("dashboard workbook was not written")
    if not DASHBOARD_SUMMARY_CSV.exists():
        errors.append("dashboard summary csv was not written")

    lines = [
        "# PRISMA v2 AI Reviewer Dashboard Validation",
        "",
        f"- All AI first-pass records: {len(all_decisions)}",
        f"- Human verification queue records: {len(human_queue)}",
        f"- Study-level core action queue records: {len(review_action)}",
        f"- Full-text worklist records: {len(full_text)}",
        f"- Non-core audit queue records: {len(exclusion_audit)}",
        f"- Current-status claims rows: {len(claims)}",
        f"- Method-difference rows: {len(method_diff)}",
        f"- Near-duplicate audit pairs: {len(near_dup)}",
        f"- Workbook: `{DASHBOARD_XLSX.relative_to(PROJECT_ROOT)}`",
        f"- Summary CSV: `{DASHBOARD_SUMMARY_CSV.relative_to(PROJECT_ROOT)}`",
        "- Final human-verified PRISMA counts generated: no",
        "- Full texts downloaded by this script: no",
        "",
    ]
    if errors:
        lines.append("## FAIL")
        lines.extend(f"- {error}" for error in errors)
    else:
        lines.append("## PASS")
        lines.extend(
            [
                "- Dashboard preserves AI-unverified status.",
                "- Human verification and full-text final decision fields remain blank.",
                "- Core action queue covers all 226 study-level core candidates.",
                "- All 1448 AI first-pass decisions are available in the dashboard workbook.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("dashboard validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    write_workbook()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
