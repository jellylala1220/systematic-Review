#!/usr/bin/env python3
"""Build the final lead-reviewer evidence confirmation entry sheet.

This script consolidates AI-assisted extraction suggestions and online-only
evidence-note tasks into one review aid. It does not convert AI suggestions
into eligibility decisions and does not generate a final Core A count.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
EXTRACTED = ROOT / "data" / "extracted" / "prisma_v2"
PROCESSED = ROOT / "data" / "processed" / "prisma_v2"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"

LOCAL_PACKET = EXTRACTED / "lead_reviewer_local_markdown_coreA_evidence_confirmation_workbook_prisma_v2.csv"
ADDED_PACKET = EXTRACTED / "ai_assisted_pending_added_studies_adjudication_packet_prisma_v2.csv"
CORE_A_MATRIX = EXTRACTED / "validated_core_A_extraction_matrix_prisma_v2.csv"
MERGED_REGISTER = EXTRACTED / "merged_full_text_assessment_register_prisma_v2.csv"
LEGACY_QUEUE = EXTRACTED / "lead_reviewer_next_confirmation_queue_prisma_v2.csv"

OUTPUT = EXTRACTED / "lead_reviewer_final_evidence_confirmation_master_prisma_v2.csv"
OVERLAP_AUDIT = LOGS / "lead_reviewer_high_risk_overlap_and_scope_audit_prisma_v2.csv"
VALIDATION = LOGS / "lead_reviewer_final_evidence_confirmation_master_validation_prisma_v2.md"

HUMAN_SOURCE_FILES = (
    PROCESSED / "manual_review_translation_table_core_226_prisma_v2.xlsx",
    PROCESSED / "human_core_A_pdf_retrieval_status_prisma_v2.csv",
    PROCESSED / "human_core_A_supplementary_core_candidates_prisma_v2.xlsx",
)
FORMAL_SOURCE_FILES = HUMAN_SOURCE_FILES + (CORE_A_MATRIX, MERGED_REGISTER)

MASTER_COLUMNS = [
    "confirmation_order",
    "confirmation_stream",
    "confirmation_priority",
    "assessment_record_id",
    "review_record_id",
    "study_identity_id",
    "identification_route",
    "title",
    "authors",
    "year",
    "venue",
    "doi",
    "full_text_access_mode",
    "local_markdown_path",
    "current_protocol_layer",
    "ai_recommended_evidence_layer",
    "ai_confidence",
    "ai_reason_zh",
    "ai_proposed_primary_structural_family",
    "ai_proposed_cross_cutting_tags",
    "ai_function_or_mechanism_summary_zh",
    "ai_baseline_comparator",
    "ai_changed_structure_or_variables_zh",
    "ai_calibration_or_estimation_procedure",
    "ai_road_environment_and_traffic_regime",
    "ai_data_source_and_application_setting",
    "ai_evaluation_metrics_and_validation_strategy",
    "ai_transferability_or_uncertainty_evidence",
    "ai_reported_or_inferred_limitation",
    "ai_implication_for_next_generation_bpr_vdf",
    "evidence_location_or_online_note",
    "scope_risk_flag",
    "lead_reviewer_final_evidence_layer",
    "lead_reviewer_confirmed_primary_structural_family",
    "lead_reviewer_confirmed_cross_cutting_tags",
    "lead_reviewer_confirmed_function_or_mechanism_summary",
    "lead_reviewer_confirmed_equation_or_evidence_note",
    "lead_reviewer_confirmed_limitation_or_future_implication",
    "lead_reviewer_overlap_or_duplicate_disposition",
    "lead_reviewer_reason_or_override",
    "lead_reviewer_confirmed_at",
    "confirmation_status",
]

OVERLAP_ITEMS = [
    {
        "audit_group_id": "RELATED_MODEL_SIGNAL_VDF_2016_2017",
        "review_record_ids": "BPRVDFV2000006; BPRVDFV2000253",
        "risk_type": "related_model_or_report_chain",
        "audit_reason_zh": "两条记录均涉及 signalised condition 下的新 VDF/So-Stevanovic VDF，可能是同一模型的连续发表或扩展报告。",
        "required_lead_reviewer_action_zh": "判断其是否为不同方法贡献；若为同一模型链，timeline 中区分首次提出与后续验证，避免双重计量。",
        "lead_reviewer_disposition": "",
    },
    {
        "audit_group_id": "RELATED_MODEL_SICHUAN_TIBET_2021",
        "review_record_ids": "BPRVDFV2000135; BPRVDFV2000440",
        "risk_type": "overlapping_method_application_reports",
        "audit_reason_zh": "两条记录均针对不确定供需条件下的 Sichuan-Tibet road impedance/assignment，模型与证据可能高度重叠。",
        "required_lead_reviewer_action_zh": "阅读全文确认独立结构贡献、共享模型或伴随发表关系；记录是否按一个模型证据链处理。",
        "lead_reviewer_disposition": "",
    },
    {
        "audit_group_id": "RELATED_OVERSATURATION_DEMAND_METHOD",
        "review_record_ids": "SUPP010236; BPRVDFV2000448",
        "risk_type": "supplementary_and_main_report_overlap",
        "audit_reason_zh": "补充来源与主数据库记录可能属于 oversaturation demand-estimation 方法的报告/论文版本。",
        "required_lead_reviewer_action_zh": "核对标题、作者、方程和出处；若重复，仅保留规范 study identity 并保留 provenance。",
        "lead_reviewer_disposition": "",
    },
    {
        "audit_group_id": "FUNCTION_SCOPE_SIGNAL_OFFSET_LPF",
        "review_record_ids": "BPRVDFV2000210",
        "risk_type": "assignment_compatibility_boundary",
        "audit_reason_zh": "文献提出 extended link performance function，但当前证据提示其重点可能为 signal offset/platoon delay control，而非 assignment-compatible VDF。",
        "required_lead_reviewer_action_zh": "确认是否满足主 synthesis 对道路分配/阻抗函数结构贡献的边界。",
        "lead_reviewer_disposition": "",
    },
    {
        "audit_group_id": "FOLLOW_UP_REUSE_ISB_BPR",
        "review_record_ids": "BPRVDFV2000060; BPRVDFV2000228",
        "risk_type": "new_model_versus_reuse_boundary",
        "audit_reason_zh": "后续研究可能复用或扩展先前 ISB-BPR 函数，而非再次提出独立新函数。",
        "required_lead_reviewer_action_zh": "确认各报告在演变叙事中的角色：原始函数提出、参数验证或后续应用。",
        "lead_reviewer_disposition": "",
    },
    {
        "audit_group_id": "CITED_ORIGINAL_IMPROVED_CONICAL",
        "review_record_ids": "BPRVDFV2000571",
        "risk_type": "cited_origin_required",
        "audit_reason_zh": "该报告可能使用来自被引来源的 improved conical function，而不是首创该结构。",
        "required_lead_reviewer_action_zh": "确认函数原创出处；若为复用，降为 method evidence 或追踪原始函数来源。",
        "lead_reviewer_disposition": "",
    },
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(path)
    return pd.read_csv(path, keep_default_na=False)


def text(value: object) -> str:
    return "" if value is None else str(value)


def append_flag(current: str, addition: str) -> str:
    parts = [value.strip() for value in current.split(";") if value.strip()]
    if addition not in parts:
        parts.append(addition)
    return "; ".join(parts)


def local_rows(local: pd.DataFrame, matrix: pd.DataFrame) -> list[dict[str, str]]:
    matrix_lookup = matrix.set_index("review_record_id", drop=False)
    output: list[dict[str, str]] = []
    for row in local.to_dict("records"):
        identifier = row["review_record_id"]
        source = matrix_lookup.loc[identifier]
        recommended = row["ai_recommended_evidence_layer_after_full_text_read"]
        risk = text(row["scope_risk_flag"])
        if risk or recommended != "include_core_A_original_method":
            priority = "P1_local_boundary_or_downgrade_confirmation"
        else:
            priority = "P2_local_core_function_evidence_confirmation"
        output.append(
            {
                "confirmation_stream": "local_markdown_working_core_A",
                "confirmation_priority": priority,
                "assessment_record_id": row["assessment_record_id"],
                "review_record_id": identifier,
                "study_identity_id": source["study_identity_id"],
                "identification_route": source["identification_route"],
                "title": row["title"],
                "authors": row["authors"],
                "year": row["year"],
                "venue": row["venue"],
                "doi": row["doi"],
                "full_text_access_mode": row["full_text_access_mode"],
                "local_markdown_path": row["local_markdown_path"],
                "current_protocol_layer": row["current_working_evidence_layer"],
                "ai_recommended_evidence_layer": recommended,
                "ai_confidence": row["ai_confidence"],
                "ai_reason_zh": row["ai_reason_zh"],
                "ai_proposed_primary_structural_family": row["proposed_primary_structural_family"],
                "ai_proposed_cross_cutting_tags": row["proposed_cross_cutting_tags"],
                "ai_function_or_mechanism_summary_zh": row["function_or_mechanism_summary_zh"],
                "ai_baseline_comparator": row["baseline_comparator"],
                "ai_changed_structure_or_variables_zh": row["changed_structure_or_variables_zh"],
                "ai_calibration_or_estimation_procedure": row["calibration_or_estimation_procedure"],
                "ai_road_environment_and_traffic_regime": row["road_environment_and_traffic_regime"],
                "ai_data_source_and_application_setting": row["data_source_and_application_setting"],
                "ai_evaluation_metrics_and_validation_strategy": row["evaluation_metrics_and_validation_strategy"],
                "ai_transferability_or_uncertainty_evidence": row["transferability_or_uncertainty_evidence"],
                "ai_reported_or_inferred_limitation": row["reported_or_inferred_limitation"],
                "ai_implication_for_next_generation_bpr_vdf": row["implication_for_next_generation_bpr_vdf"],
                "evidence_location_or_online_note": row["evidence_location"],
                "scope_risk_flag": risk,
            }
        )
    return output


def added_rows(added: pd.DataFrame) -> list[dict[str, str]]:
    output: list[dict[str, str]] = []
    for row in added.to_dict("records"):
        output.append(
            {
                "confirmation_stream": "added_markdown_role_adjudication",
                "confirmation_priority": "P1_added_study_role_adjudication",
                "assessment_record_id": row["assessment_record_id"],
                "review_record_id": row["review_record_id"],
                "study_identity_id": row["review_record_id"],
                "identification_route": row["identification_route"],
                "title": row["title"],
                "authors": row["authors"],
                "year": row["year"],
                "venue": row["venue"],
                "doi": row["doi"],
                "full_text_access_mode": row["full_text_access_mode"],
                "local_markdown_path": row["markdown_path"],
                "current_protocol_layer": row["formal_status_before_packet"],
                "ai_recommended_evidence_layer": row["ai_recommended_decision"],
                "ai_confidence": row["ai_confidence"],
                "ai_reason_zh": row["ai_reason_zh"],
                "ai_proposed_primary_structural_family": row["proposed_primary_structural_family"],
                "ai_proposed_cross_cutting_tags": row["proposed_cross_cutting_tags"],
                "ai_function_or_mechanism_summary_zh": row["model_contribution_assessment_zh"],
                "ai_baseline_comparator": "",
                "ai_changed_structure_or_variables_zh": row["evidence_basis_zh"],
                "ai_calibration_or_estimation_procedure": "",
                "ai_road_environment_and_traffic_regime": "",
                "ai_data_source_and_application_setting": "",
                "ai_evaluation_metrics_and_validation_strategy": "",
                "ai_transferability_or_uncertainty_evidence": "",
                "ai_reported_or_inferred_limitation": "",
                "ai_implication_for_next_generation_bpr_vdf": row["effect_if_confirmed"],
                "evidence_location_or_online_note": row["evidence_location"],
                "scope_risk_flag": row["scope_risk_flag"],
            }
        )
    return output


def online_only_rows(matrix: pd.DataFrame) -> list[dict[str, str]]:
    rows = matrix[matrix["full_text_access_mode"] == "online_read_by_lead_reviewer_not_archived"]
    output: list[dict[str, str]] = []
    for row in rows.to_dict("records"):
        output.append(
            {
                "confirmation_stream": "online_only_working_core_A",
                "confirmation_priority": "P1_online_only_core_A_evidence_note_required",
                "assessment_record_id": row["assessment_record_id"],
                "review_record_id": row["review_record_id"],
                "study_identity_id": row["study_identity_id"],
                "identification_route": row["identification_route"],
                "title": row["title"],
                "authors": row["authors"],
                "year": row["year"],
                "venue": row["venue"],
                "doi": row["doi"],
                "full_text_access_mode": row["full_text_access_mode"],
                "local_markdown_path": "",
                "current_protocol_layer": row["protocol_adjudicated_evidence_layer"],
                "ai_recommended_evidence_layer": "",
                "ai_confidence": "",
                "ai_reason_zh": "该记录由 lead reviewer 报告为在线阅读全文后的 Core A；项目无本地 Markdown，需由 lead reviewer 补录函数证据与结构分类。",
                "ai_proposed_primary_structural_family": "",
                "ai_proposed_cross_cutting_tags": "",
                "ai_function_or_mechanism_summary_zh": "",
                "ai_baseline_comparator": "",
                "ai_changed_structure_or_variables_zh": "",
                "ai_calibration_or_estimation_procedure": "",
                "ai_road_environment_and_traffic_regime": "",
                "ai_data_source_and_application_setting": "",
                "ai_evaluation_metrics_and_validation_strategy": "",
                "ai_transferability_or_uncertainty_evidence": "",
                "ai_reported_or_inferred_limitation": "",
                "ai_implication_for_next_generation_bpr_vdf": "",
                "evidence_location_or_online_note": row["evidence_location_or_online_review_note"],
                "scope_risk_flag": "online_only_evidence_note_required",
            }
        )
    return output


def main() -> None:
    before = {
        str(path.relative_to(ROOT)): sha256(path)
        for path in FORMAL_SOURCE_FILES
        if path.exists()
    }
    local = read(LOCAL_PACKET)
    added = read(ADDED_PACKET)
    matrix = read(CORE_A_MATRIX)
    legacy_queue = read(LEGACY_QUEUE)

    if len(local) != 71:
        raise ValueError(f"Expected 71 local Markdown extraction records; got {len(local)}.")
    if len(added) != 14:
        raise ValueError(f"Expected 14 added Markdown records; got {len(added)}.")
    if sum(matrix["full_text_access_mode"] == "online_read_by_lead_reviewer_not_archived") != 15:
        raise ValueError("Expected 15 online-only working Core A records.")

    records = local_rows(local, matrix) + added_rows(added) + online_only_rows(matrix)
    master = pd.DataFrame(records)
    if len(master) != 100:
        raise ValueError(f"Expected 100 confirmation tasks; got {len(master)}.")
    if not master["review_record_id"].is_unique:
        duplicates = master.loc[master["review_record_id"].duplicated(False), "review_record_id"].tolist()
        raise ValueError(f"Confirmation master includes duplicate record identifiers: {duplicates}")
    if set(master["assessment_record_id"]) != set(legacy_queue["assessment_record_id"]):
        raise ValueError("Enhanced confirmation master does not cover exactly the established 100-task queue.")

    flagged_records: dict[str, str] = {}
    for item in OVERLAP_ITEMS:
        for identifier in item["review_record_ids"].split("; "):
            flagged_records[identifier] = append_flag(flagged_records.get(identifier, ""), item["audit_group_id"])
    for index, row in master.iterrows():
        identifier = row["review_record_id"]
        if identifier in flagged_records:
            master.at[index, "scope_risk_flag"] = append_flag(
                text(row["scope_risk_flag"]), flagged_records[identifier]
            )
            master.at[index, "confirmation_priority"] = "P1_identity_or_scope_audit_required"

    for column in [
        "lead_reviewer_final_evidence_layer",
        "lead_reviewer_confirmed_primary_structural_family",
        "lead_reviewer_confirmed_cross_cutting_tags",
        "lead_reviewer_confirmed_function_or_mechanism_summary",
        "lead_reviewer_confirmed_equation_or_evidence_note",
        "lead_reviewer_confirmed_limitation_or_future_implication",
        "lead_reviewer_overlap_or_duplicate_disposition",
        "lead_reviewer_reason_or_override",
        "lead_reviewer_confirmed_at",
    ]:
        master[column] = ""
    master["confirmation_status"] = "lead_reviewer_confirmation_required"
    master.insert(0, "confirmation_order", range(1, len(master) + 1))
    master = master[MASTER_COLUMNS]

    human_columns = [column for column in master if column.startswith("lead_reviewer_")]
    only_status = [column for column in human_columns if column != "lead_reviewer_final_evidence_layer"]
    if master[only_status].drop(columns=["lead_reviewer_reason_or_override"], errors="ignore").replace(
        {"lead_reviewer_confirmation_required": "", "": pd.NA}
    ).notna().any().any():
        raise RuntimeError("Generated lead-reviewer entry fields must not be populated.")
    master.to_csv(OUTPUT, index=False, encoding="utf-8-sig")

    audit = pd.DataFrame(OVERLAP_ITEMS)
    audit.insert(3, "audit_status", "lead_reviewer_confirmation_required")
    audit.to_csv(OVERLAP_AUDIT, index=False, encoding="utf-8-sig")

    after = {
        str(path.relative_to(ROOT)): sha256(path)
        for path in FORMAL_SOURCE_FILES
        if path.exists()
    }
    if before != after:
        raise RuntimeError("One or more protected source files changed during confirmation-master build.")

    stream_counts = master.groupby("confirmation_stream").size().to_dict()
    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    protected_lines = "\n".join(f"- `{name}`: `{checksum}`" for name, checksum in before.items())
    VALIDATION.write_text(
        "# Lead Reviewer Final Evidence Confirmation Master Validation\n\n"
        f"- Generated: `{timestamp}`\n"
        "- Purpose: combine evidence-layer and function-extraction confirmation work into one non-overwriting lead-reviewer entry sheet.\n"
        f"- Confirmation tasks: `{len(master)}`; unique `review_record_id`: `{master['review_record_id'].nunique()}`.\n"
        f"- Local Markdown working Core A tasks: `{stream_counts.get('local_markdown_working_core_A', 0)}`.\n"
        f"- Added Markdown role-adjudication tasks: `{stream_counts.get('added_markdown_role_adjudication', 0)}`.\n"
        f"- Online-read-only Core A evidence-note tasks: `{stream_counts.get('online_only_working_core_A', 0)}`.\n"
        f"- High-risk overlap/scope audit items: `{len(audit)}`.\n"
        "- Coverage test: exactly matches the existing 100-record confirmation queue.\n"
        "- Lead-reviewer entry columns: blank by construction; `confirmation_status` indicates confirmation is required.\n"
        "- Status: AI evidence suggestions are unverified review aids only. This file does not create a final Core A count or a final PRISMA included-studies value.\n\n"
        "## Protected Input Checksums\n\n"
        f"{protected_lines}\n",
        encoding="utf-8",
    )
    print(f"master={OUTPUT};rows={len(master)}")
    print(f"overlap_audit={OVERLAP_AUDIT};rows={len(audit)}")
    print(f"validation={VALIDATION}")


if __name__ == "__main__":
    main()
