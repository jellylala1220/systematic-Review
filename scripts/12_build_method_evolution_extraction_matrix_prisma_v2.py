#!/usr/bin/env python3
"""Build a PRISMA v2 method-evolution extraction matrix.

The matrix is study-level and seeded from the current assistant core full-text
retrieval queue. Metadata-derived fields are prefilled from title, abstract,
keywords, and provenance. Full-text evidence and human verification fields stay
blank until PDFs/markdown are supplied and reviewed.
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
EXTRACTED = PROJECT_ROOT / "data" / "extracted" / "prisma_v2"
TABLES = PROJECT_ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"

STUDY_QUEUE = PROCESSED / "core_unique_full_text_retrieval_queue_prisma_v2.csv"
MATRIX_CSV = EXTRACTED / "method_evolution_extraction_matrix_prisma_v2.csv"
MATRIX_XLSX = EXTRACTED / "method_evolution_extraction_matrix_prisma_v2.xlsx"
SUMMARY_CSV = TABLES / "method_evolution_extraction_summary_prisma_v2.csv"
VALIDATION_MD = LOGS / "method_evolution_extraction_validation_prisma_v2.md"
FIELD_DICTIONARY_MD = LOGS / "method_evolution_extraction_field_dictionary_prisma_v2.md"


RULES = {
    "function_family": [
        ("original_bpr_or_bpr_based", r"\bbpr\b|bureau of public roads?|bureau of public road"),
        ("modified_bpr", r"modified bpr|improved bpr|revised bpr|extension.{0,30}bpr|recalibrat.{0,30}bpr|bpr.{0,40}(improv|modified|revised)"),
        ("conical_vdf", r"\bconical\b|\bspiess\b"),
        ("akcelik_davidson_alternative_vdf", r"\bak[çc]elik\b|\bdavidson\b|exponential"),
        ("hcm_capacity_based_vdf", r"\bhcm\b|highway capacity manual|hcm2000|hcm 2010"),
        ("speed_flow_or_fd_density_function", r"speed[- ]flow|fundamental diagram|\bmfd\b|\bdensity\b|greenshields|cell[- ]transmission"),
        ("signal_intersection_delay_function", r"signal|intersection|turn penalty|turning movement|platoon|green split|cycle time|offset"),
        ("stochastic_capacity_reliability_function", r"stochastic|uncertain|uncertainty|reliability|probabilistic|variance|risk|cvar"),
        ("hybrid_ml_vdf", r"machine learning|deep learning|neural|lstm|rbfnn|mars|surrogate|bayesian optimization|particle swarm|pso"),
        ("link_performance_or_road_impedance_function", r"link performance function|road impedance function|traffic impedance function|link travel time function"),
    ],
    "method_contribution": [
        ("new_function_form", r"new .{0,45}(function|model)|develop(?:ed|ing|s)? .{0,45}(function|model)|propos(?:e|es|ed) .{0,45}(function|model)|derived? .{0,45}(function|model)|testing a new volume delay function"),
        ("modified_function_form", r"modified|improved|revised|extension|extended|redefine|redefined|adapted|incorporat|enhanced"),
        ("modified_parameters", r"parameter|alpha|beta|coefficient"),
        ("capacity_or_voc_treatment", r"capacity|volume[- ]to[- ]capacity|v/c|voc|demand[- ]to[- ]capacity|saturation|oversaturat|bottleneck|queue"),
        ("calibration_reestimation", r"calibrat|recalibrat|estimat|fitting|fit|genetic algorithm|surrogate optimization|bayesian optimization"),
        ("validation_or_comparison", r"compar|validat|benchmark|sensitivity|evaluate|rmse|mape"),
        ("environment_specific_adaptation", r"rain|weather|flood|snow|truck|heavy vehicle|hgv|cav|autonomous|electric vehicle|mixed traffic|bus stop|motorcycle|interrupted|signal|urban|freeway|motorway|arterial|rural"),
        ("uncertainty_or_reliability_extension", r"uncertain|uncertainty|stochastic|reliability|probabilistic|variance|risk"),
        ("transferability_or_applicability_assessment", r"transfer|local condition|road type|facility|heterogeneous|context[- ]specific|site[- ]specific"),
    ],
    "modified_components": [
        ("alpha_beta_parameters", r"alpha|beta|parameter|coefficient"),
        ("capacity_or_saturation", r"capacity|saturation|demand[- ]to[- ]capacity|volume[- ]to[- ]capacity|v/c|voc"),
        ("free_flow_speed_or_time", r"free[- ]flow|free flow|zero[- ]flow|speed limit"),
        ("traffic_flow_density_or_fd", r"fundamental diagram|\bmfd\b|density|speed[- ]flow|flow"),
        ("queue_or_oversaturation", r"queue|queuing|spillback|oversaturat|bottleneck"),
        ("signal_or_intersection_delay", r"signal|intersection|turn penalty|cycle time|green split|offset|platoon"),
        ("heavy_vehicle_or_multiclass", r"truck|heavy vehicle|hgv|multiclass|multi-class|vehicle class"),
        ("weather_or_environment", r"rain|weather|flood|snow|visibility|precipitation"),
        ("connected_autonomous_or_ev", r"connected vehicle|autonomous|cav|electric vehicle|ev\b|e-bike|electric bicycle"),
        ("uncertainty_reliability_or_stochasticity", r"uncertain|uncertainty|reliability|stochastic|probabilistic|variance|risk"),
        ("ml_or_data_driven_component", r"machine learning|deep learning|neural|lstm|rbfnn|mars|surrogate|bayesian optimization|data[- ]driven"),
    ],
    "calibration_logic": [
        ("field_data_parameter_calibration", r"field data|traffic count|observed|survey|video|speed|travel time data|volume"),
        ("simulation_based_calibration", r"simulation|vissim|sumo|aimsun|microsimulation|synthetic"),
        ("optimization_based_calibration", r"optimization|genetic algorithm|surrogate|bayesian optimization|newton|differential evolution|nonlinear optimization"),
        ("comparison_validation", r"compar|validat|benchmark|sensitivity|rmse|mape|goodness[- ]of[- ]fit"),
        ("analytical_theoretical_derivation", r"analytical|theoretical|derived|proof|variational|equilibrium|complementarity"),
        ("local_or_facility_specific_calibration", r"local|road type|facility|city|corridor|case study|urban roads|arterial|freeway"),
    ],
    "explanatory_factors": [
        ("volume_or_flow", r"volume|flow|demand"),
        ("capacity_or_vc", r"capacity|v/c|volume[- ]to[- ]capacity|demand[- ]to[- ]capacity|saturation"),
        ("speed_or_travel_time", r"speed|travel time|delay"),
        ("density_or_queue", r"density|queue|queuing|spillback"),
        ("road_class_or_geometry", r"road type|road class|geometry|lane|intersection distance|facility|corridor"),
        ("signal_timing", r"signal|green|cycle|offset|platoon"),
        ("traffic_composition", r"truck|heavy vehicle|hgv|mixed traffic|multiclass|motorcycle|electric bicycle|cav"),
        ("weather_environment", r"rain|weather|flood|snow|visibility|precipitation"),
    ],
    "evaluation_focus": [
        ("travel_time_estimation", r"travel time|delay"),
        ("traffic_assignment_or_route_choice", r"traffic assignment|trip assignment|route choice|user equilibrium|wardrop"),
        ("speed_flow_or_vdf_fit", r"speed[- ]flow|volume[- ]delay|vdf|link performance"),
        ("capacity_or_demand_estimation", r"capacity|demand|v/c|saturation"),
        ("network_performance_or_planning", r"network performance|planning|forecast|demand model"),
        ("reliability_or_uncertainty", r"reliability|uncertainty|stochastic|risk"),
        ("signal_or_intersection_performance", r"signal|intersection|turning movement"),
    ],
}


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def labels(text: str, rule_name: str) -> list[str]:
    out = [label for label, pattern in RULES[rule_name] if re.search(pattern, text, flags=re.I)]
    return out or ["not_clear_from_metadata"]


def join(values: list[str]) -> str:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        value = clean(value)
        if not value:
            continue
        key = value.lower()
        if key not in seen:
            seen.add(key)
            out.append(value)
    return "; ".join(out)


def relation_to_bpr_vdf(text: str) -> str:
    if re.search(r"modified bpr|improved bpr|revised bpr|bpr.{0,35}(modified|improved|revised)|bureau.{0,50}(modified|improved|revised)", text, flags=re.I):
        return "modified_bpr_or_bpr_extension"
    if re.search(r"\bbpr\b|bureau of public roads?|bureau of public road", text, flags=re.I):
        return "bpr_based_or_bpr_comparator"
    if re.search(r"volume[- ]delay function|\bvdf\b", text, flags=re.I):
        return "non_bpr_or_unspecified_vdf"
    if re.search(r"link performance function|link travel time function|road impedance function|traffic impedance function", text, flags=re.I):
        return "link_performance_or_impedance_function"
    return "unclear_bpr_vdf_relation"


def evidence_confidence(row: pd.Series, text: str) -> str:
    risk = clean(row.get("application_only_risk_reviewed", ""))
    signal = clean(row.get("bpr_vdf_modification_or_improvement_signal", ""))
    if signal == "yes_explicit_new_or_modified_function" and risk == "low_application_only_risk":
        return "metadata_high"
    if signal in {"yes_explicit_new_or_modified_function", "method_evidence_without_new_function"}:
        return "metadata_medium"
    return "full_text_required"


def current_status_signal(text: str, contribution: str) -> str:
    if re.search(r"widely used|common|standard|traditional|classical|current practice|planning software", text, flags=re.I):
        return "positions_against_current_standard_or_classical_bpr"
    if contribution in {"new_function_form", "modified_function_form"}:
        return "proposes_method_update"
    if contribution in {"validation_or_comparison", "calibration_reestimation"}:
        return "evaluates_or_recalibrates_existing_methods"
    return "status_signal_requires_full_text"


def extraction_priority(core_decision: str, contribution: str, duplicate_count: int) -> str:
    if duplicate_count > 1:
        return "E1_merge_duplicates_then_extract"
    if core_decision == "include_core_A_original_method" and contribution in {"new_function_form", "modified_function_form"}:
        return "E1_extract_as_method_evolution_core"
    if core_decision == "include_core_A_original_method":
        return "E2_extract_as_core_method_variant"
    return "E3_extract_as_method_evidence"


def build_matrix() -> pd.DataFrame:
    queue = pd.read_csv(STUDY_QUEUE, dtype=str).fillna("")
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows: list[dict[str, str]] = []
    for raw in queue.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        text = " ".join(
            [
                row.get("primary_title", ""),
                row.get("primary_abstract", ""),
                row.get("primary_keywords", ""),
                row.get("function_family_reviewed", ""),
                row.get("method_contribution_dimensions_reviewed", ""),
                row.get("evidence_terms_from_title_abstract_keywords_reviewed", ""),
            ]
        )
        contribution = clean(row.get("method_contribution_primary_reviewed", ""))
        duplicate_count = int(row.get("duplicate_record_count", "1") or "1")
        core_tier = "core_A_original_or_modified_method" if row.get("assistant_study_level_decision") == "include_core_A_original_method" else "core_B_method_evidence"
        rows.append(
            {
                "study_id": row.get("study_id", ""),
                "primary_review_record_id": row.get("primary_review_record_id", ""),
                "duplicate_record_ids": row.get("duplicate_record_ids", ""),
                "duplicate_record_count": row.get("duplicate_record_count", ""),
                "title": row.get("primary_title", ""),
                "authors": row.get("primary_authors", ""),
                "year": row.get("primary_year", ""),
                "venue": row.get("primary_venue", ""),
                "doi": row.get("primary_doi", ""),
                "source_pools": row.get("source_pools", ""),
                "source_databases": row.get("source_databases", ""),
                "source_files": row.get("source_files", ""),
                "assistant_study_level_decision": row.get("assistant_study_level_decision", ""),
                "core_tier_prefill": core_tier,
                "extraction_priority": extraction_priority(row.get("assistant_study_level_decision", ""), contribution, duplicate_count),
                "extraction_status": "metadata_prefill_unverified",
                "evidence_layer": "title_abstract_keywords_only",
                "evidence_confidence": evidence_confidence(pd.Series(row), text),
                "bpr_vdf_relation_prefill": relation_to_bpr_vdf(text),
                "function_family_prefill": join(labels(text, "function_family")),
                "method_contribution_prefill": contribution or join(labels(text, "method_contribution")),
                "method_contribution_dimensions_prefill": row.get("method_contribution_dimensions_reviewed", "") or join(labels(text, "method_contribution")),
                "function_form_signal_prefill": row.get("bpr_vdf_modification_or_improvement_signal", ""),
                "modified_components_prefill": join(labels(text, "modified_components")),
                "calibration_logic_prefill": join(labels(text, "calibration_logic")),
                "road_environment_prefill": row.get("road_environment_reviewed", ""),
                "data_source_type_prefill": row.get("data_source_type_reviewed", ""),
                "explanatory_factors_prefill": join(labels(text, "explanatory_factors")),
                "evaluation_focus_prefill": row.get("evaluation_metrics_or_focus_reviewed", "") or join(labels(text, "evaluation_focus")),
                "evaluation_metrics_prefill": row.get("evaluation_metrics_or_focus_reviewed", ""),
                "uncertainty_signal_prefill": "yes" if re.search(r"uncertain|uncertainty|stochastic|reliability|probabilistic|variance|risk", text, flags=re.I) else "no",
                "transferability_signal_prefill": "yes" if re.search(r"transfer|road type|facility|local condition|site[- ]specific|context[- ]specific|heterogeneous", text, flags=re.I) else "no",
                "interpretability_signal_prefill": "yes" if re.search(r"parameter|coefficient|alpha|beta|capacity|formula|function", text, flags=re.I) else "unclear_from_metadata",
                "current_status_signal_prefill": current_status_signal(text, contribution),
                "application_only_risk_reviewed": row.get("application_only_risk_reviewed", ""),
                "full_text_status": row.get("full_text_status", ""),
                "pdf_file_path": row.get("pdf_file_path", ""),
                "markdown_file_path": row.get("markdown_file_path", ""),
                "full_text_retrieval_priority": row.get("full_text_retrieval_priority", ""),
                "full_text_retrieval_action": row.get("full_text_retrieval_action", ""),
                "evidence_terms_from_title_abstract_keywords": row.get("evidence_terms_from_title_abstract_keywords_reviewed", ""),
                "abstract_for_screening": row.get("primary_abstract", ""),
                "keywords_for_screening": row.get("primary_keywords", ""),
                "full_text_exact_function_equation": "",
                "full_text_parameter_values": "",
                "full_text_capacity_or_voc_treatment": "",
                "full_text_calibration_data": "",
                "full_text_road_environment": "",
                "full_text_evaluation_metrics": "",
                "full_text_key_evidence_quote": "",
                "full_text_limitations_or_transferability": "",
                "full_text_final_core_decision": "",
                "full_text_exclusion_reason_if_any": "",
                "assistant_extraction_prefill_note": (
                    "Metadata-prefilled extraction row. Full-text fields must be completed from PDF/markdown before synthesis."
                ),
                "assistant_extraction_prefilled_by": "ai_screening_assistant",
                "assistant_extraction_model_or_tool": "codex",
                "assistant_extraction_prefilled_at": reviewed_at,
                "human_verified_extraction_decision": "",
                "human_verified_extraction_reason": "",
                "human_verified_extraction_by": "",
                "human_verified_extraction_at": "",
                "human_extraction_override_notes": "",
            }
        )
    return pd.DataFrame(rows)


def build_summary(matrix: pd.DataFrame) -> pd.DataFrame:
    rows = [{"metric": "method_evolution_extraction_rows", "records": len(matrix)}]
    for col in [
        "assistant_study_level_decision",
        "core_tier_prefill",
        "extraction_priority",
        "evidence_confidence",
        "bpr_vdf_relation_prefill",
        "method_contribution_prefill",
        "application_only_risk_reviewed",
    ]:
        for value, count in sorted(Counter(matrix[col]).items()):
            rows.append({"metric": f"{col}:{value}", "records": count})
    rows.append({"metric": "final_human_verified_counts_generated", "records": 0})
    return pd.DataFrame(rows)


def write_field_dictionary() -> None:
    lines = [
        "# Method Evolution Extraction Field Dictionary",
        "",
        "- `*_prefill`: metadata-derived from title, abstract, keywords, and provenance only; not final evidence.",
        "- `full_text_*`: must be filled after PDF/markdown review.",
        "- `human_verified_*`: reserved for human verification or override; left blank by this script.",
        "- `core_tier_prefill`: maps assistant core A/B decision to extraction tier.",
        "- `bpr_vdf_relation_prefill`: whether the study appears to modify BPR, use BPR as basis/comparator, propose a VDF, or use link performance/impedance framing.",
        "- `modified_components_prefill`: candidate dimensions changed by the paper, such as parameters, capacity, signals, trucks, weather, FD/density, uncertainty, or ML components.",
        "- `extraction_priority`: order for full-text extraction, with E1 for direct method-evolution or duplicate-merge cases.",
        "",
        "No final PRISMA included count is produced from this matrix.",
    ]
    FIELD_DICTIONARY_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_outputs(matrix: pd.DataFrame) -> None:
    EXTRACTED.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    matrix.to_csv(MATRIX_CSV, index=False)
    summary = build_summary(matrix)
    summary.to_csv(SUMMARY_CSV, index=False)
    write_field_dictionary()
    with pd.ExcelWriter(MATRIX_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "PRISMA v2 BPR/VDF method-evolution extraction matrix seeded from assistant core study-level candidates."},
                {"item": "status", "value": "metadata_prefill_unverified; full-text and human verification fields are blank."},
                {"item": "study_level_rows", "value": str(len(matrix))},
                {"item": "final_included_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        matrix.to_excel(writer, sheet_name="extraction_matrix", index=False)
        matrix[matrix["extraction_priority"].str.startswith("E1")].to_excel(writer, sheet_name="E1_method_core", index=False)
        matrix[matrix["assistant_study_level_decision"].eq("include_core_B_method_evidence")].to_excel(writer, sheet_name="core_B_evidence", index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions


def validate(matrix: pd.DataFrame) -> None:
    errors: list[str] = []
    queue_n = len(pd.read_csv(STUDY_QUEUE, dtype=str).fillna(""))
    if len(matrix) != queue_n:
        errors.append(f"matrix rows {len(matrix)} != study queue rows {queue_n}")
    if matrix["study_id"].duplicated().any():
        errors.append("study_id is not unique")
    required_nonblank = [
        "study_id",
        "primary_review_record_id",
        "title",
        "assistant_study_level_decision",
        "core_tier_prefill",
        "extraction_priority",
        "function_family_prefill",
        "method_contribution_prefill",
        "evidence_layer",
        "evidence_confidence",
    ]
    for col in required_nonblank:
        if matrix[col].astype(str).str.strip().eq("").any():
            errors.append(f"blank values found in {col}")
    blank_cols = [
        "full_text_exact_function_equation",
        "full_text_parameter_values",
        "full_text_final_core_decision",
        "human_verified_extraction_decision",
        "human_verified_extraction_reason",
        "human_verified_extraction_by",
        "human_verified_extraction_at",
        "human_extraction_override_notes",
    ]
    for col in blank_cols:
        if matrix[col].astype(str).str.strip().any():
            errors.append(f"{col} is not blank")
    lines = [
        "# Method Evolution Extraction Matrix Validation",
        "",
        f"- Study-level extraction rows: {len(matrix)}",
        f"- Core A rows: {int(matrix['assistant_study_level_decision'].eq('include_core_A_original_method').sum())}",
        f"- Core B rows: {int(matrix['assistant_study_level_decision'].eq('include_core_B_method_evidence').sum())}",
        f"- E1 extraction priority rows: {int(matrix['extraction_priority'].str.startswith('E1').sum())}",
        f"- E2 extraction priority rows: {int(matrix['extraction_priority'].str.startswith('E2').sum())}",
        f"- E3 extraction priority rows: {int(matrix['extraction_priority'].str.startswith('E3').sum())}",
        f"- Matrix workbook: `{MATRIX_XLSX.relative_to(PROJECT_ROOT)}`",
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
                "- Every current study-level core retrieval candidate has one extraction row.",
                "- Metadata-prefill fields are populated for method family, contribution, evidence confidence, and extraction priority.",
                "- Full-text and human verification fields remain blank.",
                "- No final included counts are generated.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("method evolution extraction validation failed: " + "; ".join(errors))


def run() -> None:
    matrix = build_matrix()
    write_outputs(matrix)
    validate(matrix)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
