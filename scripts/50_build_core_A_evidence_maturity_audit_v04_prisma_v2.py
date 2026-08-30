#!/usr/bin/env python3
"""Build the study-level evidence-maturity audit supporting manuscript v04.

This is a synthesis-coding aid derived from the lead-confirmed Core A register
and the extraction text already present in that register. It does not alter
eligibility or structural-family decisions. Because maturity coding is new to
v04, its lead-reviewer confirmation fields remain blank until reviewed.
"""

from __future__ import annotations

import csv
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
EXTRACTED = ROOT / "data" / "extracted" / "prisma_v2"
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
CORE = EXTRACTED / "validated_core_A_extraction_matrix_lead_confirmed_prisma_v2.csv"
DETAIL = EXTRACTED / "core_A_evidence_maturity_audit_v04_ai_assisted_pending_confirmation_prisma_v2.csv"
SUMMARY = TABLES / "table3_evidence_maturity_matrix_v04_ai_assisted_pending_confirmation_prisma_v2.csv"
VALIDATION = LOGS / "core_A_evidence_maturity_audit_v04_validation_prisma_v2.md"

FAMILY_ORDER = [
    "bpr_power_family",
    "alternative_static_analytic_vdf",
    "flow_speed_density_or_fd_derived_function",
    "capacity_queue_or_oversaturation_based_function",
    "stochastic_reliability_uncertainty_embedded_function",
    "dynamic_time_dependent_link_performance_function",
    "data_driven_or_hybrid_impedance_function",
]
FAMILY_LABEL = {
    "bpr_power_family": "BPR power modifications",
    "alternative_static_analytic_vdf": "Alternative static analytic VDF",
    "flow_speed_density_or_fd_derived_function": "Flow-speed-density / FD-derived",
    "capacity_queue_or_oversaturation_based_function": "Capacity / queue / oversaturation",
    "stochastic_reliability_uncertainty_embedded_function": "Stochastic / reliability / uncertainty",
    "dynamic_time_dependent_link_performance_function": "Dynamic / time-dependent",
    "data_driven_or_hybrid_impedance_function": "Data-driven / hybrid impedance",
}

# Conservative coding sets derived from explicit phrases in the existing extraction
# fields. Absence from a set means "not identified in extracted reporting", not
# proof that the original report contains no such evidence.
CALIBRATED = {
    "BPRVDFV2000826", "BPRVDFV2001016", "BPRVDFV2000545", "BPRVDFV2000239",
    "BPRVDFV2000214", "BPRVDFV2000271", "BPRVDFV2000430", "BPRVDFV2000431",
    "BPRVDFV2000256", "BPRVDFV2000120", "BPRVDFV2000443", "BPRVDFV2000249",
    "BPRVDFV2000257", "BPRVDFV2000292", "BPRVDFV2000230", "BPRVDFV2000586",
    "BPRVDFV2000007", "BPRVDFV2000375", "BPRVDFV2000447", "BPRVDFV2000065",
    "BPRVDFV2000451", "BPRVDFV2000130", "BPRVDFV2000131", "BPRVDFV2000132",
    "BPRVDFV2000251", "BPRVDFV2000004", "BPRVDFV2000252", "BPRVDFV2000352",
    "BPRVDFV2000588", "BPRVDFV2000422", "BPRVDFV2000817", "BPRVDFV2000006",
    "BPRVDFV2000253", "BPRVDFV2000343", "BPRVDFV2000561", "BPRVDFV2000310",
    "BPRVDFV2000345", "BPRVDFV2000453",
}
VALIDATED = {
    "BPRVDFV2000271", "BPRVDFV2000431", "BPRVDFV2000256", "BPRVDFV2000120",
    "BPRVDFV2000249", "BPRVDFV2000257", "BPRVDFV2000586", "BPRVDFV2000007",
    "BPRVDFV2000451", "BPRVDFV2000131", "BPRVDFV2000588", "BPRVDFV2000422",
    "BPRVDFV2000817", "BPRVDFV2000006", "BPRVDFV2000253", "BPRVDFV2000561",
    "BPRVDFV2000453",
}
CROSS_SETTING_TRANSFER = {
    "BPRVDFV2000271", "BPRVDFV2000257",
}
NETWORK_ASSIGNMENT_TEST = {
    "BPRVDFV2000479", "BPRVDFV2001043", "BPRVDFV2001230", "BPRVDFV2000249",
    "BPRVDFV2000370", "BPRVDFV2000572", "BPRVDFV2000135", "BPRVDFV2000440",
    "BPRVDFV2000453", "BPRVDFV2000520",
}
UNCERTAINTY_REPRESENTATION = {
    "BPRVDFV2001043", "BPRVDFV2000430", "BPRVDFV2000249", "BPRVDFV2000292",
    "BPRVDFV2000447", "BPRVDFV2001046", "BPRVDFV2000228", "BPRVDFV2000551",
    "BPRVDFV2000135", "BPRVDFV2000440", "BPRVDFV2000345", "EXTBPR0006",
}


def write_rows(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def indicator(record_id: str, members: set[str]) -> str:
    return "reported_in_extracted_evidence" if record_id in members else "not_identified_in_extracted_evidence"


def evidence_basis(row: pd.Series) -> str:
    fragments = []
    for column in [
        "ai_calibration_or_estimation_procedure",
        "ai_evaluation_metrics_and_validation_strategy",
        "ai_transferability_or_uncertainty_evidence",
        "lead_reviewer_confirmed_limitation_or_future_implication",
    ]:
        text = str(row[column]).strip()
        if text:
            fragments.append(text)
    return " | ".join(fragments)


def build_detail(core: pd.DataFrame) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for _, source in core.sort_values(["year", "review_record_id"]).iterrows():
        record_id = source["review_record_id"]
        rows.append(
            {
                "review_record_id": record_id,
                "title": source["title"],
                "year": source["year"],
                "primary_structural_family": source["lead_reviewer_confirmed_primary_structural_family"],
                "formulated_new_or_modified_function": "confirmed_core_A_model_origin",
                "calibrated_empirical_or_high_fidelity_simulation": indicator(record_id, CALIBRATED),
                "validated_independent_or_out_of_sample": indicator(record_id, VALIDATED),
                "cross_setting_transfer_test": indicator(record_id, CROSS_SETTING_TRANSFER),
                "network_assignment_or_convergence_test": indicator(record_id, NETWORK_ASSIGNMENT_TEST),
                "uncertainty_representation_or_quantification": indicator(record_id, UNCERTAINTY_REPRESENTATION),
                "extracted_evidence_basis": evidence_basis(source),
                "full_text_evidence_location": source["evidence_location_or_online_note"],
                "coding_basis": "AI-assisted synthesis coding from lead-confirmed Core A identity/family and existing extracted reporting fields",
                "coding_status": "pending_lead_reviewer_maturity_confirmation",
                "lead_reviewer_maturity_confirmation": "",
                "lead_reviewer_maturity_notes": "",
            }
        )
    return rows


def n_reported(group: pd.DataFrame, column: str) -> int:
    return int((group[column] == "reported_in_extracted_evidence").sum())


def build_summary(detail: pd.DataFrame) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for family in FAMILY_ORDER:
        group = detail[detail["primary_structural_family"] == family]
        n = len(group)
        calibrated = n_reported(group, "calibrated_empirical_or_high_fidelity_simulation")
        validated = n_reported(group, "validated_independent_or_out_of_sample")
        transfer = n_reported(group, "cross_setting_transfer_test")
        network = n_reported(group, "network_assignment_or_convergence_test")
        uncertainty = n_reported(group, "uncertainty_representation_or_quantification")
        rows.append(
            {
                "structural_family": FAMILY_LABEL[family],
                "n_core_A": n,
                "formulated_n": f"{n}/{n}",
                "calibrated_n": f"{calibrated}/{n}",
                "validated_n": f"{validated}/{n}",
                "cross_setting_transfer_n": f"{transfer}/{n}",
                "assignment_or_convergence_test_n": f"{network}/{n}",
                "uncertainty_representation_n": f"{uncertainty}/{n}",
                "interpretive_boundary": "Counts indicate evidence reported in extracted fields; absence means not identified, not confirmed absence in the source.",
                "confirmation_status": "pending_lead_reviewer_maturity_confirmation",
            }
        )
    rows.append(
        {
            "structural_family": "All Core A studies",
            "n_core_A": len(detail),
            "formulated_n": f"{len(detail)}/{len(detail)}",
            "calibrated_n": f"{n_reported(detail, 'calibrated_empirical_or_high_fidelity_simulation')}/{len(detail)}",
            "validated_n": f"{n_reported(detail, 'validated_independent_or_out_of_sample')}/{len(detail)}",
            "cross_setting_transfer_n": f"{n_reported(detail, 'cross_setting_transfer_test')}/{len(detail)}",
            "assignment_or_convergence_test_n": f"{n_reported(detail, 'network_assignment_or_convergence_test')}/{len(detail)}",
            "uncertainty_representation_n": f"{n_reported(detail, 'uncertainty_representation_or_quantification')}/{len(detail)}",
            "interpretive_boundary": "Overall audit total; confirmation is required before manuscript submission.",
            "confirmation_status": "pending_lead_reviewer_maturity_confirmation",
        }
    )
    return rows


def main() -> None:
    core = pd.read_csv(CORE, keep_default_na=False)
    assert len(core) == 56
    ids = set(core["review_record_id"])
    for dimension, members in {
        "calibrated": CALIBRATED,
        "validated": VALIDATED,
        "transfer": CROSS_SETTING_TRANSFER,
        "network": NETWORK_ASSIGNMENT_TEST,
        "uncertainty": UNCERTAINTY_REPRESENTATION,
    }.items():
        missing = members - ids
        assert not missing, f"{dimension} coding contains non-Core A IDs: {sorted(missing)}"
    detail_rows = build_detail(core)
    detail = pd.DataFrame(detail_rows)
    summary_rows = build_summary(detail)
    write_rows(DETAIL, detail_rows)
    write_rows(SUMMARY, summary_rows)
    totals = Counter()
    for column in [
        "calibrated_empirical_or_high_fidelity_simulation",
        "validated_independent_or_out_of_sample",
        "cross_setting_transfer_test",
        "network_assignment_or_convergence_test",
        "uncertainty_representation_or_quantification",
    ]:
        totals[column] = n_reported(detail, column)
    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    VALIDATION.write_text(
        "# Core A Evidence Maturity Audit v04 Validation\n\n"
        f"- Generated: `{timestamp}`\n"
        "- Status: `PREPARED_FOR_LEAD_REVIEWER_CONFIRMATION`.\n"
        "- The audit contains `56` rows, one per lead-confirmed Core A study; it does not change Core A eligibility or family assignment.\n"
        "- Formulation status follows the lead-confirmed Core A identity; all other maturity fields are new AI-assisted synthesis coding derived conservatively from existing extraction reporting.\n"
        "- `not_identified_in_extracted_evidence` is not interpreted as confirmed absence from the original report.\n"
        f"- Evidence reported in extracted fields: calibration/estimation `{totals['calibrated_empirical_or_high_fidelity_simulation']}/56`; independent/out-of-sample validation `{totals['validated_independent_or_out_of_sample']}/56`; cross-setting transfer `{totals['cross_setting_transfer_test']}/56`; network assignment/convergence test `{totals['network_assignment_or_convergence_test']}/56`; uncertainty representation/quantification `{totals['uncertainty_representation_or_quantification']}/56`.\n"
        "- Table 3 may be treated as a submission-ready finding only after lead-reviewer confirmation of this newly introduced maturity coding.\n",
        encoding="utf-8",
    )
    print(
        "PREPARED maturity_rows=56 "
        f"calibrated={totals['calibrated_empirical_or_high_fidelity_simulation']} "
        f"validated={totals['validated_independent_or_out_of_sample']} "
        f"transfer={totals['cross_setting_transfer_test']} "
        f"network={totals['network_assignment_or_convergence_test']} "
        f"uncertainty={totals['uncertainty_representation_or_quantification']}"
    )
    print(f"detail={DETAIL}")
    print(f"summary={SUMMARY}")
    print(f"validation={VALIDATION}")


if __name__ == "__main__":
    main()
