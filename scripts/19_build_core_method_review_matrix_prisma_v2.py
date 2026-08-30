#!/usr/bin/env python3
"""Build an abstract-level BPR/VDF core method review matrix.

The matrix turns the study-level core queue and core audit into a reviewer-style
full-text preparation table: what method contribution is claimed in the
title/abstract, what BPR/VDF component appears to change, and what should be
checked in full text. It is AI-assisted and unverified; it does not produce
final PRISMA included counts.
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

CORE_QUEUE = PROCESSED / "core_unique_full_text_retrieval_queue_prisma_v2.csv"
CORE_AUDIT = LOGS / "core_candidate_deep_audit_prisma_v2.csv"

OUTPUT_CSV = EXTRACTED / "core_abstract_method_review_matrix_prisma_v2.csv"
OUTPUT_XLSX = EXTRACTED / "core_abstract_method_review_matrix_prisma_v2.xlsx"
MEDIUM_LOW_QUEUE_CSV = LOGS / "core_medium_low_confidence_full_text_queue_prisma_v2.csv"
MEDIUM_LOW_QUEUE_XLSX = LOGS / "core_medium_low_confidence_full_text_queue_prisma_v2.xlsx"
SUMMARY_CSV = TABLES / "core_abstract_method_review_summary_prisma_v2.csv"
VALIDATION_MD = LOGS / "core_abstract_method_review_validation_prisma_v2.md"

ALLOWED_CORE_DECISIONS = {
    "include_core_A_original_method",
    "include_core_B_method_evidence",
}

ALLOWED_NOVELTY = {
    "N1_new_or_modified_function_form",
    "N2_environment_specific_function_adaptation",
    "N3_calibration_validation_or_comparison",
    "N4_theoretical_property_or_assignment_evidence",
    "N5_uncertainty_reliability_or_capacity_treatment",
    "N6_application_bound_method_signal",
    "N7_unclear_requires_full_text",
}

ALLOWED_FULL_TEXT_PRIORITY = {
    "FT1_extract_exact_equation_and_modified_terms",
    "FT2_check_calibration_parameters_data_and_metrics",
    "FT3_check_theoretical_property_and_function_assumptions",
    "FT4_check_application_boundary_and_generalizability",
    "FT5_low_risk_confirm_details",
}


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def has(text: str, pattern: str) -> bool:
    return bool(re.search(pattern, text, flags=re.I))


def labels_for(patterns: list[tuple[str, str]], text: str) -> list[str]:
    return [label for label, pattern in patterns if has(text, pattern)]


MODIFICATION_PATTERNS = [
    ("functional_form", r"new form|new function|modified bpr|improved bpr|revised bpr|extended bpr|function form|formulation"),
    ("parameter_structure", r"parameter|coefficient|alpha|beta|power|single[- ]power|common power"),
    ("capacity_or_voc", r"capacity|v/c|volume[- ]to[- ]capacity|volume/capacity|oversaturation|capacity coefficient|capacity degradation"),
    ("density_fd_basis", r"density|fundamental diagram|speed[- ]density|macroscopic fundamental diagram|mfd|density[- ]delay"),
    ("speed_flow_basis", r"speed[- ]flow|speed[- ]volume|volume[- ]speed|speed curve"),
    ("stochastic_reliability", r"stochastic|uncertainty|reliability|probabilistic|random capacity|travel time budget"),
    ("dynamic_or_real_time", r"dynamic|time[- ]dependent|real[- ]time|day[- ]to[- ]day|adaptive"),
    ("hgv_truck_multiclass", r"\bhgv\b|truck|heavy vehicle|multi[- ]class|vehicle class|heterogeneous traffic|taxi"),
    ("signal_or_intersection", r"signal|intersection|platoon|cycle time|green time|offset|interrupted flow"),
    ("environment_or_condition", r"weather|slope|terrain|condition|pavement|roughness|iri|road environment"),
    ("alternative_vdf_family", r"conical|ak[çc]elik|davidson|spiess|exponential|singapore model|hcm"),
    ("link_impedance_or_cost", r"link performance|link cost|road impedance|traffic impedance|impedance function|latency function"),
    ("ml_or_hybrid", r"machine learning|neural|reinforcement learning|q[- ]learning|deep|yolo|tcn|hybrid"),
]

DATA_PATTERNS = [
    ("simulation", r"simulation|sumo|vissim|numerical example|test network|sioux falls|case study"),
    ("gps_probe", r"gps|probe|trajectory|floating car|navigation data"),
    ("loop_detector_or_sensor", r"loop detector|sensor|detector|traffic count|volume data"),
    ("field_survey", r"field data|survey|observed|empirical|actual data|road data"),
    ("manual_or_standard", r"highway capacity manual|hcm|manual|standard"),
    ("theoretical_or_analytical", r"derive|proof|prove|analytical|theorem|bound|equilibrium|convex|integrab|wardrop|beckmann"),
]

APPLICATION_BOUNDARY_PATTERNS = [
    ("route_guidance_or_path", r"route planning|routing|path planning|path guidance|navigation|dijkstra|a\\*"),
    ("emergency_or_evacuation", r"emergency|evacuation|rescue|disaster|contraflow"),
    ("ev_or_charging", r"electric vehicle|charging|battery|swapping|amod|autonomous mobility"),
    ("logistics_or_freight", r"logistics|freight|cold chain|delivery"),
    ("maintenance_or_asset_management", r"maintenance|pavement|rehabilitation|reconstruction|asset management"),
    ("pricing_or_policy", r"pricing|toll|congestion charging|policy|network design"),
    ("emission_or_energy", r"emission|fuel|energy|carbon|low[- ]carbon|eco-friendly"),
]


def infer_novelty(row: dict[str, str], text: str, mod_labels: list[str]) -> str:
    contribution = clean(row.get("method_contribution_primary_reviewed", ""))
    decision = clean(row.get("assistant_study_level_decision", ""))
    app_risk = clean(row.get("application_only_risk_reviewed", ""))

    if contribution in {"new_function_form", "modified_function_form", "modified_parameters"}:
        return "N1_new_or_modified_function_form"
    if contribution == "environment_specific_adaptation":
        return "N2_environment_specific_function_adaptation"
    if contribution in {"calibration_reestimation", "validation_or_comparison"}:
        return "N3_calibration_validation_or_comparison"
    if contribution == "uncertainty_or_reliability_extension" or any(label in mod_labels for label in ["stochastic_reliability", "capacity_or_voc"]):
        return "N5_uncertainty_reliability_or_capacity_treatment"
    if contribution == "capacity_voc_treatment":
        return "N5_uncertainty_reliability_or_capacity_treatment"
    if has(text, r"price of anarchy|wardrop|beckmann|stable dynamics|integrab|convex|monotone|nash equilibrium|bound|long-run cost"):
        return "N4_theoretical_property_or_assignment_evidence"
    if decision == "include_core_B_method_evidence":
        return "N4_theoretical_property_or_assignment_evidence"
    if app_risk in {"high_application_only_risk", "medium_boundary_application_risk", "medium_application_context_risk"}:
        return "N6_application_bound_method_signal"
    return "N7_unclear_requires_full_text"


def infer_full_text_priority(novelty: str, confidence: str, app_labels: list[str]) -> str:
    if novelty in {"N1_new_or_modified_function_form", "N2_environment_specific_function_adaptation", "N5_uncertainty_reliability_or_capacity_treatment"}:
        return "FT1_extract_exact_equation_and_modified_terms"
    if novelty == "N3_calibration_validation_or_comparison":
        return "FT2_check_calibration_parameters_data_and_metrics"
    if novelty == "N4_theoretical_property_or_assignment_evidence":
        return "FT3_check_theoretical_property_and_function_assumptions"
    if novelty == "N6_application_bound_method_signal" or confidence in {"medium", "low"} or app_labels:
        return "FT4_check_application_boundary_and_generalizability"
    return "FT5_low_risk_confirm_details"


def review_question(priority: str, novelty: str, mod_labels: list[str], app_labels: list[str]) -> str:
    mods = ", ".join(mod_labels[:4]) if mod_labels else "BPR/VDF/link function"
    apps = ", ".join(app_labels[:3]) if app_labels else ""
    if priority == "FT1_extract_exact_equation_and_modified_terms":
        return f"Extract the exact equation and identify which BPR/VDF component changes: {mods}."
    if priority == "FT2_check_calibration_parameters_data_and_metrics":
        return "Check calibration data, parameter values, validation metrics, and whether evidence goes beyond one local application."
    if priority == "FT3_check_theoretical_property_and_function_assumptions":
        return "Check mathematical assumptions on the link cost/performance function and what property is proven or compared."
    if priority == "FT4_check_application_boundary_and_generalizability":
        suffix = f" Application context flagged: {apps}." if apps else ""
        return "Check whether the paper genuinely contributes a reusable BPR/VDF method or only applies one in a case study." + suffix
    return f"Confirm function family, data source, evaluation metric, and extraction fields for {novelty}."


def evidence_phrase(row: dict[str, str], mod_labels: list[str], data_labels: list[str]) -> str:
    existing = clean(row.get("core_audit_evidence_terms", "")) or clean(row.get("evidence_terms_from_title_abstract_keywords_reviewed", ""))
    labels = "; ".join(dict.fromkeys(mod_labels + data_labels))
    return "; ".join(part for part in [existing, labels] if part)


def build_matrix() -> pd.DataFrame:
    core = pd.read_csv(CORE_QUEUE, dtype=str).fillna("")
    audit = pd.read_csv(CORE_AUDIT, dtype=str).fillna("")
    audit_cols = [
        "primary_review_record_id",
        "core_audit_recommendation",
        "core_audit_confidence",
        "core_audit_reason",
        "core_audit_evidence_terms",
        "bpr_modification_or_improvement_audit",
        "needs_full_text_core_audit",
        "core_false_positive_risk",
        "core_audit_decision_status",
    ]
    merged = core.merge(audit[audit_cols], on="primary_review_record_id", how="left")
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows = []
    for raw in merged.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        text = " ".join([row.get("primary_title", ""), row.get("primary_abstract", ""), row.get("primary_keywords", "")])
        mod_labels = labels_for(MODIFICATION_PATTERNS, text)
        data_labels = labels_for(DATA_PATTERNS, text)
        app_labels = labels_for(APPLICATION_BOUNDARY_PATTERNS, text)
        novelty = infer_novelty(row, text, mod_labels)
        confidence = clean(row.get("core_audit_confidence", "")) or "low"
        priority = infer_full_text_priority(novelty, confidence, app_labels)
        decision = clean(row.get("assistant_study_level_decision", ""))
        role = "primary_method_evolution_core" if decision == "include_core_A_original_method" else "method_evidence_core"

        out = {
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
            "assistant_abstract_core_decision": decision,
            "assistant_abstract_core_role": role,
            "core_audit_recommendation": row.get("core_audit_recommendation", ""),
            "core_audit_confidence": confidence,
            "core_false_positive_risk": row.get("core_false_positive_risk", ""),
            "bpr_vdf_method_novelty_level": novelty,
            "bpr_vdf_modification_type_audit": "; ".join(mod_labels) if mod_labels else "not_explicit_in_metadata",
            "method_family_from_core_queue": row.get("function_family_reviewed", ""),
            "method_contribution_from_core_queue": row.get("method_contribution_primary_reviewed", ""),
            "method_contribution_dimensions_from_core_queue": row.get("method_contribution_dimensions_reviewed", ""),
            "road_environment_from_core_queue": row.get("road_environment_reviewed", ""),
            "data_source_type_audit": "; ".join(data_labels) if data_labels else "not_explicit_in_metadata",
            "application_boundary_context_audit": "; ".join(app_labels) if app_labels else "no_strong_application_boundary_signal",
            "application_only_risk_reviewed": row.get("application_only_risk_reviewed", ""),
            "full_text_review_priority": priority,
            "full_text_reviewer_question": review_question(priority, novelty, mod_labels, app_labels),
            "abstract_evidence_terms_or_short_phrase": evidence_phrase(row, mod_labels, data_labels),
            "needs_full_text_for_core_confirmation": "yes",
            "assistant_method_review_status": "ai_abstract_method_review_unverified",
            "assistant_method_review_by": "ai_screening_assistant",
            "assistant_method_review_model_or_tool": "codex",
            "assistant_method_review_at": reviewed_at,
            "abstract_for_screening": row.get("primary_abstract", ""),
            "keywords_for_screening": row.get("primary_keywords", ""),
            "human_verified_method_review_decision": "",
            "human_verified_method_review_reason": "",
            "human_verified_method_review_by": "",
            "human_verified_method_review_at": "",
            "human_method_review_override_notes": "",
        }
        rows.append(out)
    return pd.DataFrame(rows)


def build_summary(matrix: pd.DataFrame) -> pd.DataFrame:
    rows = [{"metric": "core_abstract_method_review_records", "records": len(matrix)}]
    for col in [
        "assistant_abstract_core_decision",
        "assistant_abstract_core_role",
        "core_audit_confidence",
        "core_false_positive_risk",
        "bpr_vdf_method_novelty_level",
        "full_text_review_priority",
        "source_pools",
    ]:
        for value, count in sorted(Counter(matrix[col]).items()):
            rows.append({"metric": f"{col}:{value}", "records": count})
    rows.append({"metric": "final_human_verified_counts_generated", "records": 0})
    return pd.DataFrame(rows)


def write_outputs(matrix: pd.DataFrame) -> None:
    EXTRACTED.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    matrix.to_csv(OUTPUT_CSV, index=False)
    medium_low = matrix[matrix["core_audit_confidence"].isin(["medium", "low"])].copy()
    medium_low.to_csv(MEDIUM_LOW_QUEUE_CSV, index=False)
    summary = build_summary(matrix)
    summary.to_csv(SUMMARY_CSV, index=False)
    with pd.ExcelWriter(OUTPUT_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "Abstract-level BPR/VDF core method review matrix for full-text preparation."},
                {"item": "status", "value": "ai_abstract_method_review_unverified; human fields are blank."},
                {"item": "records", "value": str(len(matrix))},
                {"item": "medium_low_confidence_records", "value": str(len(medium_low))},
                {"item": "final_human_verified_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        matrix.to_excel(writer, sheet_name="core_method_review", index=False)
        medium_low.to_excel(writer, sheet_name="medium_low_confidence", index=False)
        for priority, part in matrix.groupby("full_text_review_priority", sort=True):
            part.to_excel(writer, sheet_name=priority[:31], index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    with pd.ExcelWriter(MEDIUM_LOW_QUEUE_XLSX, engine="openpyxl") as writer:
        medium_low.to_excel(writer, sheet_name="medium_low_confidence", index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    validate(matrix, medium_low)


def validate(matrix: pd.DataFrame, medium_low: pd.DataFrame) -> None:
    errors = []
    source = pd.read_csv(CORE_QUEUE, dtype=str).fillna("")
    if len(matrix) != len(source):
        errors.append(f"method review rows {len(matrix)} != core source rows {len(source)}")
    if matrix["primary_review_record_id"].duplicated().any():
        errors.append("duplicate primary_review_record_id in method review matrix")
    bad_decisions = sorted(set(matrix["assistant_abstract_core_decision"]) - ALLOWED_CORE_DECISIONS)
    if bad_decisions:
        errors.append("invalid assistant abstract core decisions: " + ", ".join(bad_decisions))
    bad_novelty = sorted(set(matrix["bpr_vdf_method_novelty_level"]) - ALLOWED_NOVELTY)
    if bad_novelty:
        errors.append("invalid novelty levels: " + ", ".join(bad_novelty))
    bad_priority = sorted(set(matrix["full_text_review_priority"]) - ALLOWED_FULL_TEXT_PRIORITY)
    if bad_priority:
        errors.append("invalid full-text priorities: " + ", ".join(bad_priority))
    if matrix["assistant_method_review_status"].ne("ai_abstract_method_review_unverified").any():
        errors.append("method review status contains non-unverified values")
    human_cols = [
        "human_verified_method_review_decision",
        "human_verified_method_review_reason",
        "human_verified_method_review_by",
        "human_verified_method_review_at",
        "human_method_review_override_notes",
    ]
    for col in human_cols:
        if matrix[col].astype(str).str.strip().any():
            errors.append(f"{col} is not blank")
    if matrix["abstract_evidence_terms_or_short_phrase"].astype(str).str.strip().eq("").any():
        errors.append("blank abstract evidence terms found")

    lines = [
        "# Core Abstract Method Review Validation",
        "",
        f"- Core abstract method review records: {len(matrix)}",
        f"- Medium/low confidence records queued: {len(medium_low)}",
        f"- Matrix CSV: `{OUTPUT_CSV.relative_to(PROJECT_ROOT)}`",
        f"- Matrix workbook: `{OUTPUT_XLSX.relative_to(PROJECT_ROOT)}`",
        f"- Medium/low queue CSV: `{MEDIUM_LOW_QUEUE_CSV.relative_to(PROJECT_ROOT)}`",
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
                "- Every study-level core candidate is represented once.",
                "- Method-review labels and full-text priorities use approved values.",
                "- Human verification fields remain blank.",
                "- Outputs prepare full-text review without changing final PRISMA counts.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("core abstract method review validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    matrix = build_matrix()
    write_outputs(matrix)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
