#!/usr/bin/env python3
"""Build BPR/VDF method-family saturation audit for PRISMA v2.

The audit checks whether the assistant-unverified core corpus covers the
planned BPR/VDF evolution families. It is based on title/abstract/keywords and
prefilled method-review labels only; it does not download full texts and does
not generate final included counts.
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
EXTRACTED = PROJECT_ROOT / "data" / "extracted" / "prisma_v2"
TABLES = PROJECT_ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"

INPUT_CSV = EXTRACTED / "core_abstract_method_review_matrix_prisma_v2.csv"
SUMMARY_CSV = TABLES / "method_family_saturation_audit_prisma_v2.csv"
MEMBERS_CSV = LOGS / "method_family_saturation_members_prisma_v2.csv"
WORKBOOK_XLSX = TABLES / "method_family_saturation_audit_prisma_v2.xlsx"
VALIDATION_MD = LOGS / "method_family_saturation_audit_validation_prisma_v2.md"


FAMILIES = [
    {
        "family_id": "F01_original_static_bpr",
        "family_label": "original/static BPR",
        "patterns": [
            r"\bbpr\b",
            r"bureau of public roads?",
            r"original_bpr_or_bpr_based",
            r"traditional bpr",
            r"regular bureau of public roads",
            r"bpr cost function",
            r"bpr latency function",
        ],
        "anchor_patterns": [
            r"\bbpr\b",
            r"bureau of public roads?",
            r"original_bpr_or_bpr_based",
            r"bpr cost function",
            r"bpr latency function",
        ],
        "full_text_question": "Confirm whether classic BPR is used as the baseline, comparator, or actual function form; extract equation and parameter values if reported.",
    },
    {
        "family_id": "F02_calibrated_bpr",
        "family_label": "calibrated BPR",
        "patterns": [
            r"calibrat",
            r"recalibrat",
            r"parameter estimation",
            r"parameter values",
            r"parameter_structure",
            r"alpha|beta",
            r"bpr formula parameters",
        ],
        "anchor_patterns": [
            r"calibrat",
            r"recalibrat",
            r"parameter estimation",
            r"bpr formula parameters",
            r"estimate parameters",
        ],
        "full_text_question": "Extract calibrated alpha/beta or equivalent parameters, calibration dataset, validation metric, and whether calibration is generalizable.",
    },
    {
        "family_id": "F03_alternative_vdf_family",
        "family_label": "Conical/Akcelik/Davidson/alternative VDF",
        "patterns": [
            r"conical",
            r"ak[çc]elik",
            r"davidson",
            r"spiess",
            r"exponential",
            r"alternative_vdf_family",
            r"improved speed-flow curves",
            r"singapore model",
        ],
        "anchor_patterns": [
            r"conical",
            r"ak[çc]elik",
            r"davidson",
            r"spiess",
            r"exponential",
            r"alternative_vdf_family",
            r"improved speed-flow curves",
        ],
        "full_text_question": "Identify the alternative VDF form, compare it against BPR, and extract assumptions and performance claims.",
    },
    {
        "family_id": "F04_road_class_facility_specific",
        "family_label": "road-class/facility-specific calibration",
        "patterns": [
            r"road class",
            r"facility",
            r"freeway|urban street|arterial|expressway|high occupancy vehicle|hov|ramp|weaving",
            r"road_environment",
            r"local conditions",
            r"facility[- ]specific",
        ],
        "anchor_patterns": [
            r"road class",
            r"facility",
            r"freeway|urban street|arterial|expressway|high occupancy vehicle|hov|ramp|weaving",
            r"local conditions",
            r"facility[- ]specific",
        ],
        "full_text_question": "Check road class/facility type, local setting, transferability, and whether the function/parameters differ by facility.",
    },
    {
        "family_id": "F05_interrupted_uninterrupted_flow",
        "family_label": "interrupted vs uninterrupted flow",
        "patterns": [
            r"signal|intersection|interrupted flow|uninterrupted flow",
            r"platoon|cycle time|green time|offset",
            r"signal_or_intersection",
            r"traffic signal",
        ],
        "anchor_patterns": [
            r"signal|intersection|interrupted flow|uninterrupted flow",
            r"platoon|cycle time|green time|offset",
            r"signal_or_intersection",
        ],
        "full_text_question": "Determine whether the method explicitly models signal/intersection delay or distinguishes interrupted and uninterrupted facilities.",
    },
    {
        "family_id": "F06_hgv_truck_multiclass",
        "family_label": "HGV/truck/multi-class adjustment",
        "patterns": [
            r"\bhgv\b",
            r"truck|heavy vehicle|multi[- ]class|vehicle class|heterogeneous traffic|taxi",
            r"hgv_truck_multiclass",
            r"passenger car unit|pcu",
        ],
        "anchor_patterns": [
            r"\bhgv\b",
            r"truck|heavy vehicle|multi[- ]class|vehicle class|heterogeneous traffic|taxi",
            r"hgv_truck_multiclass",
            r"passenger car unit|pcu",
        ],
        "full_text_question": "Extract vehicle-class treatment, HGV/truck/taxi adjustment, PCU logic, and whether class effects modify BPR/VDF parameters or form.",
    },
    {
        "family_id": "F07_stochastic_capacity_reliability",
        "family_label": "stochastic capacity/reliability",
        "patterns": [
            r"stochastic",
            r"reliability",
            r"random capacity",
            r"capacity uncertainty",
            r"supply uncertainty",
            r"travel time budget",
            r"stochastic_capacity_reliability",
        ],
        "anchor_patterns": [
            r"stochastic",
            r"reliability",
            r"random capacity",
            r"capacity uncertainty",
            r"supply uncertainty",
            r"travel time budget",
            r"stochastic_capacity_reliability",
        ],
        "full_text_question": "Extract stochastic capacity/reliability assumptions, probability treatment, and whether uncertainty changes link function form or assignment objective.",
    },
    {
        "family_id": "F08_parameter_uncertainty",
        "family_label": "parameter uncertainty",
        "patterns": [
            r"parameter uncertainty",
            r"uncertainty in .*parameter",
            r"uncertain.*parameter",
            r"speed-flow curve parameters",
            r"bpr formula parameters",
            r"confidence interval",
            r"sensitivity",
        ],
        "anchor_patterns": [
            r"parameter uncertainty",
            r"uncertainty in .*parameter",
            r"uncertain.*parameter",
            r"speed-flow curve parameters",
            r"bpr formula parameters",
            r"confidence interval",
            r"sensitivity",
        ],
        "full_text_question": "Extract uncertain parameters, uncertainty propagation method, sensitivity/interval results, and implication for BPR/VDF use.",
    },
    {
        "family_id": "F09_fd_density_based_vdf",
        "family_label": "FD/density-based VDF",
        "patterns": [
            r"fundamental diagram",
            r"density",
            r"speed[- ]density",
            r"density[- ]delay",
            r"macroscopic fundamental diagram|\bmfd\b",
            r"density_fd_basis",
        ],
        "anchor_patterns": [
            r"fundamental diagram",
            r"density",
            r"speed[- ]density",
            r"density[- ]delay",
            r"macroscopic fundamental diagram|\bmfd\b",
            r"density_fd_basis",
        ],
        "full_text_question": "Check whether volume is replaced or complemented by density/FD variables; extract density-delay/speed-density relation.",
    },
    {
        "family_id": "F10_dynamic_adaptive_bpr",
        "family_label": "dynamic/adaptive BPR",
        "patterns": [
            r"dynamic bpr",
            r"dynamic|adaptive|real[- ]time|time[- ]dependent|day[- ]to[- ]day",
            r"dynamic_or_real_time",
            r"reinforcement learning|q[- ]learning",
        ],
        "anchor_patterns": [
            r"dynamic bpr",
            r"adaptive|real[- ]time|time[- ]dependent|day[- ]to[- ]day",
            r"dynamic_or_real_time",
            r"reinforcement learning|q[- ]learning",
        ],
        "full_text_question": "Check whether the BPR/VDF is time-dependent, adaptive, or embedded in dynamic assignment/control; extract time-varying components.",
    },
    {
        "family_id": "F11_road_impedance_link_performance",
        "family_label": "road impedance/link performance function",
        "patterns": [
            r"road impedance",
            r"traffic impedance",
            r"link performance",
            r"link cost",
            r"latency function",
            r"link travel time function",
            r"impedance function",
            r"link_impedance_or_cost",
            r"link_performance",
        ],
        "anchor_patterns": [
            r"road impedance",
            r"traffic impedance",
            r"link performance",
            r"link cost",
            r"latency function",
            r"link travel time function",
            r"impedance function",
            r"link_impedance_or_cost",
        ],
        "full_text_question": "Extract link performance/road impedance function, relation to BPR/VDF, and assignment context.",
    },
]


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def joined_text(row: dict[str, str]) -> str:
    fields = [
        "title",
        "abstract_for_screening",
        "keywords_for_screening",
        "method_family_from_core_queue",
        "method_contribution_from_core_queue",
        "method_contribution_dimensions_from_core_queue",
        "bpr_vdf_modification_type_audit",
        "bpr_vdf_method_novelty_level",
        "abstract_evidence_terms_or_short_phrase",
        "full_text_reviewer_question",
    ]
    return " ".join(clean(row.get(field, "")) for field in fields)


def family_matches(text: str, family: dict[str, object]) -> list[str]:
    matches: list[str] = []
    for pattern in family["patterns"]:  # type: ignore[index]
        if re.search(str(pattern), text, flags=re.I):
            matches.append(str(pattern))
    return matches


def family_anchor_matches(text: str, family: dict[str, object]) -> list[str]:
    matches: list[str] = []
    for pattern in family.get("anchor_patterns", family["patterns"]):  # type: ignore[index]
        if re.search(str(pattern), text, flags=re.I):
            matches.append(str(pattern))
    return matches


def coverage_status(n_records: int, high_conf: int, core_a: int) -> str:
    if n_records == 0:
        return "not_covered_in_ai_core"
    if n_records >= 10 and high_conf >= 5:
        return "well_covered_abstract_level"
    if n_records >= 4:
        return "moderately_covered_needs_full_text_confirmation"
    if n_records >= 1:
        return "thin_coverage_needs_targeted_full_text_or_snowball_check"
    return "not_covered_in_ai_core"


def evidence_strength(n_records: int, high_conf: int, medium_low: int) -> str:
    if n_records == 0:
        return "none"
    high_share = high_conf / n_records if n_records else 0
    if n_records >= 10 and high_share >= 0.65:
        return "strong_abstract_level_signal"
    if n_records >= 4 and high_share >= 0.4:
        return "moderate_abstract_level_signal"
    return "weak_or_sparse_abstract_level_signal"


def anchor_evidence_strength(n_anchor_records: int, n_records: int) -> str:
    if n_records == 0 or n_anchor_records == 0:
        return "no_specific_anchor_signal"
    share = n_anchor_records / n_records
    if n_anchor_records >= 10 and share >= 0.6:
        return "strong_specific_anchor_signal"
    if n_anchor_records >= 4:
        return "moderate_specific_anchor_signal"
    return "thin_specific_anchor_signal"


def representative_records(df: pd.DataFrame, limit: int = 8) -> str:
    if df.empty:
        return ""
    rank = {"high": 0, "medium": 1, "low": 2}
    tmp = df.copy()
    tmp["_rank"] = tmp["core_audit_confidence"].map(rank).fillna(9)
    tmp["_year_int"] = pd.to_numeric(tmp["year"], errors="coerce").fillna(9999)
    tmp = tmp.sort_values(["_rank", "_year_int", "primary_review_record_id"]).head(limit)
    reps = []
    for row in tmp.to_dict("records"):
        reps.append(f"{row.get('primary_review_record_id','')} ({row.get('year','')}): {row.get('title','')}")
    return " | ".join(reps)


def build_outputs() -> tuple[pd.DataFrame, pd.DataFrame]:
    core = pd.read_csv(INPUT_CSV, dtype=str).fillna("")
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    member_rows = []
    summary_rows = []

    for family in FAMILIES:
        family_id = str(family["family_id"])
        family_label = str(family["family_label"])
        matched_indices = []
        matched_terms: dict[int, list[str]] = {}
        anchor_indices = []
        anchor_terms: dict[int, list[str]] = {}
        for idx, raw in enumerate(core.to_dict("records")):
            row = {str(k): clean(v) for k, v in raw.items()}
            text = joined_text(row)
            matches = family_matches(text, family)
            anchors = family_anchor_matches(text, family)
            if matches:
                matched_indices.append(idx)
                matched_terms[idx] = matches
            if anchors:
                anchor_indices.append(idx)
                anchor_terms[idx] = anchors

        family_df = core.iloc[matched_indices].copy() if matched_indices else core.iloc[[]].copy()
        for idx in matched_indices:
            row = core.iloc[idx].to_dict()
            member_rows.append(
                {
                    "family_id": family_id,
                    "family_label": family_label,
                    "primary_review_record_id": clean(row.get("primary_review_record_id", "")),
                    "study_id": clean(row.get("study_id", "")),
                    "title": clean(row.get("title", "")),
                    "year": clean(row.get("year", "")),
                    "assistant_abstract_core_decision": clean(row.get("assistant_abstract_core_decision", "")),
                    "core_audit_confidence": clean(row.get("core_audit_confidence", "")),
                    "bpr_vdf_method_novelty_level": clean(row.get("bpr_vdf_method_novelty_level", "")),
                    "bpr_vdf_modification_type_audit": clean(row.get("bpr_vdf_modification_type_audit", "")),
                    "full_text_review_priority": clean(row.get("full_text_review_priority", "")),
                    "family_match_patterns": "; ".join(matched_terms[idx]),
                    "family_specific_anchor_patterns": "; ".join(anchor_terms.get(idx, [])),
                    "family_specific_anchor_match": "yes" if idx in set(anchor_indices) else "no",
                    "assistant_family_assignment_status": "ai_family_assignment_unverified",
                    "human_family_assignment_decision": "",
                    "human_family_assignment_reason": "",
                }
            )

        n_records = len(family_df)
        core_a = int(family_df["assistant_abstract_core_decision"].eq("include_core_A_original_method").sum()) if n_records else 0
        core_b = int(family_df["assistant_abstract_core_decision"].eq("include_core_B_method_evidence").sum()) if n_records else 0
        high_conf = int(family_df["core_audit_confidence"].eq("high").sum()) if n_records else 0
        medium_low = int(family_df["core_audit_confidence"].isin(["medium", "low"]).sum()) if n_records else 0
        n_anchor = len(set(anchor_indices))
        years = pd.to_numeric(family_df["year"], errors="coerce").dropna() if n_records else pd.Series(dtype=float)
        earliest = str(int(years.min())) if not years.empty else ""
        latest = str(int(years.max())) if not years.empty else ""
        duplicate_groups = int(
            family_df["primary_review_record_id"].astype(str).str.strip().ne("").sum()
        )

        summary_rows.append(
            {
                "family_id": family_id,
                "family_label": family_label,
                "n_ai_core_records_matched": n_records,
                "n_core_A_records": core_a,
                "n_core_B_records": core_b,
                "n_high_confidence_records": high_conf,
                "n_medium_low_confidence_records": medium_low,
                "n_specific_anchor_records": n_anchor,
                "specific_anchor_evidence_strength": anchor_evidence_strength(n_anchor, n_records),
                "earliest_year": earliest,
                "latest_year": latest,
                "coverage_status": coverage_status(n_records, high_conf, core_a),
                "evidence_strength": evidence_strength(n_records, high_conf, medium_low),
                "representative_records_for_full_text_check": representative_records(family_df),
                "saturation_interpretation_ai": saturation_interpretation(family_label, n_records, high_conf, medium_low),
                "family_full_text_question": str(family["full_text_question"]),
                "assistant_saturation_status": "ai_saturation_audit_unverified",
                "assistant_saturation_audited_by": "ai_screening_assistant",
                "assistant_saturation_model_or_tool": "codex",
                "assistant_saturation_audited_at": reviewed_at,
                "human_saturation_decision": "",
                "human_saturation_reason": "",
                "human_saturation_verified_by": "",
                "human_saturation_verified_at": "",
            }
        )

    return pd.DataFrame(summary_rows), pd.DataFrame(member_rows)


def saturation_interpretation(family_label: str, n_records: int, high_conf: int, medium_low: int) -> str:
    if n_records == 0:
        return f"No abstract-level AI core record currently maps to {family_label}; check seed recall and full-text snowballing."
    if n_records <= 3:
        return f"{family_label} is present but thinly represented; prioritize full-text confirmation and backward/forward citation checks."
    if medium_low > high_conf:
        return f"{family_label} is present, but many records need full-text confirmation before synthesis claims."
    return f"{family_label} appears covered at abstract level; full text should verify equations, parameters, and generalizability before synthesis."


def build_meta_summary(summary: pd.DataFrame, members: pd.DataFrame) -> pd.DataFrame:
    rows = [
        {"metric": "method_families_audited", "records": len(summary)},
        {"metric": "family_record_memberships", "records": len(members)},
        {"metric": "families_not_covered", "records": int(summary["coverage_status"].eq("not_covered_in_ai_core").sum())},
        {
            "metric": "families_thin_coverage",
            "records": int(summary["coverage_status"].eq("thin_coverage_needs_targeted_full_text_or_snowball_check").sum()),
        },
        {"metric": "final_human_verified_counts_generated", "records": 0},
    ]
    for col in ["coverage_status", "evidence_strength"]:
        for value, count in sorted(Counter(summary[col]).items()):
            rows.append({"metric": f"{col}:{value}", "records": count})
    return pd.DataFrame(rows)


def write_outputs(summary: pd.DataFrame, members: pd.DataFrame) -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    summary.to_csv(SUMMARY_CSV, index=False)
    members.to_csv(MEMBERS_CSV, index=False)
    meta = build_meta_summary(summary, members)
    with pd.ExcelWriter(WORKBOOK_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "BPR/VDF method-family saturation audit for abstract-level AI core corpus."},
                {"item": "status", "value": "ai_saturation_audit_unverified; no final included counts."},
                {"item": "families", "value": str(len(summary))},
                {"item": "family_record_memberships", "value": str(len(members))},
                {"item": "final_human_verified_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        meta.to_excel(writer, sheet_name="meta_summary", index=False)
        summary.to_excel(writer, sheet_name="family_saturation", index=False)
        members.to_excel(writer, sheet_name="family_members", index=False)
        for _, row in summary.iterrows():
            family_id = str(row["family_id"])
            part = members[members["family_id"].eq(family_id)]
            part.to_excel(writer, sheet_name=family_id[:31], index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    validate(summary, members)


def validate(summary: pd.DataFrame, members: pd.DataFrame) -> None:
    errors = []
    if len(summary) != len(FAMILIES):
        errors.append(f"family rows {len(summary)} != expected {len(FAMILIES)}")
    if summary["family_id"].duplicated().any():
        errors.append("duplicate family_id in saturation summary")
    if summary["assistant_saturation_status"].ne("ai_saturation_audit_unverified").any():
        errors.append("non-unverified saturation status found")
    for col in ["human_saturation_decision", "human_saturation_reason", "human_saturation_verified_by", "human_saturation_verified_at"]:
        if summary[col].astype(str).str.strip().any():
            errors.append(f"{col} is not blank")
    if len(members):
        if members["assistant_family_assignment_status"].ne("ai_family_assignment_unverified").any():
            errors.append("non-unverified family assignment status found")
        for col in ["human_family_assignment_decision", "human_family_assignment_reason"]:
            if members[col].astype(str).str.strip().any():
                errors.append(f"{col} is not blank")

    lines = [
        "# Method-Family Saturation Audit Validation",
        "",
        f"- Method families audited: {len(summary)}",
        f"- Family-record memberships: {len(members)}",
        f"- Families not covered: {int(summary['coverage_status'].eq('not_covered_in_ai_core').sum())}",
        f"- Families with thin coverage: {int(summary['coverage_status'].eq('thin_coverage_needs_targeted_full_text_or_snowball_check').sum())}",
        f"- Saturation workbook: `{WORKBOOK_XLSX.relative_to(PROJECT_ROOT)}`",
        f"- Saturation summary CSV: `{SUMMARY_CSV.relative_to(PROJECT_ROOT)}`",
        f"- Membership CSV: `{MEMBERS_CSV.relative_to(PROJECT_ROOT)}`",
        "- Full texts downloaded by this script: no",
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
                "- All planned BPR/VDF method families are audited.",
                "- Family assignments are AI-assisted and unverified.",
                "- Human verification fields remain blank.",
                "- Outputs support saturation checking without changing PRISMA counts.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("method-family saturation audit validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    summary, members = build_outputs()
    write_outputs(summary, members)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
