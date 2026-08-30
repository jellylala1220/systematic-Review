#!/usr/bin/env python3
"""Build an assistant reviewer matrix for BPR/VDF core full-text candidates.

The matrix is still title/abstract/keywords based. It does not create final
PRISMA included counts and does not mark records as human verified.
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

CORE_QUEUE = PROCESSED / "strict_core_full_text_queue_prisma_v2.csv"
REVIEWER_MATRIX_CSV = PROCESSED / "core_candidate_reviewer_matrix_prisma_v2.csv"
REVIEWER_MATRIX_XLSX = PROCESSED / "core_candidate_reviewer_matrix_prisma_v2.xlsx"
REVIEWER_LOG_CSV = LOGS / "core_candidate_reviewer_log_prisma_v2.csv"
REVIEWER_SUMMARY_CSV = TABLES / "core_candidate_reviewer_summary.csv"
VALIDATION_MD = LOGS / "core_candidate_reviewer_validation.md"


CORE_DECISIONS = {"include_core_A_original_method", "include_core_B_method_evidence"}

FUNCTION_FAMILY_RULES = [
    ("conical_akcelik_davidson_alternative_vdf", r"\bconical\b|\bak[çc]elik\b|\bdavidson\b|\bspiess\b"),
    ("hcm_capacity_based_vdf", r"\bhcm\b|highway capacity manual|capacity manual"),
    ("fd_density_based_vdf", r"fundamental diagram|\bmfd\b|\bdensity\b|greenshields|cell[- ]transmission"),
    ("signal_intersection_delay_function", r"signal|intersection|turn penalty|turning movement|platoon|offset|green split|cycle time|queue"),
    ("stochastic_capacity_reliability_function", r"stochastic|uncertain|uncertainty|reliability|probabilistic|variance|risk|cvar"),
    ("hybrid_ml_vdf", r"machine learning|deep learning|neural|lstm|rbfnn|mars|surrogate|bayesian optimization|particle swarm|pso"),
    ("modified_bpr", r"modified bpr|improved bpr|revised bpr|recalibrat.{0,30}bpr|extension.{0,30}bpr|bpr.{0,40}improv"),
    ("original_bpr_or_bpr_based", r"\bbpr\b|bureau of public roads?|bureau of public road"),
    ("link_performance_function", r"link performance function|link travel time function|road impedance function|traffic impedance function"),
    ("volume_delay_function", r"volume[- ]delay function|\bvdf\b|delay function"),
]

CONTRIBUTION_RULES = [
    ("new_function_form", r"new .{0,45}(function|model)|develop(?:ed|ing|s)? .{0,45}(function|model)|propos(?:e|es|ed) .{0,45}(function|model)|derived? .{0,45}(function|model)|testing a new volume delay function"),
    ("modified_function_form", r"modified|improved|revised|extension|extended|redefine|redefined|adapted|incorporat|enhanced"),
    ("modified_parameters", r"parameter|alpha|beta|calibrat|recalibrat|estimat|coefficient"),
    ("capacity_voc_treatment", r"capacity|volume[- ]to[- ]capacity|v/c|voc|demand[- ]to[- ]capacity|saturation|oversaturat|bottleneck|queu"),
    ("calibration_reestimation", r"calibrat|recalibrat|estimat|validation|validated|fitting|fit|genetic algorithm|surrogate optimization"),
    ("validation_or_comparison", r"compar|validat|sensitivity|benchmark|evaluate|performance"),
    ("environment_specific_adaptation", r"rain|weather|flood|snow|truck|heavy vehicle|hgv|cav|autonomous|electric vehicle|mixed traffic|bus stop|motorcycle|interrupted|signal|urban|freeway|motorway|arterial|rural"),
    ("uncertainty_or_reliability_extension", r"uncertain|uncertainty|stochastic|reliability|probabilistic|variance|risk"),
    ("transferability_or_applicability", r"transfer|local condition|road type|facility|heterogeneous|context[- ]specific|site[- ]specific"),
]

ROAD_ENV_RULES = [
    ("freeway_motorway", r"freeway|motorway|expressway"),
    ("urban_arterial", r"urban arterial|arterial"),
    ("signalised_network", r"signal|intersection|turning movement|corridor"),
    ("urban_network", r"urban road|urban network|city road|road network|street"),
    ("highway_corridor", r"highway|corridor"),
    ("mixed_road_network", r"mixed traffic|multiclass|multi-class|multimodal"),
    ("rural_road", r"rural"),
]

DATA_RULES = [
    ("floating_car_gps_probe", r"gps|probe|taxi|trajectory|inrix|google maps|crowd[- ]sourced"),
    ("loop_detector_or_counter", r"loop detector|detector|automated traffic counter|atc|traffic counter"),
    ("bluetooth_wifi_reid", r"bluetooth|wifi|rfid|license plate|number plate"),
    ("field_counts_or_speed", r"field data|traffic count|traffic volume|speed|travel time survey|video"),
    ("simulation_synthetic", r"simulation|vissim|sumo|aimsun|synthetic|microsimulation"),
    ("connected_vehicle", r"connected vehicle|cav|autonomous vehicle"),
    ("survey_or_aggregate", r"survey|aggregate|stated preference|sp survey"),
    ("data_driven_multisource", r"data[- ]driven|multi[- ]source|multiple data"),
]

METRIC_RULES = [
    ("travel_time_error", r"rmse|mape|mean absolute|relative error|prediction error|goodness[- ]of[- ]fit|r2|coefficient of determination"),
    ("assignment_fit", r"assigned volume|link count|screenline|traffic assignment|route choice|user equilibrium"),
    ("speed_flow_fit", r"speed[- ]flow|speed|flow|density"),
    ("capacity_or_vc", r"capacity|v/c|volume[- ]to[- ]capacity|saturation"),
    ("reliability_uncertainty", r"reliability|uncertainty|variance|risk|probability"),
    ("delay_los", r"delay|level of service|\blos\b|queue"),
]

APPLICATION_RISK_TERMS = r"route planning|path selected|dispatch|emergency|casualty|charging|emission|mode choice|passenger choice|community opening|resilience|policy|signal control|bus lane|electric vehicle|freight planning|traffic distribution forecast|network design"
STRONG_METHOD_TERMS = r"volume[- ]delay function|\bvdf\b|link performance function|road impedance function|traffic impedance function|modified bpr|improved bpr|new .{0,30}function|develop(?:ed|ing)? .{0,30}function|calibrat|recalibrat|compare|ak[çc]elik|conical|davidson|spiess"


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", clean(text).lower()).strip()


def hit_labels(text: str, rules: list[tuple[str, str]]) -> list[str]:
    labels = [label for label, pattern in rules if re.search(pattern, text, flags=re.I)]
    return labels or ["not_clear_from_metadata"]


def evidence_terms(text: str) -> str:
    terms = []
    checks = [
        ("modified BPR", r"modified bpr|modified bureau"),
        ("improved BPR", r"improved bpr|improved bureau"),
        ("BPR function", r"\bbpr\b|bureau of public roads?|bureau of public road"),
        ("volume-delay function/VDF", r"volume[- ]delay function|\bvdf\b"),
        ("link performance/impedance function", r"link performance function|road impedance function|traffic impedance function|link travel time function"),
        ("calibration/recalibration", r"calibrat|recalibrat"),
        ("validation/comparison", r"validat|compar|benchmark"),
        ("capacity/V-C/oversaturation", r"capacity|volume[- ]to[- ]capacity|v/c|oversaturat|demand[- ]to[- ]capacity"),
        ("uncertainty/reliability", r"uncertain|uncertainty|reliability|stochastic|probabilistic"),
        ("signal/intersection", r"signal|intersection|turning movement|turn penalty"),
        ("truck/HGV/multiclass", r"truck|heavy vehicle|hgv|multiclass|multi-class"),
        ("weather/environment", r"rain|weather|flood|snow"),
        ("FD/MFD/density", r"fundamental diagram|\bmfd\b|density|greenshields"),
        ("ML/hybrid", r"machine learning|deep learning|neural|lstm|rbfnn|mars|surrogate"),
    ]
    for label, pattern in checks:
        if re.search(pattern, text, flags=re.I):
            terms.append(label)
    return "; ".join(terms[:10])


def primary_contribution(decision: str, strict_type: str, contributions: list[str]) -> str:
    if decision == "include_core_B_method_evidence":
        if "validation_or_comparison" in contributions:
            return "validation_or_comparison"
        if "calibration_reestimation" in contributions:
            return "calibration_reestimation"
        return "method_evidence"
    if strict_type == "new_volume_delay_or_link_performance_function" or "new_function_form" in contributions:
        return "new_function_form"
    if strict_type == "modified_bpr_function" or "modified_function_form" in contributions:
        return "modified_function_form"
    if strict_type == "capacity_voc_or_vc_treatment" or "capacity_voc_treatment" in contributions:
        return "capacity_voc_treatment"
    if "uncertainty_or_reliability_extension" in contributions:
        return "uncertainty_or_reliability_extension"
    if "calibration_reestimation" in contributions:
        return "calibration_reestimation"
    return contributions[0] if contributions and contributions[0] != "not_clear_from_metadata" else "method_contribution_unclear"


def modification_signal(decision: str, text: str) -> str:
    if re.search(r"modified|improved|revised|extension|extend|redefine|adapted|introduc|propos|derive|adding|add |new .{0,30}(function|model)|develop(?:ed|ing)? .{0,30}(function|model)", text, flags=re.I):
        return "yes_explicit_new_or_modified_function"
    if decision == "include_core_B_method_evidence" and re.search(r"calibrat|validat|compar|sensitivity|uncertainty|transfer", text, flags=re.I):
        return "method_evidence_without_new_function"
    if re.search(r"volume[- ]delay function|link performance function|road impedance function|traffic impedance function|\bbpr\b", text, flags=re.I):
        return "possible_bpr_vdf_method_signal_full_text_required"
    return "unclear_from_metadata"


def application_risk(text: str, contribution: str) -> str:
    app = bool(re.search(APPLICATION_RISK_TERMS, text, flags=re.I))
    strong = bool(re.search(STRONG_METHOD_TERMS, text, flags=re.I))
    if app and contribution in {"new_function_form", "modified_function_form", "capacity_voc_treatment", "calibration_reestimation"}:
        return "medium_boundary_application_risk"
    if app and not strong:
        return "high_application_only_risk"
    if app:
        return "medium_application_context_risk"
    return "low_application_only_risk"


def full_text_priority(decision: str, contribution: str, risk: str, duplicate_size: int) -> str:
    if risk.startswith("high") or "unclear" in contribution:
        return "FT3_boundary_case_verify_before_synthesis"
    if duplicate_size > 1:
        return "FT2_retrieve_and_merge_duplicate_records"
    if decision == "include_core_A_original_method":
        return "FT1_retrieve_for_core_method_evolution"
    return "FT2_retrieve_for_method_evidence"


def priority_reason(decision: str, contribution: str, risk: str, duplicate_size: int) -> str:
    parts = [f"{decision}; {contribution}"]
    if duplicate_size > 1:
        parts.append("possible duplicate title group")
    if risk != "low_application_only_risk":
        parts.append(risk)
    return "; ".join(parts)


def reviewer_note(row: dict[str, str], contribution: str, families: list[str], risk: str) -> str:
    title = row.get("title", "")
    decision = row.get("assistant_final_decision", "")
    if decision == "include_core_A_original_method":
        lead = "Provisional core A: metadata indicates original or modified BPR/VDF/link performance method."
    else:
        lead = "Provisional core B: metadata indicates calibration, validation, comparison, uncertainty, or parameter evidence."
    return f"{lead} Primary contribution={contribution}; families={'; '.join(families[:4])}; application risk={risk}; title={title[:120]}."


def build_matrix() -> pd.DataFrame:
    df = pd.read_csv(CORE_QUEUE, dtype=str).fillna("")
    df["possible_duplicate_title_key"] = df["title"].map(norm_title)
    duplicate_sizes = df.groupby("possible_duplicate_title_key")["review_record_id"].transform("size")
    df["possible_duplicate_title_group_size"] = duplicate_sizes.astype(int).astype(str)
    df["possible_duplicate_title_group_flag"] = duplicate_sizes.gt(1).map({True: "yes", False: "no"})

    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows = []
    for raw in df.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        text = " ".join([row.get("title", ""), row.get("abstract", ""), row.get("keywords", "")]).lower()
        families = hit_labels(text, FUNCTION_FAMILY_RULES)
        contributions = hit_labels(text, CONTRIBUTION_RULES)
        primary = primary_contribution(
            row.get("assistant_final_decision", ""),
            row.get("strict_method_contribution_type", ""),
            contributions,
        )
        risk = application_risk(text, primary)
        duplicate_size = int(row.get("possible_duplicate_title_group_size", "1") or "1")
        row["assistant_core_review_status"] = "assistant_title_abstract_core_review_unverified"
        row["assistant_title_abstract_final_decision"] = row.get("assistant_final_decision", "")
        row["core_method_question_answer_reviewed"] = "yes_provisional_core_candidate"
        row["bpr_vdf_modification_or_improvement_signal"] = modification_signal(row.get("assistant_final_decision", ""), text)
        row["method_contribution_primary_reviewed"] = primary
        row["method_contribution_dimensions_reviewed"] = "; ".join(contributions)
        row["function_family_reviewed"] = "; ".join(families)
        row["road_environment_reviewed"] = "; ".join(hit_labels(text, ROAD_ENV_RULES))
        row["data_source_type_reviewed"] = "; ".join(hit_labels(text, DATA_RULES))
        row["evaluation_metrics_or_focus_reviewed"] = "; ".join(hit_labels(text, METRIC_RULES))
        row["uncertainty_signal_reviewed"] = "yes" if re.search(r"uncertain|uncertainty|stochastic|probabilistic|reliability|variance|risk", text) else "no"
        row["transferability_signal_reviewed"] = "yes" if re.search(r"transfer|road type|facility|local condition|site[- ]specific|context[- ]specific|heterogeneous", text) else "no"
        row["application_only_risk_reviewed"] = risk
        row["full_text_priority_reviewed"] = full_text_priority(row.get("assistant_final_decision", ""), primary, risk, duplicate_size)
        row["full_text_priority_reason_reviewed"] = priority_reason(row.get("assistant_final_decision", ""), primary, risk, duplicate_size)
        row["evidence_terms_from_title_abstract_keywords_reviewed"] = evidence_terms(text) or row.get("strict_evidence_terms", "")
        row["assistant_reviewer_note"] = reviewer_note(row, primary, families, risk)
        row["assistant_reviewer_by"] = "ai_screening_assistant"
        row["assistant_reviewer_model_or_tool"] = "codex"
        row["assistant_reviewer_reviewed_at"] = reviewed_at
        row["human_verified_core_decision"] = ""
        row["human_verified_core_reason"] = ""
        row["human_verified_core_by"] = ""
        row["human_verified_core_at"] = ""
        row["human_core_override_notes"] = ""
        rows.append(row)
    return pd.DataFrame(rows)


def select_columns(df: pd.DataFrame) -> pd.DataFrame:
    front = [
        "review_record_id",
        "assistant_screening_pool",
        "assistant_title_abstract_final_decision",
        "assistant_core_review_status",
        "core_method_question_answer_reviewed",
        "bpr_vdf_modification_or_improvement_signal",
        "method_contribution_primary_reviewed",
        "method_contribution_dimensions_reviewed",
        "function_family_reviewed",
        "road_environment_reviewed",
        "data_source_type_reviewed",
        "evaluation_metrics_or_focus_reviewed",
        "uncertainty_signal_reviewed",
        "transferability_signal_reviewed",
        "application_only_risk_reviewed",
        "full_text_priority_reviewed",
        "full_text_priority_reason_reviewed",
        "evidence_terms_from_title_abstract_keywords_reviewed",
        "assistant_reviewer_note",
        "possible_duplicate_title_group_flag",
        "possible_duplicate_title_group_size",
        "possible_duplicate_title_key",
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
        "human_verified_core_decision",
        "human_verified_core_reason",
        "human_verified_core_by",
        "human_verified_core_at",
        "human_core_override_notes",
    ]
    for col in front:
        if col not in df.columns:
            df[col] = ""
    rest = [col for col in df.columns if col not in front]
    return df[front + rest]


def build_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = [{"metric": "core_reviewer_matrix_records", "records": len(df)}]
    for col in [
        "assistant_title_abstract_final_decision",
        "method_contribution_primary_reviewed",
        "bpr_vdf_modification_or_improvement_signal",
        "application_only_risk_reviewed",
        "full_text_priority_reviewed",
        "possible_duplicate_title_group_flag",
        "assistant_screening_pool",
    ]:
        for value, count in sorted(Counter(df[col]).items()):
            rows.append({"metric": f"{col}:{value}", "records": count})
    rows.append({"metric": "final_human_verified_counts_generated", "records": 0})
    return pd.DataFrame(rows)


def write_outputs(df: pd.DataFrame) -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    ordered = select_columns(df)
    ordered.to_csv(REVIEWER_MATRIX_CSV, index=False)
    log_cols = [
        "review_record_id",
        "assistant_screening_pool",
        "assistant_title_abstract_final_decision",
        "method_contribution_primary_reviewed",
        "function_family_reviewed",
        "bpr_vdf_modification_or_improvement_signal",
        "application_only_risk_reviewed",
        "full_text_priority_reviewed",
        "possible_duplicate_title_group_flag",
        "evidence_terms_from_title_abstract_keywords_reviewed",
        "assistant_reviewer_note",
    ]
    ordered[log_cols].to_csv(REVIEWER_LOG_CSV, index=False)
    summary = build_summary(ordered)
    summary.to_csv(REVIEWER_SUMMARY_CSV, index=False)
    with pd.ExcelWriter(REVIEWER_MATRIX_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "Assistant reviewer matrix for BPR/VDF core full-text candidates."},
                {"item": "status", "value": "assistant_title_abstract_core_review_unverified; not final PRISMA included records."},
                {"item": "records", "value": str(len(ordered))},
                {"item": "human_verified_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        ordered.to_excel(writer, sheet_name="core_reviewer_matrix", index=False)
        ordered[ordered["possible_duplicate_title_group_flag"] == "yes"].to_excel(
            writer, sheet_name="possible_duplicates", index=False
        )
        ordered[ordered["full_text_priority_reviewed"].str.startswith("FT3")].to_excel(
            writer, sheet_name="boundary_cases", index=False
        )
        ordered[log_cols].to_excel(writer, sheet_name="reviewer_log", index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions


def validate(df: pd.DataFrame) -> None:
    errors = []
    expected_n = len(pd.read_csv(CORE_QUEUE, dtype=str).fillna(""))
    if len(df) != expected_n:
        errors.append(f"core reviewer matrix rows {len(df)} != current core queue {expected_n}")
    if not set(df["assistant_title_abstract_final_decision"]).issubset(CORE_DECISIONS):
        errors.append("reviewer matrix contains non-core assistant decisions")
    required = [
        "method_contribution_primary_reviewed",
        "function_family_reviewed",
        "bpr_vdf_modification_or_improvement_signal",
        "full_text_priority_reviewed",
        "evidence_terms_from_title_abstract_keywords_reviewed",
        "assistant_reviewer_note",
    ]
    for col in required:
        if df[col].astype(str).str.strip().eq("").any():
            errors.append(f"blank values found in {col}")
    human_cols = [
        "human_verified_core_decision",
        "human_verified_core_reason",
        "human_verified_core_by",
        "human_verified_core_at",
        "human_core_override_notes",
    ]
    for col in human_cols:
        if df[col].astype(str).str.strip().any():
            errors.append(f"{col} is not blank")
    lines = [
        "# Core Candidate Reviewer Matrix Validation",
        "",
        f"- Core reviewer matrix records: {len(df)}",
        f"- Core A records: {int(df['assistant_title_abstract_final_decision'].eq('include_core_A_original_method').sum())}",
        f"- Core B records: {int(df['assistant_title_abstract_final_decision'].eq('include_core_B_method_evidence').sum())}",
        f"- Possible duplicate-title records flagged: {int(df['possible_duplicate_title_group_flag'].eq('yes').sum())}",
        f"- FT1 records: {int(df['full_text_priority_reviewed'].eq('FT1_retrieve_for_core_method_evolution').sum())}",
        f"- FT2 records: {int(df['full_text_priority_reviewed'].str.startswith('FT2').sum())}",
        f"- FT3 boundary records: {int(df['full_text_priority_reviewed'].str.startswith('FT3').sum())}",
        f"- Matrix workbook: `{REVIEWER_MATRIX_XLSX.relative_to(PROJECT_ROOT)}`",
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
                "- All records are current assistant core A/B candidates.",
                "- Reviewer evidence, method contribution, function family, and full-text priority fields are populated.",
                "- Human verification fields remain blank.",
                "- No final included counts are generated.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("core reviewer matrix validation failed: " + "; ".join(errors))


def run() -> None:
    matrix = build_matrix()
    write_outputs(matrix)
    validate(select_columns(matrix))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
