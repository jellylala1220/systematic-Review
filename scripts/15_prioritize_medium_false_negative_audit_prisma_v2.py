#!/usr/bin/env python3
"""Prioritise medium-risk non-core false-negative records for manual-style audit.

This script does not change any screening decisions and does not create final
PRISMA included counts. It ranks the medium false-negative queue so the reviewer
can read the records most likely to hide BPR/VDF method-evolution contributions
before spending time on ordinary assignment/routing/application papers.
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
TABLES = PROJECT_ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"

INPUT_CSV = LOGS / "non_core_false_negative_high_risk_review_queue_prisma_v2.csv"
PRIORITY_CSV = LOGS / "medium_false_negative_priority_queue_prisma_v2.csv"
PRIORITY_XLSX = LOGS / "medium_false_negative_priority_queue_prisma_v2.xlsx"
SUMMARY_CSV = TABLES / "medium_false_negative_priority_summary_prisma_v2.csv"
VALIDATION_MD = LOGS / "medium_false_negative_priority_validation_prisma_v2.md"

PRIORITY_EXTRA_COLUMNS = [
    "medium_audit_priority",
    "medium_audit_priority_rank",
    "medium_audit_reason",
    "method_signal_terms",
    "recommended_next_action",
    "medium_audit_prioritized_by",
    "medium_audit_model_or_tool",
    "medium_audit_prioritized_at",
    "human_medium_audit_decision",
    "human_medium_audit_reason",
    "human_medium_audit_by",
    "human_medium_audit_at",
]


TITLE_STRONG_METHOD_PATTERNS = [
    ("title_volume_delay_function", r"volume[- ]delay function"),
    ("title_link_performance_function", r"link performance function"),
    ("title_road_impedance_function", r"road impedance function"),
    ("title_traffic_impedance_function", r"traffic impedance function"),
    ("title_bpr_function", r"\bbpr function\b|bureau of public roads? function"),
    ("title_capacity_restraint_function", r"capacity[- ]restraint function"),
    ("title_delay_function", r"\bdelay function\b"),
    ("title_link_travel_time_function", r"link travel time (function|model)"),
]

BPR_VDF_TERMS = [
    ("bpr", r"\bbpr\b"),
    ("bureau_of_public_roads", r"bureau of public roads?"),
    ("vdf", r"\bvdf\b|volume[- ]delay"),
    ("link_performance", r"link performance"),
    ("road_impedance", r"road impedance"),
    ("traffic_impedance", r"traffic impedance"),
    ("capacity_restraint", r"capacity[- ]restraint"),
    ("link_travel_time_function", r"link travel time (function|model)"),
]

MODEL_SPECIFIC_TERMS = [
    ("bpr_function", r"\bbpr function\b|bureau of public roads? function"),
    ("volume_delay_function", r"volume[- ]delay function|\bvdf\b"),
    ("volume_delay_model", r"volume[- ]delay"),
    ("link_performance_function", r"link performance function"),
    ("road_impedance_function", r"road impedance function"),
    ("traffic_impedance_function", r"traffic impedance function"),
    ("capacity_restraint_function", r"capacity[- ]restraint function"),
    ("link_travel_time_function", r"link travel time (function|model)"),
    ("delay_function_with_assignment_context", r"delay function.{0,80}(traffic assignment|route choice|network loading|link|road|traffic)|(traffic assignment|route choice|network loading|link|road|traffic).{0,80}delay function"),
]

METHOD_TERMS = [
    ("calibration", r"calibrat(?:e|ed|ion|ing)"),
    ("validation", r"validat(?:e|ed|ion|ing)"),
    ("comparison", r"compar(?:e|ed|ison|ing)|benchmark"),
    ("modification", r"modif(?:y|ied|ication)|improv(?:e|ed|ement)|revis(?:e|ed|ion)"),
    ("new_or_developed", r"\bnew\b|develop(?:ed|ing|s)?|formulat(?:e|ed|ion|ing)|propos(?:e|ed|ing)"),
    ("estimation", r"estimat(?:e|ed|ion|ing)|identif(?:y|ied|ication)|infer(?:red|ence|ring)"),
    ("parameters", r"parameter|coefficient|alpha|beta"),
    ("capacity", r"capacity|volume[- ]to[- ]capacity|v/c|oversaturat|demand[- ]to[- ]capacity"),
    ("uncertainty", r"uncertain|uncertainty|stochastic|probabilistic|reliability|transferability"),
    ("fundamental_diagram", r"fundamental diagram|density|speed[- ]flow|flow[- ]speed"),
    ("named_vdf_family", r"conical|ak[çc]elik|davidson|spiess"),
    ("truck_hgv", r"\bhgv\b|truck|heavy vehicle|multi[- ]class"),
]

BOUNDARY_THEORY_TERMS = [
    ("traffic_assignment", r"traffic assignment|trip assignment|user equilibrium|system optimal|wardrop"),
    ("route_choice", r"route choice|path choice|route selection"),
    ("network_design", r"network design|capacity expansion|toll|pricing|congestion pricing"),
    ("dynamic_network", r"dynamic traffic assignment|day[- ]to[- ]day|network loading"),
    ("planning_model", r"transport planning|travel demand model|four[- ]step"),
]

APPLICATION_ONLY_TERMS = [
    ("routing_application", r"routing|route planning|path planning|navigation"),
    ("emergency_evacuation", r"emergency|evacuation|casualty|disaster|rescue"),
    ("ev_charging", r"electric vehicle|charging station|\bev\b"),
    ("emissions_energy", r"emission|fuel|energy consumption|carbon"),
    ("accessibility_policy", r"accessibility|policy|land use|community opening"),
    ("logistics_supply", r"logistics|freight distribution|supply chain|delivery"),
    ("signal_or_control_case", r"signal control|traffic light|intersection control|bus lane"),
]

NON_ROAD_COLLISION_TERMS = [
    ("biomed_collision", r"protein|proteorhodopsin|biogenesis|renal|angioplasty|bacillus|biochemical"),
    ("chemistry_collision", r"molecule|chromatography|ion mobility|catalysis|acid|alloy|solar cell"),
    ("environment_collision", r"bamboo|coal|mine drainage|compost|tomato|antarctic|ocean|phosphate"),
    ("physics_collision", r"josephson|superconduct"),
]

ROAD_CONTEXT = r"traffic|transport|transportation|road|highway|freeway|motorway|arterial|vehicle|vehicular|congestion|corridor|intersection|travel time|traffic flow|traffic volume|capacity"
PAVEMENT_MATERIAL_CONTEXT = r"pavement|subgrade|soil|concrete|gravel|crushed stone|roughness|load impact|roadside development|road mixtures|materials|brick pavement|legal performance requirements|finance|soil mapping"


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def labels_for(patterns: list[tuple[str, str]], text: str) -> list[str]:
    labels: list[str] = []
    for label, pattern in patterns:
        if re.search(pattern, text, flags=re.I):
            labels.append(label)
    return labels


def has_any(patterns: list[tuple[str, str]], text: str) -> bool:
    return bool(labels_for(patterns, text))


def priority_for(title: str, abstract: str, keywords: str, decision: str) -> tuple[str, str, str, str]:
    title_text = clean(title)
    body_text = " ".join([clean(abstract), clean(keywords)])
    all_text = " ".join([title_text, body_text])

    title_signals = labels_for(TITLE_STRONG_METHOD_PATTERNS, title_text)
    term_signals_title = labels_for(BPR_VDF_TERMS, title_text)
    term_signals_all = labels_for(BPR_VDF_TERMS, all_text)
    model_signals_title = labels_for(MODEL_SPECIFIC_TERMS, title_text)
    model_signals_all = labels_for(MODEL_SPECIFIC_TERMS, all_text)
    method_signals_title = labels_for(METHOD_TERMS, title_text)
    method_signals_all = labels_for(METHOD_TERMS, all_text)
    theory_signals = labels_for(BOUNDARY_THEORY_TERMS, all_text)
    application_signals = labels_for(APPLICATION_ONLY_TERMS, all_text)
    collision_signals = labels_for(NON_ROAD_COLLISION_TERMS, all_text)
    road_context = bool(re.search(ROAD_CONTEXT, all_text, flags=re.I))
    pavement_material_context = bool(re.search(PAVEMENT_MATERIAL_CONTEXT, all_text, flags=re.I))
    institution_only = bool(term_signals_all) and not bool(model_signals_all) and not bool(re.search(r"traffic assignment|link performance|road impedance|traffic impedance|volume[- ]delay|\bvdf\b", all_text, flags=re.I))

    signal_terms = "; ".join(
        dict.fromkeys(
            title_signals
            + term_signals_title
            + model_signals_title
            + method_signals_title
            + term_signals_all
            + model_signals_all
            + method_signals_all
            + theory_signals
            + application_signals
            + collision_signals
            + (["bureau_or_bpr_institution_only"] if institution_only else [])
            + (["pavement_material_context"] if pavement_material_context else [])
        )
    )

    if institution_only and pavement_material_context:
        return (
            "M4_likely_application_or_acronym",
            "BPR/Bureau signal appears to be institutional or pavement/materials context, not a BPR/VDF function contribution.",
            signal_terms,
            "document_non_core_institution_or_pavement_context",
        )

    if collision_signals and not road_context:
        return (
            "M4_likely_application_or_acronym",
            "Non-road acronym/topic collision dominates the title/abstract.",
            signal_terms,
            "document_non_core_collision_unless_human_review_finds_road_vdf_context",
        )

    if title_signals and model_signals_title and method_signals_title:
        return (
            "M1_explicit_method_title_signal",
            "Title contains explicit BPR/VDF/link performance function signal plus method verb/parameter/capacity signal.",
            signal_terms,
            "read_title_abstract_first_for_possible_core_upgrade",
        )

    if model_signals_title and method_signals_title and road_context:
        return (
            "M1_explicit_method_title_signal",
            "Title combines BPR/VDF/impedance/link travel-time term with method contribution language in a road context.",
            signal_terms,
            "read_title_abstract_first_for_possible_core_upgrade",
        )

    if model_signals_all and method_signals_all and road_context:
        return (
            "M2_explicit_abstract_method_signal",
            "Abstract/keywords contain BPR/VDF/link performance terms with calibration/comparison/modification/uncertainty signals.",
            signal_terms,
            "read_abstract_for_possible_core_or_structured_secondary_upgrade",
        )

    if theory_signals and (model_signals_all or (term_signals_all and not institution_only)) and road_context:
        return (
            "M3_boundary_theory_assignment",
            "Traffic assignment/equilibrium/network theory context uses BPR/VDF terms but method contribution is not explicit.",
            signal_terms,
            "retain_for_boundary_review_before_accepting_exclusion",
        )

    if application_signals or decision == "exclude_application_only":
        return (
            "M4_likely_application_or_acronym",
            "Application/routing/planning context is stronger than BPR/VDF method contribution signal.",
            signal_terms,
            "likely_non_core_document_application_only_reason",
        )

    return (
        "M5_low_information_medium_flag",
        "Medium false-negative flag is driven by broad BPR/VDF/road terms, but metadata does not show a method contribution.",
        signal_terms,
        "sample_or_review_if_time_after_M1_M2_M3",
    )


def sort_key(priority: str) -> int:
    order = {
        "M1_explicit_method_title_signal": 1,
        "M2_explicit_abstract_method_signal": 2,
        "M3_boundary_theory_assignment": 3,
        "M4_likely_application_or_acronym": 4,
        "M5_low_information_medium_flag": 5,
    }
    return order.get(priority, 99)


def build_priority_queue() -> pd.DataFrame:
    df = pd.read_csv(INPUT_CSV, dtype=str).fillna("")
    medium = df[df["false_negative_risk"].eq("medium_possible_core_false_negative")].copy()
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows = []
    for raw in medium.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        priority, reason, terms, action = priority_for(
            row.get("title", ""),
            row.get("abstract", ""),
            row.get("keywords", ""),
            row.get("assistant_final_decision", ""),
        )
        row["medium_audit_priority"] = priority
        row["medium_audit_priority_rank"] = str(sort_key(priority))
        row["medium_audit_reason"] = reason
        row["method_signal_terms"] = terms
        row["recommended_next_action"] = action
        row["medium_audit_prioritized_by"] = "ai_screening_assistant"
        row["medium_audit_model_or_tool"] = "codex"
        row["medium_audit_prioritized_at"] = reviewed_at
        row["human_medium_audit_decision"] = ""
        row["human_medium_audit_reason"] = ""
        row["human_medium_audit_by"] = ""
        row["human_medium_audit_at"] = ""
        rows.append(row)
    out = pd.DataFrame(rows)
    if out.empty:
        return pd.DataFrame(columns=list(medium.columns) + PRIORITY_EXTRA_COLUMNS)
    return out.sort_values(
        by=["medium_audit_priority_rank", "year", "review_record_id"],
        ascending=[True, True, True],
        na_position="last",
    ).reset_index(drop=True)


def build_summary(queue: pd.DataFrame) -> pd.DataFrame:
    rows = [{"metric": "medium_false_negative_records_prioritized", "records": len(queue)}]
    for col in [
        "medium_audit_priority",
        "assistant_final_decision",
        "assistant_screening_pool",
        "recommended_next_action",
    ]:
        for value, count in sorted(Counter(queue[col]).items()):
            rows.append({"metric": f"{col}:{value}", "records": count})
    rows.append({"metric": "screening_decisions_changed_by_this_script", "records": 0})
    rows.append({"metric": "final_human_verified_counts_generated", "records": 0})
    return pd.DataFrame(rows)


def write_outputs(queue: pd.DataFrame) -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    queue.to_csv(PRIORITY_CSV, index=False)
    summary = build_summary(queue)
    summary.to_csv(SUMMARY_CSV, index=False)
    with pd.ExcelWriter(PRIORITY_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "Prioritised review queue for medium-risk possible BPR/VDF false negatives."},
                {"item": "status", "value": "audit prioritisation only; no screening decisions changed."},
                {"item": "records", "value": str(len(queue))},
                {"item": "final_human_verified_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        queue.to_excel(writer, sheet_name="medium_priority_queue", index=False)
        for priority, priority_df in queue.groupby("medium_audit_priority", sort=True):
            sheet_name = priority.split("_", 1)[0]
            priority_df.to_excel(writer, sheet_name=sheet_name, index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    validate(queue)


def validate(queue: pd.DataFrame) -> None:
    source = pd.read_csv(INPUT_CSV, dtype=str).fillna("")
    expected = int(source["false_negative_risk"].eq("medium_possible_core_false_negative").sum())
    errors = []
    if len(queue) != expected:
        errors.append(f"priority queue rows {len(queue)} != medium false-negative rows {expected}")
    if queue["review_record_id"].duplicated().any():
        errors.append("duplicate review_record_id in medium priority queue")
    allowed = {
        "M1_explicit_method_title_signal",
        "M2_explicit_abstract_method_signal",
        "M3_boundary_theory_assignment",
        "M4_likely_application_or_acronym",
        "M5_low_information_medium_flag",
    }
    bad_priorities = sorted(set(queue["medium_audit_priority"]) - allowed)
    if bad_priorities:
        errors.append(f"unexpected priorities: {bad_priorities}")
    human_cols = [
        "human_medium_audit_decision",
        "human_medium_audit_reason",
        "human_medium_audit_by",
        "human_medium_audit_at",
    ]
    for col in human_cols:
        if queue[col].astype(str).str.strip().any():
            errors.append(f"{col} is not blank")
    if queue["recommended_next_action"].astype(str).str.strip().eq("").any():
        errors.append("blank recommended_next_action values")

    counts = queue["medium_audit_priority"].value_counts().to_dict()
    lines = [
        "# Medium False-Negative Priority Validation",
        "",
        f"- Medium false-negative records prioritised: {len(queue)}",
        f"- M1 explicit method title signal: {counts.get('M1_explicit_method_title_signal', 0)}",
        f"- M2 explicit abstract method signal: {counts.get('M2_explicit_abstract_method_signal', 0)}",
        f"- M3 boundary theory/assignment: {counts.get('M3_boundary_theory_assignment', 0)}",
        f"- M4 likely application/acronym: {counts.get('M4_likely_application_or_acronym', 0)}",
        f"- M5 low-information medium flag: {counts.get('M5_low_information_medium_flag', 0)}",
        f"- Priority CSV: `{PRIORITY_CSV.relative_to(PROJECT_ROOT)}`",
        f"- Priority workbook: `{PRIORITY_XLSX.relative_to(PROJECT_ROOT)}`",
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
                "- Every medium-risk possible false-negative record is represented once.",
                "- Priority labels use the approved medium-audit buckets.",
                "- Human verification fields remain blank.",
                "- Outputs are audit queues only, not final PRISMA decisions.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("medium false-negative priority validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    queue = build_priority_queue()
    write_outputs(queue)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
