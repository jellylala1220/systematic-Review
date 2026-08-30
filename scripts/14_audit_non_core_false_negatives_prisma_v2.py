#!/usr/bin/env python3
"""Audit non-core assistant decisions for possible BPR/VDF false negatives.

This is a title/abstract/keywords audit. It does not change screening decisions
and does not create final PRISMA included counts.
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

ASSISTANT_DECISIONS = PROCESSED / "assistant_final_title_abstract_decisions_prisma_v2.csv"
AUDIT_CSV = LOGS / "non_core_false_negative_audit_prisma_v2.csv"
HIGH_RISK_CSV = LOGS / "non_core_false_negative_high_risk_review_queue_prisma_v2.csv"
SUMMARY_CSV = TABLES / "non_core_false_negative_audit_summary_prisma_v2.csv"
VALIDATION_MD = LOGS / "non_core_false_negative_audit_validation_prisma_v2.md"

CORE_DECISIONS = {"include_core_A_original_method", "include_core_B_method_evidence"}

STRONG_METHOD_PATTERNS = [
    ("explicit_modified_bpr", r"modified bpr|improved bpr|revised bpr|modified bureau of public roads?|improved bureau of public roads?"),
    ("explicit_new_vdf_lpf", r"new .{0,50}(volume[- ]delay|vdf|link performance|road impedance|traffic impedance|travel time function)|develop(?:ed|ing|s)? .{0,50}(volume[- ]delay|vdf|link performance|road impedance|traffic impedance|travel time function)"),
    ("explicit_calibration_bpr_vdf", r"calibrat(?:e|ed|ion|ing).{0,60}(bpr|volume[- ]delay|vdf|link performance|road impedance)|(bpr|volume[- ]delay|vdf|link performance|road impedance).{0,60}calibrat"),
    ("explicit_compare_vdf_family", r"(bpr|conical|ak[çc]elik|davidson|spiess).{0,80}(compar|validat|benchmark)|(compar|validat|benchmark).{0,80}(bpr|conical|ak[çc]elik|davidson|spiess)"),
    ("explicit_uncertainty_reliability_vdf", r"(bpr|volume[- ]delay|vdf|link performance).{0,80}(uncertain|uncertainty|reliability|stochastic|probabilistic)|(uncertain|uncertainty|reliability|stochastic|probabilistic).{0,80}(bpr|volume[- ]delay|vdf|link performance)"),
    ("explicit_capacity_voc_vdf", r"(bpr|volume[- ]delay|vdf|link performance).{0,80}(capacity|volume[- ]to[- ]capacity|v/c|oversaturat|demand[- ]to[- ]capacity)|(capacity|volume[- ]to[- ]capacity|v/c|oversaturat|demand[- ]to[- ]capacity).{0,80}(bpr|volume[- ]delay|vdf|link performance)"),
]

BPR_VDF_TERMS = r"\bbpr\b|bureau of public roads?|volume[- ]delay function|\bvdf\b|link performance function|road impedance function|traffic impedance function|link travel time function"
ROAD_CONTEXT = r"traffic|transport|transportation|road traffic|road network|road capacity|road impedance|route choice|traffic assignment|trip assignment|link performance|link travel time|travel time|vehicle|vehicular|highway|freeway|motorway|arterial|congestion|corridor|intersection|demand model|traffic flow|traffic volume|traffic speed"
APPLICATION_CONTEXT = r"route planning|routing|dispatch|emergency|casualty|evacuation|charging|emission|mode choice|passenger choice|community opening|policy|network design|signal control|bus lane|resilience|accessibility|pricing"
OUT_OF_SCOPE_CONTEXT = r"rail|railway|air|aviation|maritime|pedestrian|footpath|public transport|transit only|agv|warehouse"
NON_ROAD_COLLISION_CONTEXT = r"protein|proteorhodopsin|biogenesis|bamboo|coal|solar cell|molecule|tomato|rhizobacteria|ocean|antarctic|renal|angioplasty|josephson|superconduct|acid|mine drainage|bacillus|phosphate|compost|rhodopsin|chromatography|ion mobility|alloy|biochemical|catalysis"


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def matched_signals(text: str) -> list[str]:
    return [label for label, pattern in STRONG_METHOD_PATTERNS if re.search(pattern, text, flags=re.I)]


def risk_level(decision: str, text: str, signals: list[str], curated_override_applied: str = "") -> str:
    has_term = bool(re.search(BPR_VDF_TERMS, text, flags=re.I))
    road = bool(re.search(ROAD_CONTEXT, text, flags=re.I))
    app = bool(re.search(APPLICATION_CONTEXT, text, flags=re.I))
    out = bool(re.search(OUT_OF_SCOPE_CONTEXT, text, flags=re.I))
    non_road_collision = bool(re.search(NON_ROAD_COLLISION_CONTEXT, text, flags=re.I))
    if curated_override_applied == "yes":
        return "low_curated_non_core_decision_documented"
    if has_term and non_road_collision:
        return "low_non_road_acronym_collision"
    if decision.startswith("exclude") and signals and road and not out:
        return "high_possible_core_false_negative"
    if decision.startswith("exclude") and has_term and road and not out:
        return "medium_possible_core_false_negative"
    if decision in {"maybe_full_text_required", "structured_secondary"} and signals:
        return "medium_non_core_boundary_needs_human_check"
    if decision in {"maybe_full_text_required", "structured_secondary"} and has_term:
        return "low_non_core_boundary_documented"
    if app and has_term:
        return "low_application_context_documented"
    return "low_no_false_negative_signal"


def recommendation(decision: str, risk: str) -> str:
    if risk == "high_possible_core_false_negative":
        return "manual_review_for_possible_core_upgrade"
    if risk == "medium_possible_core_false_negative":
        return "manual_review_title_abstract_before_accepting_exclusion"
    if risk == "medium_non_core_boundary_needs_human_check":
        return "retain_non_core_unless_full_text_shows_general_method_contribution"
    if decision == "maybe_full_text_required":
        return "already_in_maybe_full_text_queue"
    if decision == "structured_secondary":
        return "already_in_structured_secondary_queue"
    return "no_action_required_from_metadata"


def evidence_terms(text: str, signals: list[str]) -> str:
    terms = list(signals)
    if re.search(BPR_VDF_TERMS, text, flags=re.I):
        terms.append("bpr_vdf_lpf_term_present")
    if re.search(APPLICATION_CONTEXT, text, flags=re.I):
        terms.append("application_context_present")
    if re.search(OUT_OF_SCOPE_CONTEXT, text, flags=re.I):
        terms.append("out_of_scope_context_present")
    if re.search(ROAD_CONTEXT, text, flags=re.I):
        terms.append("road_traffic_context_present")
    if re.search(NON_ROAD_COLLISION_CONTEXT, text, flags=re.I):
        terms.append("possible_non_road_acronym_collision")
    return "; ".join(dict.fromkeys(terms))


def build_audit() -> pd.DataFrame:
    df = pd.read_csv(ASSISTANT_DECISIONS, dtype=str).fillna("")
    non_core = df[~df["assistant_final_decision"].isin(CORE_DECISIONS)].copy()
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows = []
    for raw in non_core.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        text = " ".join([row.get("title", ""), row.get("abstract", ""), row.get("keywords", "")])
        signals = matched_signals(text)
        risk = risk_level(row.get("assistant_final_decision", ""), text, signals, row.get("curated_override_applied", ""))
        rows.append(
            {
                "review_record_id": row.get("review_record_id", ""),
                "assistant_screening_pool": row.get("assistant_screening_pool", ""),
                "assistant_final_decision": row.get("assistant_final_decision", ""),
                "curated_override_applied": row.get("curated_override_applied", ""),
                "false_negative_risk": risk,
                "false_negative_audit_recommendation": recommendation(row.get("assistant_final_decision", ""), risk),
                "false_negative_signal_terms": evidence_terms(text, signals),
                "title": row.get("title", ""),
                "authors": row.get("authors", ""),
                "year": row.get("year", ""),
                "venue": row.get("venue", ""),
                "doi": row.get("doi", ""),
                "database": row.get("database", ""),
                "query_no": row.get("query_no", ""),
                "source_file": row.get("source_file", ""),
                "abstract": row.get("abstract", ""),
                "keywords": row.get("keywords", ""),
                "assistant_decision_basis": row.get("assistant_decision_basis", ""),
                "strict_evidence_terms": row.get("strict_evidence_terms", ""),
                "curated_override_reason": row.get("curated_override_reason", ""),
                "false_negative_audited_by": "ai_screening_assistant",
                "false_negative_audit_model_or_tool": "codex",
                "false_negative_audited_at": reviewed_at,
                "human_false_negative_review_decision": "",
                "human_false_negative_review_reason": "",
                "human_false_negative_review_by": "",
                "human_false_negative_review_at": "",
            }
        )
    return pd.DataFrame(rows)


def build_summary(audit: pd.DataFrame) -> pd.DataFrame:
    rows = [{"metric": "non_core_records_audited", "records": len(audit)}]
    for col in [
        "assistant_final_decision",
        "false_negative_risk",
        "false_negative_audit_recommendation",
        "assistant_screening_pool",
    ]:
        for value, count in sorted(Counter(audit[col]).items()):
            rows.append({"metric": f"{col}:{value}", "records": count})
    rows.append({"metric": "final_human_verified_counts_generated", "records": 0})
    return pd.DataFrame(rows)


def write_outputs(audit: pd.DataFrame) -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    audit.to_csv(AUDIT_CSV, index=False)
    high = audit[audit["false_negative_risk"].isin(["high_possible_core_false_negative", "medium_possible_core_false_negative"])].copy()
    high.to_csv(HIGH_RISK_CSV, index=False)
    summary = build_summary(audit)
    summary.to_csv(SUMMARY_CSV, index=False)
    validate(audit, high)


def validate(audit: pd.DataFrame, high: pd.DataFrame) -> None:
    all_df = pd.read_csv(ASSISTANT_DECISIONS, dtype=str).fillna("")
    non_core_n = int((~all_df["assistant_final_decision"].isin(CORE_DECISIONS)).sum())
    errors = []
    if len(audit) != non_core_n:
        errors.append(f"audit rows {len(audit)} != current non-core rows {non_core_n}")
    if audit["review_record_id"].duplicated().any():
        errors.append("duplicate review_record_id in non-core audit")
    human_cols = [
        "human_false_negative_review_decision",
        "human_false_negative_review_reason",
        "human_false_negative_review_by",
        "human_false_negative_review_at",
    ]
    for col in human_cols:
        if audit[col].astype(str).str.strip().any():
            errors.append(f"{col} is not blank")
    lines = [
        "# Non-Core False-Negative Audit Validation",
        "",
        f"- Non-core records audited: {len(audit)}",
        f"- High/medium possible false-negative review queue: {len(high)}",
        f"- High possible core false negatives: {int(audit['false_negative_risk'].eq('high_possible_core_false_negative').sum())}",
        f"- Medium possible core false negatives: {int(audit['false_negative_risk'].eq('medium_possible_core_false_negative').sum())}",
        f"- Audit file: `{AUDIT_CSV.relative_to(PROJECT_ROOT)}`",
        f"- High-risk queue: `{HIGH_RISK_CSV.relative_to(PROJECT_ROOT)}`",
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
                "- Every current non-core assistant decision is represented in the false-negative audit.",
                "- High/medium-risk records are separated for manual-style review.",
                "- Human verification fields remain blank.",
                "- No final included counts are generated.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("non-core false-negative audit validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    audit = build_audit()
    write_outputs(audit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
