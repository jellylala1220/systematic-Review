#!/usr/bin/env python3
"""Classify remaining M4/M5 medium false-negative records for targeted audit.

The input is the medium-priority false-negative queue after explicit method
signals (M1/M2/M3) have been reviewed. This script does not change decisions and
does not generate final PRISMA included counts.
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

INPUT_CSV = LOGS / "medium_false_negative_priority_queue_prisma_v2.csv"
OUTPUT_CSV = LOGS / "remaining_m4_m5_false_negative_detailed_audit_queue_prisma_v2.csv"
OUTPUT_XLSX = LOGS / "remaining_m4_m5_false_negative_detailed_audit_queue_prisma_v2.xlsx"
SUMMARY_CSV = TABLES / "remaining_m4_m5_false_negative_detailed_audit_summary_prisma_v2.csv"
VALIDATION_MD = LOGS / "remaining_m4_m5_false_negative_detailed_audit_validation_prisma_v2.md"

REMAINING_EXTRA_COLUMNS = [
    "remaining_audit_category",
    "remaining_audit_rank",
    "remaining_audit_reason",
    "remaining_signal_terms",
    "remaining_recommended_next_action",
    "remaining_audit_classified_by",
    "remaining_audit_model_or_tool",
    "remaining_audit_classified_at",
    "human_remaining_audit_decision",
    "human_remaining_audit_reason",
    "human_remaining_audit_by",
    "human_remaining_audit_at",
]

POSSIBLE_CORE_PATTERNS = [
    ("modified_or_improved_bpr", r"modif(?:ied|y|ication)|improv(?:ed|e|ement)|revis(?:ed|e|ion)|updated|extended"),
    ("bpr_function", r"\bbpr function\b|bureau of public roads? function|bpr cost function|bpr congestion function"),
    ("speed_flow_curve", r"speed[- ]flow curve|speed[- ]volume|volume[- ]speed"),
    ("vdf_term", r"volume[- ]delay|\bvdf\b"),
    ("lpf_or_impedance", r"link performance function|road impedance|traffic impedance|link delay function|link travel time function|travel time function"),
    ("parameter_or_calibration", r"calibrat|parameter|coefficient|alpha|beta|power function"),
    ("method_property", r"integrab|convergen|monotone|convex|stability|sensitivity|transferability|validat|compar"),
]

HISTORY_BACKGROUND_PATTERNS = [
    ("bpr_institution", r"bureau of public roads?"),
    ("early_assignment", r"traffic assignment|minimum path|origin[- ]destination|fratar|wardrop|trip distribution"),
    ("hcm_capacity", r"highway capacity manual|\bhcm\b|capacity manual|road capacity|highway capacity"),
    ("historical_program", r"computer program|ibm|program for assigning traffic|traffic survey|planning study"),
]

APPLICATION_PATTERNS = [
    ("routing_navigation", r"routing|route guidance|path planning|navigation|route search"),
    ("ev_or_charging", r"electric vehicle|charging|battery|hydrogen refueling|autonomous mobility-on-demand|\bamod\b"),
    ("logistics_freight", r"logistics|freight|distribution|delivery|cold chain|supply chain|truck routing"),
    ("emergency_evacuation", r"emergency|evacuation|disaster|rescue|flooding|contraflow"),
    ("pricing_policy", r"pricing|toll|policy|mode choice|accessibility|land use|resident mobility"),
    ("emissions_energy", r"emission|energy|fuel|carbon|low-carbon|eco-routing|green"),
    ("network_design", r"network design|capacity expansion|road improvement|maintenance|work zone|infrastructure"),
    ("transit_public_transport", r"transit|bus service|metro|paratransit|public transport"),
]

COLLISION_PATTERNS = [
    ("pavement_roughness_materials", r"pavement|roughness|roughometer|subgrade|soil|concrete|asphalt|gravel|brick|road material|skid"),
    ("hydraulics_bridge", r"bridge|afflux|hec-ras|hydraulic|stormwater|bioretention|drainage"),
    ("non_transport_science", r"protein|biogenesis|molecule|catalysis|alloy|solar cell|bacillus|chromatography|renal"),
    ("network_security_or_backpressure", r"backpressure|back-pressure|intrusion detection|network security|satellite network|vanet|mpls|overlay routing"),
]


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def labels_for(patterns: list[tuple[str, str]], text: str) -> list[str]:
    return [label for label, pattern in patterns if re.search(pattern, text, flags=re.I)]


def classify(title: str, abstract: str, keywords: str, priority: str) -> tuple[str, str, str, str]:
    title = clean(title)
    abstract = clean(abstract)
    keywords = clean(keywords)
    all_text = " ".join([title, abstract, keywords])
    core_labels = labels_for(POSSIBLE_CORE_PATTERNS, all_text)
    history_labels = labels_for(HISTORY_BACKGROUND_PATTERNS, all_text)
    app_labels = labels_for(APPLICATION_PATTERNS, all_text)
    collision_labels = labels_for(COLLISION_PATTERNS, all_text)
    abstract_word_count = len(abstract.split())
    signal_terms = "; ".join(dict.fromkeys(core_labels + history_labels + app_labels + collision_labels))

    if abstract_word_count < 18:
        return (
            "R5_metadata_insufficient",
            "Title/abstract metadata is too sparse for a reliable false-negative decision.",
            signal_terms,
            "manual_check_if_title_suggests_bpr_vdf_method_or_context",
        )
    if collision_labels and not core_labels:
        return (
            "R4_non_road_or_pavement_acronym_collision",
            "Remaining signal is likely a pavement/materials/hydraulics/non-road acronym collision.",
            signal_terms,
            "document_non_core_collision_or_contextual_if_historical",
        )
    if len(core_labels) >= 3 and any(label in core_labels for label in ["bpr_function", "speed_flow_curve", "vdf_term", "lpf_or_impedance"]):
        return (
            "R1_possible_core_or_method_context",
            "Record still contains BPR/VDF/LPF function signal plus method/property terms.",
            signal_terms,
            "read_title_abstract_for_possible_core_or_structured_upgrade",
        )
    if history_labels and not app_labels:
        return (
            "R2_historical_or_contextual_background",
            "Likely historical BPR/HCM/traffic-assignment background source rather than core synthesis.",
            signal_terms,
            "review_for_contextual_background_or_exclusion",
        )
    if app_labels:
        return (
            "R3_likely_application_only",
            "Application/policy/routing/network-design context dominates over function-method contribution.",
            signal_terms,
            "document_application_only_unless_abstract_explicitly_modifies_bpr_vdf",
        )
    if history_labels:
        return (
            "R2_historical_or_contextual_background",
            "BPR/HCM/traffic-assignment context is present but no explicit method contribution is visible.",
            signal_terms,
            "review_for_contextual_background_or_exclusion",
        )
    if priority == "M5_low_information_medium_flag":
        return (
            "R5_metadata_insufficient",
            "Low-information medium flag without explicit application/collision classification.",
            signal_terms,
            "manual_check_sample_or_seek_full_text_only_if_title_is_seed_like",
        )
    return (
        "R6_low_priority_no_action_signal",
        "No remaining evidence of BPR/VDF method contribution after M1/M2/M3 audit.",
        signal_terms,
        "no_action_required_beyond_audit_sampling",
    )


def priority_rank(label: str) -> int:
    order = {
        "R1_possible_core_or_method_context": 1,
        "R2_historical_or_contextual_background": 2,
        "R5_metadata_insufficient": 3,
        "R3_likely_application_only": 4,
        "R4_non_road_or_pavement_acronym_collision": 5,
        "R6_low_priority_no_action_signal": 6,
    }
    return order.get(label, 99)


def build_queue() -> pd.DataFrame:
    df = pd.read_csv(INPUT_CSV, dtype=str).fillna("")
    remaining = df[df["medium_audit_priority"].isin(["M4_likely_application_or_acronym", "M5_low_information_medium_flag"])].copy()
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows = []
    for raw in remaining.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        label, reason, terms, action = classify(
            row.get("title", ""),
            row.get("abstract", ""),
            row.get("keywords", ""),
            row.get("medium_audit_priority", ""),
        )
        row["remaining_audit_category"] = label
        row["remaining_audit_rank"] = str(priority_rank(label))
        row["remaining_audit_reason"] = reason
        row["remaining_signal_terms"] = terms
        row["remaining_recommended_next_action"] = action
        row["remaining_audit_classified_by"] = "ai_screening_assistant"
        row["remaining_audit_model_or_tool"] = "codex"
        row["remaining_audit_classified_at"] = reviewed_at
        row["human_remaining_audit_decision"] = ""
        row["human_remaining_audit_reason"] = ""
        row["human_remaining_audit_by"] = ""
        row["human_remaining_audit_at"] = ""
        rows.append(row)
    out = pd.DataFrame(rows)
    if out.empty:
        return pd.DataFrame(columns=list(remaining.columns) + REMAINING_EXTRA_COLUMNS)
    return out.sort_values(
        by=["remaining_audit_rank", "year", "review_record_id"],
        ascending=[True, True, True],
        na_position="last",
    ).reset_index(drop=True)


def build_summary(queue: pd.DataFrame) -> pd.DataFrame:
    rows = [{"metric": "remaining_m4_m5_records_classified", "records": len(queue)}]
    for col in [
        "remaining_audit_category",
        "medium_audit_priority",
        "assistant_final_decision",
        "assistant_screening_pool",
        "remaining_recommended_next_action",
    ]:
        for value, count in sorted(Counter(queue[col]).items()):
            rows.append({"metric": f"{col}:{value}", "records": count})
    rows.append({"metric": "screening_decisions_changed_by_this_script", "records": 0})
    rows.append({"metric": "final_human_verified_counts_generated", "records": 0})
    return pd.DataFrame(rows)


def write_outputs(queue: pd.DataFrame) -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    queue.to_csv(OUTPUT_CSV, index=False)
    summary = build_summary(queue)
    summary.to_csv(SUMMARY_CSV, index=False)
    with pd.ExcelWriter(OUTPUT_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "Detailed audit queue for remaining M4/M5 medium false-negative records."},
                {"item": "status", "value": "classification only; no screening decisions changed."},
                {"item": "records", "value": str(len(queue))},
                {"item": "final_human_verified_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        queue.to_excel(writer, sheet_name="remaining_m4_m5_queue", index=False)
        for category, category_df in queue.groupby("remaining_audit_category", sort=True):
            sheet_name = category.split("_", 1)[0]
            category_df.to_excel(writer, sheet_name=sheet_name, index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    validate(queue)


def validate(queue: pd.DataFrame) -> None:
    source = pd.read_csv(INPUT_CSV, dtype=str).fillna("")
    expected = int(source["medium_audit_priority"].isin(["M4_likely_application_or_acronym", "M5_low_information_medium_flag"]).sum())
    errors = []
    if len(queue) != expected:
        errors.append(f"remaining queue rows {len(queue)} != expected M4/M5 rows {expected}")
    if queue["review_record_id"].duplicated().any():
        errors.append("duplicate review_record_id in remaining detailed queue")
    allowed = {
        "R1_possible_core_or_method_context",
        "R2_historical_or_contextual_background",
        "R3_likely_application_only",
        "R4_non_road_or_pavement_acronym_collision",
        "R5_metadata_insufficient",
        "R6_low_priority_no_action_signal",
    }
    bad = sorted(set(queue["remaining_audit_category"]) - allowed)
    if bad:
        errors.append(f"unexpected remaining audit categories: {bad}")
    human_cols = [
        "human_remaining_audit_decision",
        "human_remaining_audit_reason",
        "human_remaining_audit_by",
        "human_remaining_audit_at",
    ]
    for col in human_cols:
        if queue[col].astype(str).str.strip().any():
            errors.append(f"{col} is not blank")
    counts = queue["remaining_audit_category"].value_counts().to_dict()
    lines = [
        "# Remaining M4/M5 False-Negative Detailed Audit Validation",
        "",
        f"- Remaining M4/M5 records classified: {len(queue)}",
        f"- R1 possible core/method context: {counts.get('R1_possible_core_or_method_context', 0)}",
        f"- R2 historical/contextual background: {counts.get('R2_historical_or_contextual_background', 0)}",
        f"- R3 likely application only: {counts.get('R3_likely_application_only', 0)}",
        f"- R4 non-road/pavement/acronym collision: {counts.get('R4_non_road_or_pavement_acronym_collision', 0)}",
        f"- R5 metadata insufficient: {counts.get('R5_metadata_insufficient', 0)}",
        f"- R6 low-priority no-action signal: {counts.get('R6_low_priority_no_action_signal', 0)}",
        f"- Detailed queue CSV: `{OUTPUT_CSV.relative_to(PROJECT_ROOT)}`",
        f"- Detailed queue workbook: `{OUTPUT_XLSX.relative_to(PROJECT_ROOT)}`",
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
                "- Every remaining M4/M5 medium false-negative record is represented once.",
                "- Categories support targeted manual-style review.",
                "- Human verification fields remain blank.",
                "- Outputs are audit queues only, not final PRISMA decisions.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("remaining M4/M5 detailed audit validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    queue = build_queue()
    write_outputs(queue)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
