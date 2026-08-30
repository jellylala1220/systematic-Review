#!/usr/bin/env python3
"""Build Excel workbook for BPR/VDF title/abstract AI review.

The workbook is an AI-assisted review artifact. It does not mark records as
human verified and it does not generate final PRISMA included counts.
"""

from __future__ import annotations

import argparse
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED = PROJECT_ROOT / "data" / "processed" / "prisma_v2"
TABLES = PROJECT_ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"

MASTER = PROCESSED / "master_title_abstract_screening_prisma_v2.csv"
SUPPLEMENTARY = PROCESSED / "supplementary_recovery_candidates.csv"
DECISIONS = PROCESSED / "ai_screening_decisions_prisma_v2.csv"
QUEUE = PROCESSED / "human_verification_queue_prisma_v2.csv"

REVIEW_CSV = PROCESSED / "title_abstract_ai_deep_review_prisma_v2.csv"
REVIEW_LOG = LOGS / "title_abstract_ai_deep_review_log_prisma_v2.csv"
REVIEW_XLSX = PROCESSED / "title_abstract_ai_deep_review_prisma_v2.xlsx"
SUMMARY_CSV = TABLES / "title_abstract_ai_deep_review_summary.csv"
VALIDATION = LOGS / "title_abstract_ai_deep_review_validation.md"


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return re.sub(r"\s+", " ", text)


def joined_text(row: dict[str, str]) -> str:
    return " ".join(clean(row.get(field, "")) for field in ["title", "abstract", "keywords", "venue", "document_type"])


def has(text: str, pattern: str) -> bool:
    return bool(re.search(pattern, text, flags=re.I))


def method_change_type(row: dict[str, str]) -> str:
    text = joined_text(row)
    decision = clean(row.get("ai_recommended_decision", ""))
    if decision == "exclude_out_of_scope":
        return "out_of_scope"
    if decision == "exclude_application_only":
        return "application_only"
    if decision == "contextual_background":
        return "contextual_background"
    if decision == "maybe_full_text_required":
        return "unclear_needs_full_text"
    checks = [
        ("alternative_vdf_family", r"\bconical\b|\bakcelik\b|\bakçelik\b|\bdavidson\b|\bspiess\b|\bexponential\b"),
        ("fundamental_diagram_density", r"fundamental diagram|density[- ]based|macroscopic fundamental diagram|\bMFD\b"),
        ("hgv_truck_multiclass", r"HGV|truck|heavy vehicle|multi[- ]class|vehicle class|heterogeneous traffic"),
        ("stochastic_reliability_uncertainty", r"stochastic capacity|reliability|uncertainty|sensitivity|probabilistic|random capacity"),
        ("signal_intersection_delay", r"signal|intersection|interrupted flow|arterial"),
        ("capacity_or_voc_treatment", r"capacity|volume[/ -]?capacity|VOC|v/c|volume-to-capacity"),
        ("parameter_or_calibration", r"calibrat\w*|parameter\w*|estimat\w*|validat\w*"),
        ("new_or_modified_function", r"new|novel|propos\w*|develop\w*|modif\w*|improv\w*|formulat\w*|extension"),
        ("vdf_family_comparison", r"compar\w*.{0,40}(function|BPR|VDF|volume[- ]delay)|multiple function(s)?"),
        ("road_impedance_link_performance", r"road impedance|traffic impedance|link performance|link cost"),
    ]
    for label, pattern in checks:
        if has(text, pattern):
            return label
    if decision in {"include_core_A_original_method", "include_core_B_method_evidence", "structured_secondary"}:
        return "method_relevant_uncategorised"
    return "unclear"


def contribution_answer(decision: str) -> str:
    if decision in {"include_core_A_original_method", "include_core_B_method_evidence"}:
        return "yes_core_method_contribution"
    if decision == "structured_secondary":
        return "partial_structured_method_evidence"
    if decision == "contextual_background":
        return "no_contextual_only"
    if decision == "exclude_application_only":
        return "no_application_only"
    if decision == "exclude_out_of_scope":
        return "no_out_of_scope"
    return "unclear_needs_full_text"


def prisma_reason_code(row: dict[str, str]) -> str:
    decision = clean(row.get("ai_recommended_decision", ""))
    change = clean(row.get("bpr_vdf_method_change_type", ""))
    if decision == "include_core_A_original_method":
        return "new_or_modified_bpr_vdf_function_or_structure"
    if decision == "include_core_B_method_evidence":
        return "methodologically_informative_calibration_validation_comparison_or_uncertainty"
    if decision == "structured_secondary":
        return "local_calibration_validation_structured_evidence"
    if decision == "contextual_background":
        return "background_review_manual_historical_or_snowballing_source"
    if decision == "exclude_application_only":
        return "uses_bpr_vdf_as_assignment_or_planning_input_without_method_contribution"
    if decision == "exclude_out_of_scope":
        return "no_road_bpr_vdf_link_performance_method_contribution"
    if change == "unclear_needs_full_text":
        return "metadata_insufficient_or_ambiguous"
    return "metadata_ambiguous_full_text_required"


def final_recommendation_scope(decision: str) -> str:
    if decision in {"include_core_A_original_method", "include_core_B_method_evidence"}:
        return "core_synthesis_candidate"
    if decision == "structured_secondary":
        return "structured_secondary_candidate"
    if decision == "contextual_background":
        return "contextual_non_core_candidate"
    if decision in {"exclude_application_only", "exclude_out_of_scope"}:
        return "exclude_candidate"
    return "maybe_full_text_candidate"


def load_review_table() -> pd.DataFrame:
    master = pd.read_csv(MASTER, dtype=str).fillna("")
    decisions = pd.read_csv(DECISIONS, dtype=str).fillna("")
    manual_decisions = decisions[~decisions["review_record_id"].str.startswith("SUPP", na=False)].copy()
    merged = master.merge(manual_decisions, on="review_record_id", how="left", suffixes=("", "_decision")).fillna("")
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows = []
    for raw in merged.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        decision = clean(row.get("ai_recommended_decision", ""))
        row["abstract_read_status"] = "title_abstract_keywords_read"
        row["core_method_question"] = "Does this paper contribute to BPR/VDF/link performance function method evolution?"
        row["core_method_question_answer"] = contribution_answer(decision)
        row["bpr_vdf_method_change_type"] = method_change_type(row)
        row["ai_final_recommendation_scope"] = final_recommendation_scope(decision)
        row["prisma_title_abstract_reason_code"] = prisma_reason_code(row)
        row["ai_deep_review_status"] = "ai_deep_review_unverified"
        row["ai_deep_reviewed_at"] = reviewed_at
        row["human_check_required"] = "yes" if clean(row.get("review_record_id", "")) in set(pd.read_csv(QUEUE, dtype=str).fillna("")["review_record_id"]) else "no"
        row["human_final_decision"] = ""
        row["human_final_reason"] = ""
        row["human_reviewer"] = ""
        row["human_reviewed_at"] = ""
        row["human_override_notes"] = ""
        rows.append(row)
    return pd.DataFrame(rows)


def load_supplementary_review() -> pd.DataFrame:
    supp = pd.read_csv(SUPPLEMENTARY, dtype=str).fillna("")
    if supp.empty:
        return supp
    decisions = pd.read_csv(DECISIONS, dtype=str).fillna("")
    supp = supp.copy()
    supp["review_record_id"] = supp["raw_record_id"]
    supp_decisions = decisions[decisions["review_record_id"].str.startswith("SUPP", na=False)].copy()
    merged = supp.merge(supp_decisions, on="review_record_id", how="left", suffixes=("", "_decision")).fillna("")
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows = []
    for raw in merged.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        decision = clean(row.get("ai_recommended_decision", ""))
        row["abstract_read_status"] = "title_abstract_keywords_read"
        row["core_method_question"] = "Does this paper contribute to BPR/VDF/link performance function method evolution?"
        row["core_method_question_answer"] = contribution_answer(decision)
        row["bpr_vdf_method_change_type"] = method_change_type(row)
        row["ai_final_recommendation_scope"] = final_recommendation_scope(decision)
        row["prisma_title_abstract_reason_code"] = prisma_reason_code(row)
        row["ai_deep_review_status"] = "ai_deep_review_unverified"
        row["ai_deep_reviewed_at"] = reviewed_at
        row["human_check_required"] = "yes"
        row["human_final_decision"] = ""
        row["human_final_reason"] = ""
        row["human_reviewer"] = ""
        row["human_reviewed_at"] = ""
        row["human_override_notes"] = ""
        rows.append(row)
    return pd.DataFrame(rows)


def build_log(review: pd.DataFrame, supp_review: pd.DataFrame) -> pd.DataFrame:
    cols = [
        "review_record_id",
        "title",
        "year",
        "source_type",
        "ai_recommended_decision",
        "ai_final_recommendation_scope",
        "core_method_question_answer",
        "bpr_vdf_method_change_type",
        "prisma_title_abstract_reason_code",
        "ai_confidence",
        "needs_full_text_ai",
        "evidence_quote_or_terms",
        "audit_flag",
        "screening_priority",
        "human_check_required",
        "ai_deep_review_status",
        "ai_deep_reviewed_at",
    ]
    combined = pd.concat([review, supp_review], ignore_index=True, sort=False).fillna("")
    for col in cols:
        if col not in combined.columns:
            combined[col] = ""
    return combined[cols]


def write_summary(review: pd.DataFrame, supp_review: pd.DataFrame) -> pd.DataFrame:
    combined = pd.concat([review.assign(review_pool="manual"), supp_review.assign(review_pool="supplementary")], ignore_index=True, sort=False).fillna("")
    rows = []
    for pool, pool_df in combined.groupby("review_pool"):
        rows.append({"metric": f"{pool}_records", "records": len(pool_df)})
        for col in ["ai_final_recommendation_scope", "core_method_question_answer", "bpr_vdf_method_change_type", "human_check_required"]:
            counts = Counter(pool_df[col])
            for value, count in sorted(counts.items()):
                rows.append({"metric": f"{pool}_{col}:{value}", "records": count})
    summary = pd.DataFrame(rows)
    summary.to_csv(SUMMARY_CSV, index=False)
    return summary


def write_workbook(review: pd.DataFrame, supp_review: pd.DataFrame, log: pd.DataFrame, summary: pd.DataFrame) -> None:
    queue = pd.read_csv(QUEUE, dtype=str).fillna("")
    readme = pd.DataFrame(
        [
            {"item": "purpose", "value": "AI-assisted title/abstract review workbook for BPR/VDF PRISMA v2 screening."},
            {"item": "status", "value": "AI recommendations are unverified and must not be reported as human final decisions."},
            {"item": "manual_records", "value": str(len(review))},
            {"item": "supplementary_records", "value": str(len(supp_review))},
            {"item": "human_queue_records", "value": str(len(queue))},
            {"item": "final_counts_generated", "value": "no"},
        ]
    )
    with pd.ExcelWriter(REVIEW_XLSX, engine="openpyxl") as writer:
        readme.to_excel(writer, sheet_name="README", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        review.to_excel(writer, sheet_name="manual_ai_review", index=False)
        supp_review.to_excel(writer, sheet_name="supplementary_ai_review", index=False)
        queue.to_excel(writer, sheet_name="human_verification_queue", index=False)
        log.to_excel(writer, sheet_name="decision_log", index=False)
        for worksheet in writer.book.worksheets:
            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = worksheet.dimensions


def validate(review: pd.DataFrame, supp_review: pd.DataFrame, log: pd.DataFrame) -> None:
    errors = []
    if len(review) != 1362:
        errors.append(f"manual review rows {len(review)} != 1362")
    if len(supp_review) != 86:
        errors.append(f"supplementary review rows {len(supp_review)} != 86")
    if len(log) != len(review) + len(supp_review):
        errors.append("decision log does not equal manual + supplementary records")
    required_cols = [
        "core_method_question_answer",
        "bpr_vdf_method_change_type",
        "ai_final_recommendation_scope",
        "prisma_title_abstract_reason_code",
        "evidence_quote_or_terms",
        "ai_deep_review_status",
    ]
    for col in required_cols:
        if col not in review.columns:
            errors.append(f"missing review column {col}")
        elif (review[col].astype(str).str.strip() == "").any():
            errors.append(f"blank values in review column {col}")
    if (review["ai_deep_review_status"] != "ai_deep_review_unverified").any():
        errors.append("manual review contains non-unverified AI status")
    if (supp_review["ai_deep_review_status"] != "ai_deep_review_unverified").any():
        errors.append("supplementary review contains non-unverified AI status")
    lines = [
        "# Title/Abstract AI Deep Review Workbook Validation",
        "",
        f"- Manual review rows: {len(review)}",
        f"- Supplementary review rows: {len(supp_review)}",
        f"- Decision log rows: {len(log)}",
        f"- Workbook: `{REVIEW_XLSX.relative_to(PROJECT_ROOT)}`",
        "- Final included counts generated: no",
        "",
    ]
    if errors:
        lines.append("## FAIL")
        lines.extend(f"- {error}" for error in errors)
    else:
        lines.append("## PASS")
        lines.extend(
            [
                "- Manual review has 1,362 records.",
                "- Supplementary review has 86 records.",
                "- Review log covers all manual and supplementary records.",
                "- AI deep review remains unverified and does not create human final decisions.",
            ]
        )
    VALIDATION.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("title/abstract AI deep review validation failed: " + "; ".join(errors))


def run() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    review = load_review_table()
    supp_review = load_supplementary_review()
    log = build_log(review, supp_review)
    summary = write_summary(review, supp_review)
    review.to_csv(REVIEW_CSV, index=False)
    log.to_csv(REVIEW_LOG, index=False)
    write_workbook(review, supp_review, log, summary)
    validate(review, supp_review, log)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
