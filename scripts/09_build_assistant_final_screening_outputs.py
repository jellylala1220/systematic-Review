#!/usr/bin/env python3
"""Build assistant-final title/abstract screening outputs for PRISMA v2.

These outputs are final AI/assistant recommendations only. They are not human
verified PRISMA final decisions and do not create final included counts.
"""

from __future__ import annotations

import argparse
import hashlib
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED = PROJECT_ROOT / "data" / "processed" / "prisma_v2"
TABLES = PROJECT_ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"
OVERRIDES = PROJECT_ROOT / "config" / "curated_assistant_screening_overrides_prisma_v2.csv"

STRICT_MANUAL = PROCESSED / "strict_bpr_vdf_method_evolution_screening_prisma_v2.csv"
STRICT_SUPP = PROCESSED / "strict_bpr_vdf_method_evolution_supplementary_prisma_v2.csv"

ASSISTANT_DECISIONS_CSV = PROCESSED / "assistant_final_title_abstract_decisions_prisma_v2.csv"
ASSISTANT_DECISIONS_XLSX = PROCESSED / "assistant_final_title_abstract_decisions_prisma_v2.xlsx"
STRICT_CORE_QUEUE_CSV = PROCESSED / "strict_core_full_text_queue_prisma_v2.csv"
STRICT_CORE_QUEUE_XLSX = PROCESSED / "strict_core_full_text_queue_prisma_v2.xlsx"
STRICT_MAYBE_QUEUE_CSV = PROCESSED / "strict_maybe_full_text_queue_prisma_v2.csv"
HUMAN_VERIFICATION_QUEUE_CSV = PROCESSED / "human_verification_queue_prisma_v2.csv"
HUMAN_VERIFICATION_QUEUE_XLSX = PROCESSED / "human_verification_queue_prisma_v2.xlsx"
AUDIT_LOG_CSV = LOGS / "assistant_final_screening_audit_log.csv"
SUMMARY_CSV = TABLES / "assistant_final_screening_summary.csv"
VALIDATION_MD = LOGS / "assistant_final_screening_validation.md"

STRICT_TO_ASSISTANT_DECISION = {
    "strict_core_A_method_evolution": "include_core_A_original_method",
    "strict_core_B_method_evidence": "include_core_B_method_evidence",
    "structured_secondary": "structured_secondary",
    "contextual_background": "contextual_background",
    "exclude_application_only": "exclude_application_only",
    "exclude_out_of_scope": "exclude_out_of_scope",
    "full_text_needed": "maybe_full_text_required",
}
ALLOWED_ASSISTANT_DECISIONS = set(STRICT_TO_ASSISTANT_DECISION.values())


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def scope(decision: str) -> str:
    if decision in {"include_core_A_original_method", "include_core_B_method_evidence"}:
        return "core_synthesis_candidate"
    if decision == "structured_secondary":
        return "structured_secondary_candidate"
    if decision == "contextual_background":
        return "contextual_background_non_core"
    if decision == "maybe_full_text_required":
        return "maybe_full_text_required"
    return "exclude_candidate"


def deterministic_sample(record_id: str, percent: int = 15) -> bool:
    digest = hashlib.sha1(record_id.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % 100 < percent


def decision_basis(strict_decision: str) -> str:
    if strict_decision == "strict_core_A_method_evolution":
        return "title_abstract_indicates_bpr_vdf_modification_or_new_function"
    if strict_decision == "strict_core_B_method_evidence":
        return "title_abstract_indicates_method_evidence_calibration_validation_comparison_or_uncertainty"
    if strict_decision == "structured_secondary":
        return "title_abstract_indicates_structured_local_method_evidence"
    if strict_decision == "contextual_background":
        return "title_abstract_indicates_contextual_background_source"
    if strict_decision == "exclude_application_only":
        return "title_abstract_indicates_application_only_without_function_method_contribution"
    if strict_decision == "exclude_out_of_scope":
        return "title_abstract_indicates_no_road_bpr_vdf_method_contribution"
    return "title_abstract_insufficient_for_strict_decision"


def load_combined() -> pd.DataFrame:
    manual = pd.read_csv(STRICT_MANUAL, dtype=str).fillna("")
    manual["assistant_screening_pool"] = "manual_database_search"
    supp = pd.read_csv(STRICT_SUPP, dtype=str).fillna("")
    supp["assistant_screening_pool"] = "supplementary_recovery"
    combined = pd.concat([manual, supp], ignore_index=True, sort=False).fillna("")
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    overrides = pd.read_csv(OVERRIDES, dtype=str).fillna("") if OVERRIDES.exists() else pd.DataFrame()
    override_map = overrides.set_index("review_record_id").to_dict("index") if not overrides.empty else {}
    rows = []
    for raw in combined.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        strict_decision = row.get("strict_method_evolution_decision", "")
        assistant_decision = STRICT_TO_ASSISTANT_DECISION.get(strict_decision, "maybe_full_text_required")
        override = override_map.get(row.get("review_record_id", ""), {})
        original_assistant_decision = assistant_decision
        if override:
            override_decision = clean(override.get("assistant_final_decision_override", ""))
            if override_decision in ALLOWED_ASSISTANT_DECISIONS:
                assistant_decision = override_decision
        row["assistant_final_decision"] = assistant_decision
        row["assistant_final_scope"] = scope(assistant_decision)
        row["assistant_core_candidate"] = "yes" if assistant_decision in {"include_core_A_original_method", "include_core_B_method_evidence"} else "no"
        row["assistant_bpr_modification_or_improvement"] = "yes" if assistant_decision == "include_core_A_original_method" else (
            "method_evidence" if assistant_decision == "include_core_B_method_evidence" else "no"
        )
        row["assistant_decision_basis"] = clean(override.get("override_reason", "")) if override else decision_basis(strict_decision)
        row["assistant_original_decision_before_override"] = original_assistant_decision
        row["curated_override_applied"] = "yes" if override else "no"
        row["curated_override_reason"] = clean(override.get("override_reason", ""))
        row["curated_override_evidence_terms"] = clean(override.get("override_evidence_terms", ""))
        row["curated_override_by"] = clean(override.get("override_by", ""))
        row["curated_override_status"] = clean(override.get("override_status", ""))
        row["assistant_screening_status"] = "assistant_final_unverified"
        row["assistant_screened_by"] = "ai_screening_assistant"
        row["assistant_ai_model_or_tool"] = "codex"
        row["assistant_screened_at"] = reviewed_at
        row["human_verified_decision"] = ""
        row["human_verified_reason"] = ""
        row["human_verified_by"] = ""
        row["human_verified_at"] = ""
        row["human_override_notes"] = ""
        rows.append(row)
    return pd.DataFrame(rows)


def select_columns(df: pd.DataFrame) -> pd.DataFrame:
    front = [
        "review_record_id",
        "assistant_screening_pool",
        "assistant_final_decision",
        "assistant_original_decision_before_override",
        "curated_override_applied",
        "assistant_final_scope",
        "assistant_core_candidate",
        "assistant_bpr_modification_or_improvement",
        "assistant_decision_basis",
        "curated_override_reason",
        "curated_override_evidence_terms",
        "curated_override_by",
        "curated_override_status",
        "strict_method_evolution_decision",
        "strict_method_contribution_type",
        "strict_confidence",
        "strict_needs_full_text",
        "strict_evidence_terms",
        "strict_reason",
        "title",
        "authors",
        "year",
        "venue",
        "doi",
        "database",
        "query_no",
        "source_file",
        "abstract",
        "keywords",
        "assistant_screening_status",
        "human_verified_decision",
        "human_verified_reason",
        "human_verified_by",
        "human_verified_at",
        "human_override_notes",
    ]
    for col in front:
        if col not in df.columns:
            df[col] = ""
    rest = [col for col in df.columns if col not in front]
    return df[front + rest]


def build_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for pool, pool_df in df.groupby("assistant_screening_pool"):
        rows.append({"metric": f"{pool}_records", "records": len(pool_df)})
        for col in [
            "assistant_final_decision",
            "assistant_final_scope",
            "assistant_core_candidate",
            "assistant_bpr_modification_or_improvement",
            "strict_method_contribution_type",
            "strict_confidence",
        ]:
            for value, count in sorted(Counter(pool_df[col]).items()):
                rows.append({"metric": f"{pool}_{col}:{value}", "records": count})
    rows.append({"metric": "all_records", "records": len(df)})
    rows.append(
        {
            "metric": "all_assistant_core_candidates",
            "records": int(df["assistant_core_candidate"].eq("yes").sum()),
        }
    )
    rows.append({"metric": "final_human_verified_counts_generated", "records": 0})
    return pd.DataFrame(rows)


def build_human_verification_queue(ordered: pd.DataFrame) -> pd.DataFrame:
    """Build a verification queue from assistant-final decisions.

    This queue is deliberately conservative: all assistant core/maybe records,
    all P1/P5 records, all supplementary records, all curated overrides, and a
    deterministic sample of lower-priority non-core records are sent to human
    verification. It remains an unverified queue and does not create PRISMA
    final included counts.
    """

    rows = []
    for raw in ordered.to_dict("records"):
        row = dict(raw)
        record_id = clean(row.get("review_record_id", ""))
        decision = clean(row.get("assistant_final_decision", ""))
        priority = clean(row.get("screening_priority", ""))
        confidence = clean(row.get("strict_confidence", ""))
        audit_flag = clean(row.get("audit_flag", "")) or clean(row.get("audit_flag_decision", ""))
        reasons: list[str] = []
        rank = 99

        if decision in {"include_core_A_original_method", "include_core_B_method_evidence"}:
            reasons.append("assistant_core_recommendation")
            rank = min(rank, 1)
        if decision == "maybe_full_text_required":
            reasons.append("maybe_full_text_required")
            rank = min(rank, 2)
        if priority in {"P1_high_priority_core_candidate", "P5_manual_check_required"}:
            reasons.append(priority)
            rank = min(rank, 2)
        if clean(row.get("assistant_screening_pool", "")) == "supplementary_recovery":
            reasons.append("supplementary_recovery_candidate")
            rank = min(rank, 2)
        if confidence == "low":
            reasons.append("low_confidence")
            rank = min(rank, 3)
        if audit_flag:
            reasons.append(f"audit_flag:{audit_flag}")
            rank = min(rank, 3)
        if clean(row.get("curated_override_applied", "")) == "yes":
            reasons.append("curated_override_applied")
            rank = min(rank, 3)
        if not reasons and priority in {"P3_likely_secondary_or_contextual", "P4_likely_exclusion"} and deterministic_sample(record_id, 15):
            reasons.append("deterministic_15_percent_non_core_audit_sample")
            rank = min(rank, 4)

        if not reasons:
            continue

        row["ai_recommended_decision"] = decision
        row["ai_reason"] = clean(row.get("assistant_decision_basis", ""))
        row["ai_confidence"] = confidence
        row["verification_reason"] = ";".join(dict.fromkeys(reasons))
        row["verification_priority_rank"] = str(rank)
        row["verification_status"] = "pending_human_verification"
        row["decision_status"] = "ai_first_pass_unverified"
        row["human_verified_decision"] = ""
        row["human_verified_reason"] = ""
        row["human_verified_by"] = ""
        row["human_verified_at"] = ""
        row["human_override_notes"] = ""
        rows.append(row)

    if not rows:
        return pd.DataFrame(columns=list(ordered.columns))

    queue = pd.DataFrame(rows)
    return queue.sort_values(
        by=["verification_priority_rank", "screening_priority", "year", "review_record_id"],
        ascending=[True, True, True, True],
        na_position="last",
    ).reset_index(drop=True)


def write_outputs(df: pd.DataFrame) -> None:
    ordered = select_columns(df)
    ordered.to_csv(ASSISTANT_DECISIONS_CSV, index=False)
    core = ordered[ordered["assistant_core_candidate"] == "yes"].copy()
    core.to_csv(STRICT_CORE_QUEUE_CSV, index=False)
    maybe = ordered[ordered["assistant_final_decision"].isin(["maybe_full_text_required", "structured_secondary", "contextual_background"])].copy()
    maybe.to_csv(STRICT_MAYBE_QUEUE_CSV, index=False)
    human_queue = build_human_verification_queue(ordered)
    human_queue.to_csv(HUMAN_VERIFICATION_QUEUE_CSV, index=False)
    audit_cols = [
        "review_record_id",
        "assistant_screening_pool",
        "title",
        "assistant_final_decision",
        "assistant_original_decision_before_override",
        "curated_override_applied",
        "strict_method_evolution_decision",
        "strict_method_contribution_type",
        "strict_confidence",
        "strict_evidence_terms",
        "assistant_decision_basis",
        "curated_override_evidence_terms",
        "assistant_screening_status",
    ]
    ordered[audit_cols].to_csv(AUDIT_LOG_CSV, index=False)
    summary = build_summary(ordered)
    summary.to_csv(SUMMARY_CSV, index=False)
    with pd.ExcelWriter(ASSISTANT_DECISIONS_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "Assistant-final title/abstract screening recommendations for BPR/VDF PRISMA v2."},
                {"item": "status", "value": "assistant_final_unverified; human verification columns are blank."},
                {"item": "manual_records", "value": str((ordered["assistant_screening_pool"] == "manual_database_search").sum())},
                {"item": "supplementary_records", "value": str((ordered["assistant_screening_pool"] == "supplementary_recovery").sum())},
                {"item": "assistant_core_candidates", "value": str((ordered["assistant_core_candidate"] == "yes").sum())},
                {"item": "final_human_verified_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        ordered.to_excel(writer, sheet_name="assistant_final_decisions", index=False)
        core.to_excel(writer, sheet_name="strict_core_full_text_queue", index=False)
        maybe.to_excel(writer, sheet_name="maybe_secondary_contextual", index=False)
        ordered[audit_cols].to_excel(writer, sheet_name="audit_log", index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    with pd.ExcelWriter(STRICT_CORE_QUEUE_XLSX, engine="openpyxl") as writer:
        core.to_excel(writer, sheet_name="strict_core_full_text_queue", index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    with pd.ExcelWriter(HUMAN_VERIFICATION_QUEUE_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "Human verification queue built from assistant-final BPR/VDF title/abstract decisions."},
                {"item": "status", "value": "pending_human_verification; no final PRISMA counts generated."},
                {"item": "records", "value": str(len(human_queue))},
                {"item": "core_records_in_queue", "value": str(human_queue["assistant_core_candidate"].eq("yes").sum() if not human_queue.empty else 0)},
                {"item": "final_human_verified_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        build_summary(human_queue).to_excel(writer, sheet_name="summary", index=False)
        human_queue.to_excel(writer, sheet_name="human_verification_queue", index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions


def validate(df: pd.DataFrame) -> None:
    errors = []
    if len(df) != 1448:
        errors.append(f"assistant decision rows {len(df)} != 1448")
    manual_n = int(df["assistant_screening_pool"].eq("manual_database_search").sum())
    supp_n = int(df["assistant_screening_pool"].eq("supplementary_recovery").sum())
    if manual_n != 1362:
        errors.append(f"manual rows {manual_n} != 1362")
    if supp_n != 86:
        errors.append(f"supplementary rows {supp_n} != 86")
    if not set(df["assistant_final_decision"]).issubset(ALLOWED_ASSISTANT_DECISIONS):
        errors.append("assistant decisions contain invalid values")
    if OVERRIDES.exists():
        overrides = pd.read_csv(OVERRIDES, dtype=str).fillna("")
        missing_override_ids = set(overrides["review_record_id"]) - set(df["review_record_id"])
        if missing_override_ids:
            errors.append("override IDs missing from assistant decisions: " + ", ".join(sorted(missing_override_ids)))
    if df["human_verified_decision"].astype(str).str.strip().any():
        errors.append("human_verified_decision is not blank")
    if (df["assistant_screening_status"] != "assistant_final_unverified").any():
        errors.append("assistant_screening_status contains non-unverified values")
    if df["strict_evidence_terms"].astype(str).str.strip().eq("").any():
        errors.append("blank strict evidence terms found")
    core_n = int(df["assistant_core_candidate"].eq("yes").sum())
    override_n = int(df["curated_override_applied"].eq("yes").sum()) if "curated_override_applied" in df.columns else 0
    if not HUMAN_VERIFICATION_QUEUE_CSV.exists():
        errors.append("human verification queue CSV was not written")
    else:
        queue = pd.read_csv(HUMAN_VERIFICATION_QUEUE_CSV, dtype=str).fillna("")
        if queue["decision_status"].ne("ai_first_pass_unverified").any():
            errors.append("human verification queue contains non-unverified decision_status")
        if queue["human_verified_decision"].astype(str).str.strip().any():
            errors.append("human verification queue contains non-blank human decisions")
        missing_core_ids = set(df.loc[df["assistant_core_candidate"].eq("yes"), "review_record_id"]) - set(queue["review_record_id"])
        if missing_core_ids:
            errors.append("assistant core records missing from human verification queue")
    lines = [
        "# Assistant Final Screening Validation",
        "",
        f"- All assistant decision records: {len(df)}",
        f"- Manual records: {manual_n}",
        f"- Supplementary records: {supp_n}",
        f"- Assistant strict core candidates: {core_n}",
        f"- Curated overrides applied: {override_n}",
        f"- Workbook: `{ASSISTANT_DECISIONS_XLSX.relative_to(PROJECT_ROOT)}`",
        f"- Strict core queue: `{STRICT_CORE_QUEUE_CSV.relative_to(PROJECT_ROOT)}`",
        f"- Human verification queue: `{HUMAN_VERIFICATION_QUEUE_CSV.relative_to(PROJECT_ROOT)}`",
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
                "- Assistant decisions cover all 1,362 manual records and 86 supplementary records.",
                "- Assistant final decisions use approved PRISMA title/abstract labels.",
                "- Human verification columns remain blank.",
                "- No final included counts are generated.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("assistant final screening validation failed: " + "; ".join(errors))


def run() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    combined = load_combined()
    write_outputs(combined)
    validate(combined)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
