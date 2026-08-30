#!/usr/bin/env python3
"""Gate final Core A and PRISMA outputs on lead-reviewer confirmation.

The input master workbook/CSV contains AI-assisted evidence suggestions and
blank lead-reviewer fields on creation. Until every required confirmation is
completed, this script reports readiness only and cannot emit final evidence
or PRISMA count artifacts.
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = (
    ROOT
    / "data"
    / "extracted"
    / "prisma_v2"
    / "lead_reviewer_final_evidence_confirmation_master_prisma_v2.csv"
)
EXTRACTED = ROOT / "data" / "extracted" / "prisma_v2"
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
MERGED_REGISTER = EXTRACTED / "merged_full_text_assessment_register_prisma_v2.csv"
CONFIRMED_MERGED_REGISTER = EXTRACTED / "merged_full_text_assessment_register_lead_confirmed_prisma_v2.csv"
CONFIRMED_CORE_A_MATRIX = EXTRACTED / "validated_core_A_extraction_matrix_lead_confirmed_prisma_v2.csv"
CONFIRMED_SUPPORTING_REGISTER = (
    EXTRACTED / "supporting_evidence_register_lead_confirmed_core_B_secondary_contextual_prisma_v2.csv"
)
FINAL_COUNTS = TABLES / "prisma_full_text_final_counts_after_lead_confirmation_prisma_v2.csv"
FINAL_VALIDATION = LOGS / "final_core_A_and_prisma_after_lead_confirmation_validation_prisma_v2.md"

ALLOWED_LAYERS = {
    "include_core_A_original_method",
    "include_core_B_method_evidence",
    "structured_secondary",
    "contextual_background",
    "exclude_application_only",
    "exclude_out_of_scope",
}
ALLOWED_STATUSES = {"lead_reviewer_confirmed", "lead_reviewer_overridden"}
CORE_A = "include_core_A_original_method"


def read_input(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".xlsx":
        return pd.read_excel(path, keep_default_na=False)
    return pd.read_csv(path, keep_default_na=False)


def nonblank(row: pd.Series, column: str) -> bool:
    return bool(str(row.get(column, "")).strip())


def incomplete_reasons(row: pd.Series) -> list[str]:
    reasons: list[str] = []
    layer = str(row.get("lead_reviewer_final_evidence_layer", "")).strip()
    status = str(row.get("confirmation_status", "")).strip()
    if layer not in ALLOWED_LAYERS:
        reasons.append("missing_or_invalid_final_evidence_layer")
    if status not in ALLOWED_STATUSES:
        reasons.append("missing_confirmation_status")
    if not nonblank(row, "lead_reviewer_confirmed_at"):
        reasons.append("missing_confirmation_date")
    if layer == CORE_A:
        for column in [
            "lead_reviewer_confirmed_primary_structural_family",
            "lead_reviewer_confirmed_function_or_mechanism_summary",
            "lead_reviewer_confirmed_equation_or_evidence_note",
            "lead_reviewer_confirmed_limitation_or_future_implication",
        ]:
            if not nonblank(row, column):
                reasons.append(f"missing_{column}")
    elif layer in ALLOWED_LAYERS and not nonblank(row, "lead_reviewer_reason_or_override"):
        reasons.append("missing_non_core_reason")
    if nonblank(row, "scope_risk_flag") and not nonblank(
        row, "lead_reviewer_overlap_or_duplicate_disposition"
    ):
        reasons.append("unresolved_scope_or_overlap_flag")
    return reasons


def validate_ready(master: pd.DataFrame) -> pd.DataFrame:
    issues = []
    for _, row in master.iterrows():
        reasons = incomplete_reasons(row)
        if reasons:
            issues.append(
                {
                    "review_record_id": row.get("review_record_id", ""),
                    "confirmation_stream": row.get("confirmation_stream", ""),
                    "confirmation_priority": row.get("confirmation_priority", ""),
                    "readiness_issues": "; ".join(reasons),
                }
            )
    return pd.DataFrame(issues)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument(
        "--audit-only",
        action="store_true",
        help="Check completion status without emitting any final outputs.",
    )
    args = parser.parse_args()

    master = read_input(args.input)
    required = {
        "review_record_id",
        "lead_reviewer_final_evidence_layer",
        "lead_reviewer_confirmed_primary_structural_family",
        "lead_reviewer_confirmed_function_or_mechanism_summary",
        "lead_reviewer_confirmed_equation_or_evidence_note",
        "lead_reviewer_confirmed_limitation_or_future_implication",
        "lead_reviewer_overlap_or_duplicate_disposition",
        "lead_reviewer_reason_or_override",
        "lead_reviewer_confirmed_at",
        "confirmation_status",
    }
    missing = sorted(required - set(master.columns))
    if missing:
        raise ValueError(f"Input lacks required confirmation fields: {missing}")
    if len(master) != 100 or not master["review_record_id"].is_unique:
        raise ValueError("Final confirmation gate requires exactly 100 unique confirmation records.")

    issues = validate_ready(master)
    if not issues.empty:
        print(f"NOT_READY: {len(issues)} of {len(master)} records still require lead-reviewer confirmation.")
        print("No final Core A or final PRISMA outputs were generated.")
        if args.audit_only:
            print(issues.head(10).to_string(index=False))
            return
        raise SystemExit(2)
    if args.audit_only:
        print("READY: all 100 evidence confirmation records pass the gate.")
        print("Audit-only mode: no final Core A or final PRISMA outputs were generated.")
        return

    merged = pd.read_csv(MERGED_REGISTER, keep_default_na=False)
    master_ids = set(master["review_record_id"])
    merged_ids = set(merged["review_record_id"])
    if not master_ids.issubset(merged_ids):
        raise ValueError(
            f"Confirmed master records absent from merged register: {sorted(master_ids - merged_ids)}"
        )

    final_register = merged.copy()
    for column in [
        "lead_reviewer_final_evidence_layer",
        "lead_reviewer_final_reason_or_override",
        "lead_reviewer_final_confirmed_at",
        "lead_reviewer_final_confirmation_status",
    ]:
        final_register[column] = ""
    lookup = master.set_index("review_record_id")
    mask = final_register["review_record_id"].isin(master_ids)
    for index in final_register.index[mask]:
        source = lookup.loc[final_register.at[index, "review_record_id"]]
        layer = source["lead_reviewer_final_evidence_layer"]
        final_register.at[index, "protocol_adjudicated_evidence_layer"] = layer
        final_register.at[index, "lead_reviewer_final_evidence_layer"] = layer
        final_register.at[index, "lead_reviewer_final_reason_or_override"] = source[
            "lead_reviewer_reason_or_override"
        ]
        final_register.at[index, "lead_reviewer_final_confirmed_at"] = source[
            "lead_reviewer_confirmed_at"
        ]
        final_register.at[index, "lead_reviewer_final_confirmation_status"] = source[
            "confirmation_status"
        ]
        final_register.at[index, "decision_confirmed_status"] = (
            "lead_reviewer_full_text_evidence_layer_confirmed"
        )
    if (
        final_register.loc[
            final_register["count_in_unique_assessed_studies"] == "yes",
            "protocol_adjudicated_evidence_layer",
        ]
        == "pending_lead_reviewer_full_text_decision"
    ).any():
        raise RuntimeError("Pending full-text evidence layer remains after confirmation update.")

    final_register.to_csv(CONFIRMED_MERGED_REGISTER, index=False, encoding="utf-8-sig")
    confirmed_core_a = master[master["lead_reviewer_final_evidence_layer"] == CORE_A].copy()
    confirmed_core_a.to_csv(CONFIRMED_CORE_A_MATRIX, index=False, encoding="utf-8-sig")
    supporting_layers = {
        "include_core_B_method_evidence",
        "structured_secondary",
        "contextual_background",
    }
    confirmed_supporting = final_register[
        (final_register["count_in_unique_assessed_studies"] == "yes")
        & final_register["protocol_adjudicated_evidence_layer"].isin(supporting_layers)
    ].copy()
    confirmed_supporting.to_csv(CONFIRMED_SUPPORTING_REGISTER, index=False, encoding="utf-8-sig")

    counted = final_register[final_register["count_in_unique_assessed_studies"] == "yes"]
    counts = (
        counted.groupby("protocol_adjudicated_evidence_layer")
        .size()
        .reset_index(name="unique_study_identities")
        .rename(columns={"protocol_adjudicated_evidence_layer": "final_full_text_evidence_layer"})
    )
    counts["basis"] = "lead_reviewer_confirmed_full_text_roles_after_language_and_duplicate_handling"
    counts.to_csv(FINAL_COUNTS, index=False, encoding="utf-8-sig")
    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    FINAL_VALIDATION.write_text(
        "# Final Core A And PRISMA Confirmation-Gate Validation\n\n"
        f"- Generated: `{timestamp}`\n"
        "- Gate status: `PASS`; all 100 required evidence confirmation tasks were completed by the lead reviewer.\n"
        f"- Full-text report records retained in reconciled register: `{len(final_register)}`.\n"
        f"- Counted unique study identities after confirmed duplicates: `{len(counted)}`.\n"
        f"- Confirmed Core A primary-synthesis records: `{len(confirmed_core_a)}`.\n"
        "- Final full-text evidence-layer counts are taken only from the lead-confirmed merged register and exclude confirmed duplicate report copies.\n",
        encoding="utf-8",
    )
    print("READY: all 100 evidence confirmation records pass the gate.")
    print(f"confirmed_register={CONFIRMED_MERGED_REGISTER}")
    print(f"confirmed_core_A_matrix={CONFIRMED_CORE_A_MATRIX};rows={len(confirmed_core_a)}")
    print(f"confirmed_supporting_register={CONFIRMED_SUPPORTING_REGISTER};rows={len(confirmed_supporting)}")
    print(f"final_counts={FINAL_COUNTS}")


if __name__ == "__main__":
    main()
