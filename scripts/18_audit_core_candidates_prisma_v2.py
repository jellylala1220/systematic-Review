#!/usr/bin/env python3
"""Audit study-level core candidates for BPR/VDF method contribution.

This is an AI-assisted, title/abstract/keywords-only core false-positive audit.
It does not mark records as human verified and does not generate final PRISMA
included counts.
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

INPUT_CSV = PROCESSED / "core_unique_full_text_retrieval_queue_prisma_v2.csv"
AUDIT_CSV = LOGS / "core_candidate_deep_audit_prisma_v2.csv"
AUDIT_XLSX = LOGS / "core_candidate_deep_audit_prisma_v2.xlsx"
DOWNGRADE_CSV = LOGS / "core_candidate_downgrade_candidates_prisma_v2.csv"
SUMMARY_CSV = TABLES / "core_candidate_deep_audit_summary_prisma_v2.csv"
VALIDATION_MD = LOGS / "core_candidate_deep_audit_validation_prisma_v2.md"

ALLOWED_RECOMMENDATIONS = {
    "retain_core_A_original_method",
    "retain_core_B_method_evidence",
    "downgrade_structured_secondary",
    "downgrade_contextual_background",
    "downgrade_exclude_application_only",
    "downgrade_exclude_out_of_scope",
    "maybe_full_text_required",
}


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def labels_for(patterns: list[tuple[str, str]], text: str) -> list[str]:
    return [label for label, pattern in patterns if re.search(pattern, text, flags=re.I)]


def contains(pattern: str, text: str) -> bool:
    return bool(re.search(pattern, text, flags=re.I))


BPR_VDF_ENTITY_PATTERNS = [
    ("bpr_function", r"\bbpr\b|bureau of public roads?"),
    ("vdf", r"\bvdf\b|volume[- ]delay"),
    ("link_performance", r"link performance"),
    ("road_impedance", r"road impedance|traffic impedance|impedance function"),
    ("link_travel_time", r"link travel time function|link travel time model"),
    ("link_cost_latency", r"link cost function|link travel cost|latency function|cost function"),
    ("speed_flow", r"speed[- ]flow|speed[- ]volume|volume[- ]speed|speed-density|speed density"),
]

CORE_A_METHOD_PATTERNS = [
    ("density_delay_function", r"density[- ]delay function|substitut(?:e|es|ed|ing) volume with density|regional[- ]scale density"),
    ("new_function", r"new (?:form|function|model|vdf|volume[- ]delay|impedance|link performance|travel time)"),
    ("proposes_function", r"propos(?:e|es|ed|ing).{0,100}(function|model|formulation|impedance|travel time|link performance|volume[- ]delay|vdf)"),
    ("develops_function", r"develop(?:s|ed|ing).{0,100}(function|model|formulation|impedance|travel time|link performance|volume[- ]delay|vdf)"),
    ("modified_bpr", r"modif(?:y|ied|ication)|improv(?:e|ed|ement)|revis(?:e|ed|ion)|extend(?:s|ed|ing)|enhanc(?:e|ed|ement)"),
    ("new_variable", r"incorporat(?:e|es|ed|ing)|introduc(?:e|es|ed|ing)|add(?:s|ed|ing).{0,80}(term|variable|coefficient|factor|parameter|capacity|slope|density|weather|truck|hgv|taxi|condition|reliability|uncertainty)"),
    ("capacity_treatment", r"capacity coefficient|capacity degradation|capacity uncertainty|effective capacity|actual road capacity|volume[- ]to[- ]capacity|v/c|oversaturat"),
    ("dynamic_adaptive", r"dynamic bpr|adaptive|real[- ]time|time[- ]dependent|day[- ]to[- ]day"),
    ("stochastic_uncertainty_function", r"stochastic|probabilistic|uncertainty|reliability|travel time budget|random capacity"),
    ("named_alternative_vdf", r"conical|ak[çc]elik|davidson|spiess|exponential"),
    ("fundamental_diagram", r"fundamental diagram|density[- ]based|macroscopic fundamental diagram|speed-density"),
    ("signal_delay_function", r"signal|intersection|platoon|offset|cycle time|green time"),
]

CORE_B_METHOD_PATTERNS = [
    ("calibration", r"calibrat(?:e|ed|ion|ing)|recalibrat|estimate parameters|parameter estimation|re-estimat"),
    ("validation", r"validat(?:e|ed|ion|ing)|accuracy|performance|rmse|error|forecast error"),
    ("comparison", r"compar(?:e|ed|ison|ing)|benchmark|versus|against|multiple (?:models|functions)|traditional methods"),
    ("transferability", r"transferab|universal|multiple cit(?:y|ies)|metro areas|road class|facility type|local conditions"),
    ("parameter_validity", r"parameter|coefficient|alpha|beta|slope of vdf|congestion sensitivity"),
    ("theory_property", r"integrab|convex|monotone|stability|convergence|bound|price of anarchy|inefficiency|wardrop|beckmann|stable dynamics"),
    ("analytical_property", r"derive|proof|prove|analytical|nash equilibrium|equilibrium strateg|explicit expression|long-run cost"),
    ("uncertainty_evidence", r"uncertainty|reliability|risk[- ]averse|confidence interval|distribution[- ]free|supply uncertainty"),
]

APPLICATION_PATTERNS = [
    ("route_planning", r"route planning|routing|path planning|path guidance|navigation|dijkstra|a\\* algorithm"),
    ("emergency", r"emergency|evacuation|rescue|disaster|contraflow"),
    ("ev_charging", r"electric vehicle|charging|battery|swapping|autonomous mobility-on-demand|amod"),
    ("logistics", r"logistics|freight|cold chain|delivery"),
    ("maintenance_pavement", r"maintenance|pavement|rehabilitation|reconstruction|roughness|iri"),
    ("pricing_policy", r"pricing|toll|congestion charging|policy"),
    ("emissions_energy", r"emission|fuel|energy|carbon|low-carbon|eco-friendly"),
    ("network_design", r"network design|capacity expansion|road improvement|investment"),
]

CONTEXT_PATTERNS = [
    ("review", r"\breview\b|survey|overview"),
    ("manual_standard", r"manual|standard|guideline|highway capacity manual|\\bhcm\\b"),
    ("history", r"history|historical|origin|interstate|bureau of public roads.{0,80}(history|program)"),
]

NON_ROAD_PATTERNS = [
    ("non_road_domain", r"protein|renal|molecule|chromatography|wireless|cognitive radio|solar|alloy|chemical"),
    ("materials_structures_only", r"bridge|scour|culvert|concrete|asphalt|subgrade|soil|bitumen|roughometer"),
]


def evidence_terms(text: str) -> str:
    labels = (
        labels_for(BPR_VDF_ENTITY_PATTERNS, text)
        + labels_for(CORE_A_METHOD_PATTERNS, text)
        + labels_for(CORE_B_METHOD_PATTERNS, text)
        + labels_for(APPLICATION_PATTERNS, text)
        + labels_for(CONTEXT_PATTERNS, text)
        + labels_for(NON_ROAD_PATTERNS, text)
    )
    return "; ".join(dict.fromkeys(labels))


def classify(row: dict[str, str]) -> tuple[str, str, str, str, str, str]:
    title = clean(row.get("primary_title", ""))
    abstract = clean(row.get("primary_abstract", ""))
    keywords = clean(row.get("primary_keywords", ""))
    prior_decision = clean(row.get("assistant_study_level_decision", ""))
    contribution = clean(row.get("method_contribution_primary_reviewed", ""))
    existing_risk = clean(row.get("application_only_risk_reviewed", ""))
    text = " ".join([title, abstract, keywords])

    if len((title + " " + abstract).split()) < 18:
        return (
            "maybe_full_text_required",
            "low",
            "Metadata is too sparse to verify core status from title/abstract.",
            evidence_terms(text),
            "unclear",
            "yes",
        )

    entity_labels = labels_for(BPR_VDF_ENTITY_PATTERNS, text)
    core_a_labels = labels_for(CORE_A_METHOD_PATTERNS, text)
    core_b_labels = labels_for(CORE_B_METHOD_PATTERNS, text)
    app_labels = labels_for(APPLICATION_PATTERNS, text)
    context_labels = labels_for(CONTEXT_PATTERNS, text)
    nonroad_labels = labels_for(NON_ROAD_PATTERNS, text)

    has_bpr_vdf_entity = bool(entity_labels)
    has_function_entity = bool(
        set(entity_labels)
        & {
            "bpr_function",
            "vdf",
            "link_performance",
            "road_impedance",
            "link_travel_time",
            "link_cost_latency",
            "speed_flow",
        }
    )
    core_a_contribution_types = {
        "new_function_form",
        "modified_function_form",
        "capacity_voc_treatment",
        "environment_specific_adaptation",
        "modified_parameters",
        "uncertainty_or_reliability_extension",
    }
    explicit_new_or_modified = has_bpr_vdf_entity and (
        bool(core_a_labels)
        or contribution in core_a_contribution_types
        or prior_decision == "include_core_A_original_method"
    )
    method_evidence = has_bpr_vdf_entity and bool(core_b_labels)
    application_dominant = bool(app_labels) and not explicit_new_or_modified and not method_evidence
    nonroad_dominant = bool(nonroad_labels) and not has_bpr_vdf_entity

    if nonroad_dominant:
        return (
            "downgrade_exclude_out_of_scope",
            "high",
            "Non-road/materials/structural context dominates and no BPR/VDF traffic-function signal is present.",
            evidence_terms(text),
            "no",
            "no",
        )

    if context_labels and not (explicit_new_or_modified or method_evidence):
        return (
            "downgrade_contextual_background",
            "medium",
            "Contextual/manual/history signal without direct BPR/VDF method contribution in metadata.",
            evidence_terms(text),
            "no",
            "contextual_if_used",
        )

    if prior_decision == "include_core_B_method_evidence" and method_evidence:
        confidence = "medium"
        if contribution in {"validation_or_comparison", "calibration_reestimation", "uncertainty_or_reliability_extension"}:
            confidence = "high"
        return (
            "retain_core_B_method_evidence",
            confidence,
            "Prior Core B retained: title/abstract provides calibration, validation, comparison, transferability, uncertainty, or theoretical property evidence for BPR/VDF/link functions.",
            evidence_terms(text),
            "method_evidence",
            "yes",
        )

    if prior_decision == "include_core_B_method_evidence" and explicit_new_or_modified and has_function_entity:
        return (
            "retain_core_B_method_evidence",
            "medium",
            "Prior Core B retained rather than upgraded: metadata indicates BPR/VDF/link-function relevance, but contribution is primarily method evidence or theory rather than a clearly new function form.",
            evidence_terms(text),
            "method_evidence",
            "yes",
        )

    if prior_decision == "include_core_A_original_method" and explicit_new_or_modified and has_function_entity:
        confidence = "high" if "yes_explicit_new_or_modified_function" in clean(row.get("bpr_vdf_modification_or_improvement_signal", "")) else "medium"
        return (
            "retain_core_A_original_method",
            confidence,
            "Title/abstract indicates a new, modified, extended, or environment-specific BPR/VDF/link-performance/impedance function.",
            evidence_terms(text),
            "yes",
            "yes",
        )

    if method_evidence:
        confidence = "medium"
        if contribution in {"validation_or_comparison", "calibration_reestimation", "uncertainty_or_reliability_extension"}:
            confidence = "high"
        return (
            "retain_core_B_method_evidence",
            confidence,
            "Title/abstract provides calibration, validation, comparison, transferability, uncertainty, or theoretical property evidence for BPR/VDF/link functions.",
            evidence_terms(text),
            "method_evidence",
            "yes",
        )

    if application_dominant:
        recommendation = "downgrade_structured_secondary"
        reason = "BPR/VDF appears to support an applied routing/planning/control case; useful structured evidence but no clear method-evolution contribution in metadata."
        if existing_risk == "high_application_only_risk":
            recommendation = "downgrade_structured_secondary"
            reason = "High application context, but the record was previously core; keep as structured evidence unless full text confirms no BPR/VDF method content."
        return (
            recommendation,
            "medium",
            reason,
            evidence_terms(text),
            "no_or_indirect",
            "yes" if recommendation == "downgrade_structured_secondary" else "no",
        )

    if prior_decision == "include_core_A_original_method" and contribution in {"method_contribution_unclear", "method_evidence"}:
        return (
            "maybe_full_text_required",
            "low",
            "Previously labelled Core A but title/abstract evidence is not enough to verify a function-form contribution.",
            evidence_terms(text),
            "unclear",
            "yes",
        )

    if prior_decision == "include_core_A_original_method":
        return (
            "retain_core_A_original_method",
            "low",
            "Prior Core A retained provisionally, but metadata evidence for the exact BPR/VDF modification should be checked in full text.",
            evidence_terms(text),
            "possible",
            "yes",
        )

    return (
        "maybe_full_text_required",
        "low",
        "Core status cannot be resolved from title/abstract/keywords alone.",
        evidence_terms(text),
        "unclear",
        "yes",
    )


def build_audit() -> pd.DataFrame:
    df = pd.read_csv(INPUT_CSV, dtype=str).fillna("")
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows = []
    for raw in df.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        recommendation, confidence, reason, terms, modification, needs_full_text = classify(row)
        row["core_audit_recommendation"] = recommendation
        row["core_audit_confidence"] = confidence
        row["core_audit_reason"] = reason
        row["core_audit_evidence_terms"] = terms
        row["bpr_modification_or_improvement_audit"] = modification
        row["needs_full_text_core_audit"] = needs_full_text
        row["core_false_positive_risk"] = (
            "high" if recommendation.startswith("downgrade_exclude") else
            "medium" if recommendation in {"downgrade_structured_secondary", "maybe_full_text_required"} else
            "low"
        )
        row["core_audit_screened_by"] = "ai_screening_assistant"
        row["core_audit_model_or_tool"] = "codex"
        row["core_audit_screened_at"] = reviewed_at
        row["core_audit_decision_status"] = "ai_core_audit_unverified"
        row["human_core_audit_decision"] = ""
        row["human_core_audit_reason"] = ""
        row["human_core_audit_by"] = ""
        row["human_core_audit_at"] = ""
        rows.append(row)
    return pd.DataFrame(rows)


def build_summary(audit: pd.DataFrame) -> pd.DataFrame:
    rows = [{"metric": "core_candidates_audited", "records": len(audit)}]
    for col in [
        "core_audit_recommendation",
        "core_audit_confidence",
        "core_false_positive_risk",
        "assistant_study_level_decision",
        "method_contribution_primary_reviewed",
        "application_only_risk_reviewed",
        "source_pools",
    ]:
        for value, count in sorted(Counter(audit[col]).items()):
            rows.append({"metric": f"{col}:{value}", "records": count})
    rows.append({"metric": "screening_decisions_changed_by_this_script", "records": 0})
    rows.append({"metric": "final_human_verified_counts_generated", "records": 0})
    return pd.DataFrame(rows)


def write_outputs(audit: pd.DataFrame) -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    downgrade = audit[audit["core_audit_recommendation"].str.startswith("downgrade_")].copy()
    audit.to_csv(AUDIT_CSV, index=False)
    downgrade.to_csv(DOWNGRADE_CSV, index=False)
    summary = build_summary(audit)
    summary.to_csv(SUMMARY_CSV, index=False)
    with pd.ExcelWriter(AUDIT_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "AI-assisted core-candidate deep audit for BPR/VDF method contribution."},
                {"item": "status", "value": "ai_core_audit_unverified; human fields remain blank."},
                {"item": "records", "value": str(len(audit))},
                {"item": "downgrade_candidates", "value": str(len(downgrade))},
                {"item": "final_human_verified_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        audit.to_excel(writer, sheet_name="core_deep_audit", index=False)
        downgrade.to_excel(writer, sheet_name="downgrade_candidates", index=False)
        for recommendation, part in audit.groupby("core_audit_recommendation", sort=True):
            sheet_name = recommendation[:31]
            part.to_excel(writer, sheet_name=sheet_name, index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    validate(audit)


def validate(audit: pd.DataFrame) -> None:
    source = pd.read_csv(INPUT_CSV, dtype=str).fillna("")
    errors = []
    if len(audit) != len(source):
        errors.append(f"audit rows {len(audit)} != source core rows {len(source)}")
    if audit["primary_review_record_id"].duplicated().any():
        errors.append("duplicate primary_review_record_id in core audit")
    bad = sorted(set(audit["core_audit_recommendation"]) - ALLOWED_RECOMMENDATIONS)
    if bad:
        errors.append("unexpected core audit recommendations: " + ", ".join(bad))
    if audit["core_audit_decision_status"].ne("ai_core_audit_unverified").any():
        errors.append("core audit contains non-unverified status values")
    for col in ["human_core_audit_decision", "human_core_audit_reason", "human_core_audit_by", "human_core_audit_at"]:
        if audit[col].astype(str).str.strip().any():
            errors.append(f"{col} is not blank")
    if audit["core_audit_evidence_terms"].astype(str).str.strip().eq("").any():
        errors.append("blank core_audit_evidence_terms values")

    counts = audit["core_audit_recommendation"].value_counts().to_dict()
    lines = [
        "# Core Candidate Deep Audit Validation",
        "",
        f"- Core candidates audited: {len(audit)}",
        f"- Retain Core A: {counts.get('retain_core_A_original_method', 0)}",
        f"- Retain Core B: {counts.get('retain_core_B_method_evidence', 0)}",
        f"- Downgrade structured secondary: {counts.get('downgrade_structured_secondary', 0)}",
        f"- Downgrade application-only: {counts.get('downgrade_exclude_application_only', 0)}",
        f"- Downgrade out-of-scope: {counts.get('downgrade_exclude_out_of_scope', 0)}",
        f"- Maybe full text required: {counts.get('maybe_full_text_required', 0)}",
        f"- Audit CSV: `{AUDIT_CSV.relative_to(PROJECT_ROOT)}`",
        f"- Audit workbook: `{AUDIT_XLSX.relative_to(PROJECT_ROOT)}`",
        "- Screening decisions changed by this script: no",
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
                "- Recommendations use approved core-audit labels.",
                "- Human verification fields remain blank.",
                "- Outputs are audit recommendations only.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("core candidate deep audit validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    audit = build_audit()
    write_outputs(audit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
