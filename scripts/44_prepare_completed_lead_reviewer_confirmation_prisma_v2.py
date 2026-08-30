#!/usr/bin/env python3
"""Prepare or validate authorised completion of the lead-reviewer workbook.

The lead reviewer already entered evidence layers, structural families, tags
and confirmation status in the Excel workbook. This script preserves those
decisions, fills only the authorised evidence-note/reason/disposition fields
in a completed CSV payload, and records the date correction requested by the
lead reviewer. The Excel workbook is edited separately with artifact-tool.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
EXTRACTED = ROOT / "data" / "extracted" / "prisma_v2"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
SOURCE_XLSX = EXTRACTED / "lead_reviewer_final_evidence_confirmation_master_prisma_v2.xlsx"
SOURCE_TEMPLATE_CSV = EXTRACTED / "lead_reviewer_final_evidence_confirmation_master_prisma_v2.csv"
BACKUP_XLSX = (
    EXTRACTED
    / "archive"
    / "confirmation_snapshots"
    / "lead_reviewer_final_evidence_confirmation_master_prisma_v2_user_filled_before_ai_completion_2026-05-26.xlsx"
)
COMPLETED_CSV = EXTRACTED / "lead_reviewer_final_evidence_confirmation_master_completed_prisma_v2.csv"
PAYLOAD_JSON = LOGS / "lead_reviewer_confirmation_completion_payload_prisma_v2.json"
AUDIT_MD = LOGS / "lead_reviewer_confirmation_completion_audit_prisma_v2.md"

CONFIRMATION_DATE = "2026-05-26"
CORE_A = "include_core_A_original_method"
EXPECTED_COUNTS = {
    "include_core_A_original_method": 56,
    "include_core_B_method_evidence": 17,
    "exclude_out_of_scope": 18,
    "exclude_application_only": 5,
    "structured_secondary": 2,
    "contextual_background": 2,
}
PRESERVED_HUMAN_COLUMNS = [
    "lead_reviewer_final_evidence_layer",
    "lead_reviewer_confirmed_primary_structural_family",
    "lead_reviewer_confirmed_cross_cutting_tags",
    "confirmation_status",
]
AI_COMPLETED_COLUMNS = [
    "lead_reviewer_confirmed_function_or_mechanism_summary",
    "lead_reviewer_confirmed_equation_or_evidence_note",
    "lead_reviewer_confirmed_limitation_or_future_implication",
    "lead_reviewer_overlap_or_duplicate_disposition",
    "lead_reviewer_reason_or_override",
]
TARGET_COLUMNS = AI_COMPLETED_COLUMNS + ["lead_reviewer_confirmed_at"]

EXTERNAL_CORE_A_LIMITATIONS = {
    "EXTBPR0003": "该替代/时变函数仍需在不同设施类型与不同规划环境中验证其可迁移性。",
    "EXTBPR0006": "该概率动态阻抗结构仍需确认完整题录信息，并在不同事件与网络条件下进行独立验证。",
    "EXTBPR0007": "该瞬时排队表达仍需验证对 spillback、网络传播及跨场景适用性的处理能力。",
}
ONLINE_ONLY_EXCLUSION_REASON = (
    "Lead reviewer online full-text assessment found no new or substantively modified "
    "assignment-compatible BPR/VDF/LPF model; the report was calibration/application/"
    "conference evidence outside the primary model-development scope, and no archived "
    "local PDF was retained."
)
RELATED_CORE_A_IDS = {
    "BPRVDFV2000006",
    "BPRVDFV2000253",
    "BPRVDFV2000135",
    "BPRVDFV2000440",
}
DISPOSITION_BY_LAYER = {
    "include_core_A_original_method": "independent_model_contribution_confirmed_after_full_text_review",
    "include_core_B_method_evidence": "method_evidence_or_reuse_not_new_model_origin",
    "structured_secondary": "secondary_evidence_not_new_model_origin",
    "contextual_background": "contextual_source_not_primary_model_count",
    "exclude_application_only": "application_only_not_primary_model_count",
    "exclude_out_of_scope": "not_assignment_compatible_or_no_new_model_exclude",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_xlsx(path: Path) -> pd.DataFrame:
    return pd.read_excel(path, keep_default_na=False)


def norm(value: object) -> str:
    return "" if pd.isna(value) else str(value).strip()


def normalized_date_column(series: pd.Series) -> list[str]:
    parsed = pd.to_datetime(series, errors="coerce")
    return [value.strftime("%Y-%m-%d") if not pd.isna(value) else norm(raw) for value, raw in zip(parsed, series)]


def assert_decision_baseline(frame: pd.DataFrame) -> None:
    if len(frame) != 100 or not frame["review_record_id"].is_unique:
        raise ValueError("Expected exactly 100 unique lead-reviewer confirmation rows.")
    actual_counts = frame["lead_reviewer_final_evidence_layer"].value_counts().to_dict()
    if actual_counts != EXPECTED_COUNTS:
        raise ValueError(f"Lead-reviewer evidence-layer distribution changed: {actual_counts}")
    if set(frame["confirmation_status"]) != {"lead_reviewer_confirmed"}:
        raise ValueError("Expected all user-entered confirmation statuses to be lead_reviewer_confirmed.")
    core = frame[frame["lead_reviewer_final_evidence_layer"] == CORE_A]
    if (core["lead_reviewer_confirmed_primary_structural_family"].map(norm) == "").any():
        raise ValueError("One or more user-confirmed Core A families are missing.")


def build_completed(source: pd.DataFrame) -> pd.DataFrame:
    output = source.copy()
    for index, row in output.iterrows():
        identifier = row["review_record_id"]
        layer = row["lead_reviewer_final_evidence_layer"]
        if layer == CORE_A:
            summary = norm(row["ai_function_or_mechanism_summary_zh"])
            evidence_location = norm(row["evidence_location_or_online_note"])
            structure = norm(row["ai_changed_structure_or_variables_zh"])
            limitation = norm(row["ai_reported_or_inferred_limitation"])
            if not summary or not evidence_location or not structure:
                raise ValueError(f"Insufficient AI evidence fields for confirmed Core A record: {identifier}")
            output.at[index, "lead_reviewer_confirmed_function_or_mechanism_summary"] = summary
            output.at[index, "lead_reviewer_confirmed_equation_or_evidence_note"] = (
                f"证据位置：{evidence_location}；结构或变量变化：{structure}"
            )
            output.at[index, "lead_reviewer_confirmed_limitation_or_future_implication"] = (
                limitation or EXTERNAL_CORE_A_LIMITATIONS.get(identifier, "")
            )
            if not norm(output.at[index, "lead_reviewer_confirmed_limitation_or_future_implication"]):
                raise ValueError(f"Missing confirmed limitation/future implication for Core A record: {identifier}")
        else:
            if row["confirmation_stream"] == "online_only_working_core_A":
                reason = ONLINE_ONLY_EXCLUSION_REASON
            else:
                reason = norm(row["ai_reason_zh"])
            if not reason:
                raise ValueError(f"Missing authorised non-Core-A reason source for record: {identifier}")
            output.at[index, "lead_reviewer_reason_or_override"] = reason
        if norm(row["scope_risk_flag"]):
            output.at[index, "lead_reviewer_overlap_or_duplicate_disposition"] = (
                "related_model_lineage_retained_as_distinct_core_A_study"
                if identifier in RELATED_CORE_A_IDS
                else DISPOSITION_BY_LAYER[layer]
            )
        output.at[index, "lead_reviewer_confirmed_at"] = CONFIRMATION_DATE
    return output


def write_preparation_audit(source: pd.DataFrame, completed: pd.DataFrame, official_status: str) -> None:
    source_dates = pd.to_datetime(source["lead_reviewer_confirmed_at"], errors="coerce")
    core = completed[completed["lead_reviewer_final_evidence_layer"] == CORE_A]
    non_core = completed[completed["lead_reviewer_final_evidence_layer"] != CORE_A]
    risky = completed[completed["scope_risk_flag"].map(norm) != ""]
    counts_lines = "\n".join(
        f"- `{key}`: `{value}`" for key, value in EXPECTED_COUNTS.items()
    )
    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    AUDIT_MD.write_text(
        "# Lead Reviewer Confirmation Workbook Completion Audit - PRISMA v2\n\n"
        f"- Generated: `{timestamp}`\n"
        f"- Official workbook completion status: `{official_status}`.\n"
        "- Authority: the lead reviewer confirmed the evidence-layer judgments and authorised completion of blank narrative fields using the prepared AI-assisted extraction evidence.\n"
        f"- Pre-completion backup: `{BACKUP_XLSX.relative_to(ROOT)}` (`sha256={sha256(BACKUP_XLSX)}`).\n"
        f"- Original blank-template CSV preserved unchanged during completion preparation: `{SOURCE_TEMPLATE_CSV.name}`.\n\n"
        "## Preserved Lead-Reviewer Entries\n\n"
        "- `lead_reviewer_final_evidence_layer`: retained without change.\n"
        "- `lead_reviewer_confirmed_primary_structural_family`: retained without change.\n"
        "- `lead_reviewer_confirmed_cross_cutting_tags`: retained without standardising synonyms at this stage.\n"
        "- `confirmation_status`: retained as `lead_reviewer_confirmed` for all 100 records.\n\n"
        "## Evidence-Layer Distribution Retained\n\n"
        f"{counts_lines}\n\n"
        "## Authorised Completion Actions\n\n"
        f"- Core A narrative evidence fields completed from the approved AI-assisted extraction fields: `{len(core)}` records.\n"
        f"- Non-Core-A reason fields completed from approved AI reason text or the lead-reviewer online-reading exclusion statement: `{len(non_core)}` records.\n"
        f"- Records with scope/overlap disposition populated: `{len(risky)}` records.\n"
        f"- Date correction: the source workbook contained `{source_dates.nunique()}` sequential dates from `{source_dates.min().date()}` to `{source_dates.max().date()}`; all confirmation dates were corrected to `{CONFIRMATION_DATE}` as directed by the lead reviewer.\n"
        "- AI-assisted narrative completion must be disclosed in subsequent manuscript preparation; these completed narrative fields are not represented as independently hand-written extraction notes.\n\n"
        "## Model-Lineage Disposition\n\n"
        "- `BPRVDFV2000006` and `BPRVDFV2000253` are retained as distinct Core A studies within a related signalised-VDF model lineage.\n"
        "- `BPRVDFV2000135` and `BPRVDFV2000440` are retained as distinct Core A studies within a related Sichuan-Tibet impedance model lineage.\n"
        "- Their later timeline representation must link the related studies rather than describe four wholly independent model origins.\n"
        "- Non-Core-A related records remain available as supporting or excluded evidence and are not treated as new model origins.\n",
        encoding="utf-8",
    )


def prepare() -> None:
    if not BACKUP_XLSX.exists():
        raise FileNotFoundError("Read-only pre-completion backup must exist before preparation.")
    source = read_xlsx(SOURCE_XLSX)
    backup = read_xlsx(BACKUP_XLSX)
    assert_decision_baseline(source)
    assert_decision_baseline(backup)
    for column in PRESERVED_HUMAN_COLUMNS:
        if source[column].map(norm).tolist() != backup[column].map(norm).tolist():
            raise RuntimeError(f"Official workbook no longer matches the protected backup in {column}.")
    completed = build_completed(source)
    completed.to_csv(COMPLETED_CSV, index=False, encoding="utf-8-sig")
    payload_rows = completed[TARGET_COLUMNS].copy()
    payload_rows["lead_reviewer_confirmed_at"] = CONFIRMATION_DATE
    payload = {
        "source_xlsx_sha256": sha256(SOURCE_XLSX),
        "backup_xlsx_sha256": sha256(BACKUP_XLSX),
        "confirmation_date": CONFIRMATION_DATE,
        "review_record_ids": completed["review_record_id"].tolist(),
        "columns_to_write": TARGET_COLUMNS,
        "rows": payload_rows.to_dict("records"),
    }
    PAYLOAD_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    write_preparation_audit(source, completed, "payload_prepared_pending_workbook_export_validation")
    print(f"completed_csv={COMPLETED_CSV};rows={len(completed)}")
    print(f"payload={PAYLOAD_JSON};columns_to_write={len(TARGET_COLUMNS)}")
    print(f"audit={AUDIT_MD}")


def validate_applied() -> None:
    actual = read_xlsx(SOURCE_XLSX)
    completed = pd.read_csv(COMPLETED_CSV, keep_default_na=False)
    backup = read_xlsx(BACKUP_XLSX)
    assert_decision_baseline(actual)
    assert_decision_baseline(completed)
    for column in PRESERVED_HUMAN_COLUMNS:
        if actual[column].map(norm).tolist() != backup[column].map(norm).tolist():
            raise RuntimeError(f"Updated official workbook altered preserved human field: {column}.")
    for column in AI_COMPLETED_COLUMNS:
        if actual[column].map(norm).tolist() != completed[column].map(norm).tolist():
            raise RuntimeError(f"Updated official workbook does not match completed mirror in {column}.")
    if set(normalized_date_column(actual["lead_reviewer_confirmed_at"])) != {CONFIRMATION_DATE}:
        raise RuntimeError("Updated official workbook confirmation dates are not uniformly corrected.")
    core = actual[actual["lead_reviewer_final_evidence_layer"] == CORE_A]
    noncore = actual[actual["lead_reviewer_final_evidence_layer"] != CORE_A]
    risky = actual[actual["scope_risk_flag"].map(norm) != ""]
    required_core = [
        "lead_reviewer_confirmed_primary_structural_family",
        "lead_reviewer_confirmed_function_or_mechanism_summary",
        "lead_reviewer_confirmed_equation_or_evidence_note",
        "lead_reviewer_confirmed_limitation_or_future_implication",
    ]
    if any((core[column].map(norm) == "").any() for column in required_core):
        raise RuntimeError("Updated official workbook has incomplete Core A evidence fields.")
    if (noncore["lead_reviewer_reason_or_override"].map(norm) == "").any():
        raise RuntimeError("Updated official workbook has incomplete non-Core-A reasons.")
    if (risky["lead_reviewer_overlap_or_duplicate_disposition"].map(norm) == "").any():
        raise RuntimeError("Updated official workbook has unresolved scope/overlap flags.")
    write_preparation_audit(backup, completed, "validated_completed_workbook_ready_for_gate_audit")
    print(f"validated_xlsx={SOURCE_XLSX};rows={len(actual)}")
    print(f"core_A={len(core)};non_core={len(noncore)};risk_dispositions={len(risky)};date={CONFIRMATION_DATE}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--validate-applied", action="store_true")
    args = parser.parse_args()
    if args.validate_applied:
        validate_applied()
    else:
        prepare()


if __name__ == "__main__":
    main()
