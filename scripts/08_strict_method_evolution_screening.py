#!/usr/bin/env python3
"""Strict BPR/VDF method-evolution title/abstract screening.

This pass narrows the broad AI first-pass candidates to records with explicit
BPR/VDF/link performance modelling relevance. It remains AI-assisted and
unverified; it does not create final PRISMA included counts.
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

MANUAL_REVIEW = PROCESSED / "title_abstract_ai_deep_review_prisma_v2.csv"
SUPP_REVIEW = PROCESSED / "supplementary_recovery_candidates.csv"
AI_DECISIONS = PROCESSED / "ai_screening_decisions_prisma_v2.csv"
STRICT_CSV = PROCESSED / "strict_bpr_vdf_method_evolution_screening_prisma_v2.csv"
STRICT_SUPP_CSV = PROCESSED / "strict_bpr_vdf_method_evolution_supplementary_prisma_v2.csv"
STRICT_LOG = LOGS / "strict_bpr_vdf_method_evolution_screening_log.csv"
STRICT_XLSX = PROCESSED / "strict_bpr_vdf_method_evolution_screening_prisma_v2.xlsx"
STRICT_SUMMARY = TABLES / "strict_bpr_vdf_method_evolution_summary.csv"
STRICT_VALIDATION = LOGS / "strict_bpr_vdf_method_evolution_validation.md"

STRICT_DECISIONS = {
    "strict_core_A_method_evolution",
    "strict_core_B_method_evidence",
    "structured_secondary",
    "contextual_background",
    "exclude_application_only",
    "exclude_out_of_scope",
    "full_text_needed",
}

BPR_METHOD_PATTERN = (
    r"(?:\bBPR\b.{0,35}\b(?:function|model|parameters?|curve|formula|latency|link performance)\b|"
    r"\b(?:function|model|parameters?|curve|formula|latency|link performance)\b.{0,35}\bBPR\b|"
    r"\bBureau of Public Roads?\b.{0,60}\b(?:function|model|curve|formula|volume[- ]delay|congestion function|travel time equations?)\b)"
)
METHOD_OBJECT_PATTERN = (
    rf"(?:{BPR_METHOD_PATTERN}|volume[- ]delay|VDF|link performance|travel time function|"
    r"delay function|congestion function)"
)


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return re.sub(r"\s+", " ", text)


def text(row: dict[str, str]) -> str:
    return " ".join(clean(row.get(k, "")) for k in ["title", "abstract", "keywords", "venue", "document_type"])


def title_doc_text(row: dict[str, str]) -> str:
    return " ".join(clean(row.get(k, "")) for k in ["title", "document_type", "venue"])


def title_abstract_text(row: dict[str, str]) -> str:
    return " ".join(clean(row.get(k, "")) for k in ["title", "abstract"])


def has(s: str, pattern: str) -> bool:
    return bool(re.search(pattern, s, re.I))


def terms(s: str, patterns: list[str], limit: int = 4) -> str:
    found = []
    for pattern in patterns:
        match = re.search(pattern, s, re.I)
        if match:
            term = clean(match.group(0))
            if term and term.lower() not in {x.lower() for x in found}:
                found.append(term[:140])
        if len(found) >= limit:
            break
    return "; ".join(found)


def explicit_bpr_vdf_signal(s: str) -> bool:
    return has(
        s,
        BPR_METHOD_PATTERN + r"|\bvolume[- ]delay function(s)?\b|\bVDF(s)?\b|"
        r"\blink performance function(s)?\b|\blink travel time function(s)?\b|"
        r"\broad impedance function(s)?\b|\btraffic impedance function(s)?\b",
    )


def road_method_context(s: str) -> bool:
    return has(
        s,
        r"traffic|road|roadway|highway|freeway|expressway|arterial|intersection|signal|vehicle|truck|HGV|"
        r"capacity|congestion|traffic assignment|user equilibrium|route choice|link flow|"
        r"volume[/ -]?capacity|v/c|road network|transportation network|transport network",
    )


def nonroad_collision(s: str) -> bool:
    if has(s, r"stormwater|bioretention|green infrastructure|soil permeability|runoff"):
        return True
    return has(
        s,
        r"protein|rhodopsin|bacteria|membrane|gene expression|post[- ]quantum|password|lattice|"
        r"satellite|GEO/LEO|optical network|WDM|wavelength|packet|internet|wireless sensor|"
        r"aircraft|airline|maritime|railway|automated guided vehicle|\bAGV\b|solar cell|bamboo|superconductor",
    ) and not road_method_context(s)


def public_transport_only(s: str) -> bool:
    if has(s, r"rail|railway|metro|subway|passenger walking|station operational efficiency|high-speed railway"):
        metro_city = has(s, r"Metro Manila|metro cit(y|ies)")
        if metro_city and has(s, r"road|traffic flow|volume[- ]delay|BPR|VDF"):
            return False
        return not has(s, r"road traffic|road network|highway|freeway|arterial|roadway|traffic flow")
    return has(s, r"public transport|transit assignment|schedule[- ]based transit|bus rapid transit|\bBRT\b") and not has(
        s, r"road traffic|road network|highway|freeway|arterial|roadway|volume[- ]delay|link performance function"
    )


def method_structure_signal(s: str) -> bool:
    return has(
        s,
        r"modif\w*|improv\w*|new|novel|propos\w*|develop\w*|deriv\w*|formulat\w*|extend\w*|"
        r"piecewise|functional form|delay function|travel time equation|speed[- ]flow|fundamental diagram|"
        r"conical|Akcelik|Akçelik|Davidson|Spiess|stochastic capacity|oversaturation|signal[- ]aware|weather[- ]adjusted",
    )


def core_a_structure_signal(s: str) -> bool:
    return has(
        s,
        rf"modif\w*.{{0,70}}{METHOD_OBJECT_PATTERN}|"
        rf"{METHOD_OBJECT_PATTERN}.{{0,70}}modif\w*|"
        rf"improv\w*.{{0,70}}{METHOD_OBJECT_PATTERN}|"
        rf"{METHOD_OBJECT_PATTERN}.{{0,70}}improv\w*|"
        rf"extend\w*.{{0,70}}{METHOD_OBJECT_PATTERN}|"
        rf"{METHOD_OBJECT_PATTERN}.{{0,70}}extend\w*|"
        r"(new|novel|develop\w*|propos\w*|deriv\w*|formulat\w*).{0,80}(volume[- ]delay function|VDF|link performance function|travel time function|delay function)|"
        r"(volume[- ]delay function|VDF|link performance function|travel time function|delay function).{0,80}(new|novel|develop\w*|propos\w*|deriv\w*|formulat\w*)|"
        rf"{METHOD_OBJECT_PATTERN}.{{0,90}}(fundamental diagram|density[- ]based|HGV|truck|heavy vehicle|weather|rainfall|flood|signal|intersection|oversaturation|stochastic capacity|uncertainty)|"
        rf"(fundamental diagram|density[- ]based|HGV|truck|heavy vehicle|weather|rainfall|flood|signal|intersection|oversaturation|stochastic capacity|uncertainty).{{0,90}}{METHOD_OBJECT_PATTERN}|"
        r"(term|variable|factor).{0,80}(heavy vehicle|truck|HGV|weather|rainfall|flood|capacity).{0,100}(Akcelik|Akçelik|volume[- ]delay|travel time equation)|"
        r"(Akcelik|Akçelik|volume[- ]delay|travel time equation).{0,100}(term|variable|factor).{0,80}(heavy vehicle|truck|HGV|weather|rainfall|flood|capacity)",
    )


def core_b_evidence_signal(s: str) -> bool:
    return has(
        s,
        rf"calibrat\w*.{{0,70}}{METHOD_OBJECT_PATTERN}|"
        rf"{METHOD_OBJECT_PATTERN}.{{0,70}}calibrat\w*|"
        rf"validat\w*.{{0,70}}{METHOD_OBJECT_PATTERN}|"
        rf"{METHOD_OBJECT_PATTERN}.{{0,70}}validat\w*|"
        r"compar\w*.{0,90}(volume[- ]delay|VDF|link performance|conical|Akcelik|Davidson|Spiess)|"
        r"(volume[- ]delay|VDF|link performance|conical|Akcelik|Davidson|Spiess).{0,90}compar\w*|"
        rf"transferab\w*.{{0,90}}{METHOD_OBJECT_PATTERN}|"
        rf"(uncertainty|sensitivity|parameter validity|parameter uncertainty).{{0,90}}{METHOD_OBJECT_PATTERN}|"
        r"estimat\w*.{0,70}link performance function|link performance function.{0,70}estimat\w*",
    )


def uses_bpr_without_method_change(s: str) -> bool:
    return has(s, r"\b(use|uses|used|using|adopt\w*|exploit\w*|based on|employ\w*)\b.{0,60}(BPR|Bureau of Public Roads|volume[- ]delay|VDF)") and not (
        core_a_structure_signal(s) or core_b_evidence_signal(s)
    )


def method_evidence_signal(s: str) -> bool:
    return has(
        s,
        r"calibrat\w*|estimat\w*|validat\w*|compar\w*|benchmark\w*|transferab\w*|uncertainty|"
        r"sensitivity|parameter validity|parameter uncertainty|field data|observed data|empirical",
    )


def application_only_signal(s: str) -> bool:
    return has(
        s,
        r"traffic assignment problem|user equilibrium|system optimum|network design|routing|route guidance|"
        r"evacuation|pricing|toll|optimization model|bi[- ]level|genetic algorithm|charging load|shared mobility|"
        r"emergency material|injured people transportation|fresh produce|spatial price equilibrium|commodity|scheduling|"
        r"charging station|charging load|power distribution|community open-up|residential community|road traffic detection|object detection|YOLO",
    ) and not has(
        s,
        r"modif\w*.{0,50}(BPR|volume[- ]delay|VDF|link performance)|"
        r"(BPR|volume[- ]delay|VDF|link performance).{0,50}modif\w*|"
        r"calibrat\w*.{0,50}(BPR|volume[- ]delay|VDF|link performance)|"
        r"(BPR|volume[- ]delay|VDF|link performance).{0,50}calibrat\w*|"
        r"new.{0,50}(BPR|volume[- ]delay|VDF|link performance|travel time function)",
    )


def application_topic_without_function_method(s: str) -> bool:
    if core_a_structure_signal(s) or core_b_evidence_signal(s):
        return False
    return has(
        s,
        r"electric vehicle charging|charging station|charging load|power distribution|fresh produce|commodity|spatial price equilibrium|"
        r"shared mobility|post-lockdown|Covid|emergency material|injured people transportation|residential community|community open-up|"
        r"satellite image analysis|road traffic detection|YOLO|object detection|freight distribution system|green infrastructure|"
        r"bioretention|stormwater|quality assurance|roughometer|roughness indicator|skid resistance|roadside maintenance",
    )


def title_primary_application_without_function_method(row: dict[str, str]) -> bool:
    title = clean(row.get("title", ""))
    ta = title_abstract_text(row)
    if not has(
        title,
        r"electric vehicle charging|charging station|charging load|power distribution|fresh produce|commodity|spatial price equilibrium|"
        r"shared mobility|post-lockdown|Covid|road traffic detection|YOLO|satellite image analysis|green infrastructure|"
        r"bioretention|stormwater|roughometer|roughness indicator|skid resistance|roadside maintenance|quality assurance",
    ):
        return False
    return not (core_a_structure_signal(ta) or core_b_evidence_signal(ta))


def title_primary_structured_secondary(row: dict[str, str]) -> bool:
    title = clean(row.get("title", ""))
    s = text(row)
    return has(title, r"satellite image analysis|road traffic detection|YOLO|object detection") and has(
        s, r"calibrat\w*.{0,60}volume[- ]delay|volume[- ]delay.{0,60}calibrat\w*"
    )


def title_primary_application_always(row: dict[str, str]) -> bool:
    title = clean(row.get("title", ""))
    return has(
        title,
        r"electric vehicle charging|charging station|charging load|power distribution|shared mobility|post-lockdown|Covid|"
        r"fresh produce|commodity|spatial price equilibrium|green infrastructure|bioretention|stormwater",
    )


def contextual_signal(row: dict[str, str]) -> bool:
    scoped = title_doc_text(row)
    return has(scoped, r"\breview\b|\bsurvey\b|\bmanual\b|\bhandbook\b|\bHighway Capacity Manual\b|\bHCM\b|\bhistorical\b|\borigin\b|\bstandard(s)?\b")


def local_calibration_only(s: str) -> bool:
    return has(s, r"case study|local|city|corridor|urban road|freeway segment|field data|GPS data") and has(s, r"calibrat\w*|estimat\w*|validat\w*")


def contribution_type(s: str, decision: str) -> str:
    checks = [
        ("modified_bpr_function", r"modif\w*.{0,50}BPR|BPR.{0,50}modif\w*|improv\w*.{0,50}BPR|BPR.{0,50}improv\w*"),
        ("new_volume_delay_or_link_performance_function", r"new.{0,50}(volume[- ]delay|link performance|travel time function)|develop\w*.{0,50}(volume[- ]delay|link performance|travel time function)|propos\w*.{0,50}(volume[- ]delay|link performance|travel time function)"),
        ("capacity_voc_or_vc_treatment", r"capacity|volume[/ -]?capacity|v/c|VOC|volume-to-capacity|road capacity"),
        ("parameter_calibration_or_validation", r"calibrat\w*|parameter\w*|estimat\w*|validat\w*"),
        ("vdf_family_comparison", r"compar\w*.{0,70}(BPR|VDF|volume[- ]delay|conical|Akcelik|Davidson)|conical|Akcelik|Akçelik|Davidson|Spiess"),
        ("fd_density_based", r"fundamental diagram|density[- ]based|macroscopic fundamental diagram|\bMFD\b"),
        ("hgv_truck_multiclass_adjustment", r"HGV|truck|heavy vehicle|multi[- ]class|heterogeneous traffic"),
        ("stochastic_reliability_uncertainty", r"stochastic capacity|reliability|uncertainty|sensitivity|probabilistic"),
        ("signal_intersection_or_oversaturation", r"signal|intersection|oversaturation|interrupted flow|arterial"),
        ("weather_environment_adjustment", r"weather|rain|rainfall|flood|flooding|work zone|incident"),
        ("road_impedance_link_performance", r"road impedance|traffic impedance|link performance"),
    ]
    for label, pattern in checks:
        if has(s, pattern):
            return label
    if decision.startswith("strict_core"):
        return "method_contribution_uncategorised"
    if decision == "structured_secondary":
        return "local_structured_evidence"
    if decision.startswith("exclude"):
        return "none"
    return "unclear"


def strict_decision(row: dict[str, str]) -> str:
    s = text(row)
    ta = title_abstract_text(row)
    if not clean(row.get("title", "")) or (not clean(row.get("abstract", "")) and not clean(row.get("keywords", ""))):
        return "full_text_needed"
    if nonroad_collision(s):
        return "exclude_out_of_scope"
    if public_transport_only(s):
        return "exclude_out_of_scope"
    if contextual_signal(row):
        return "contextual_background"
    if title_primary_structured_secondary(row):
        return "structured_secondary"
    if title_primary_application_always(row):
        return "exclude_application_only" if not nonroad_collision(s) else "exclude_out_of_scope"
    if title_primary_application_without_function_method(row):
        return "exclude_application_only"
    if not explicit_bpr_vdf_signal(s):
        if has(ta, r"\blink travel time function(s)?\b|\btravel time function(s)?\b") and road_method_context(s) and method_structure_signal(ta):
            return "full_text_needed"
        return "exclude_out_of_scope"
    if not road_method_context(s):
        return "full_text_needed"
    if not explicit_bpr_vdf_signal(ta) and not has(ta, r"volume[- ]delay|link performance|road impedance|traffic impedance"):
        if not has(s, r"BPR function|BPR model|volume[- ]delay function|link performance function|road impedance function"):
            return "full_text_needed"
    if application_topic_without_function_method(s) or uses_bpr_without_method_change(s) or application_only_signal(s):
        return "exclude_application_only"
    if core_a_structure_signal(s):
        return "strict_core_A_method_evolution"
    if core_b_evidence_signal(s):
        if local_calibration_only(s) and not has(s, r"compar\w*|transferab\w*|uncertainty|sensitivity|benchmark|multiple function"):
            return "structured_secondary"
        return "strict_core_B_method_evidence"
    if method_evidence_signal(s):
        return "full_text_needed"
    return "full_text_needed"


def evidence(s: str, decision: str) -> str:
    patterns = [
        r"BPR function(s)?",
        r"BPR model(s)?",
        r"BPR parameter(s)?",
        r"BPR latency function",
        r"Bureau of Public Roads?",
        r"volume[- ]delay function(s)?",
        r"link performance function(s)?",
        r"road impedance function(s)?",
        r"traffic impedance function(s)?",
        r"modified",
        r"improved",
        r"calibrat\w*",
        r"validat\w*",
        r"compar\w*",
        r"fundamental diagram",
        r"conical|Akcelik|Akçelik|Davidson|Spiess",
        r"stochastic capacity|uncertainty|reliability",
        r"HGV|truck|heavy vehicle",
        r"signal|intersection|oversaturation",
        r"satellite|optical network|protein|rhodopsin|post[- ]quantum",
        r"traffic assignment|routing|network design|optimization",
    ]
    found = terms(s, patterns)
    if found:
        return found
    return decision


def confidence(row: dict[str, str], decision: str) -> str:
    s = text(row)
    if decision in {"full_text_needed"}:
        return "low"
    if nonroad_collision(s) or contextual_signal(row):
        return "high"
    if decision == "strict_core_A_method_evolution" and explicit_bpr_vdf_signal(s) and core_a_structure_signal(s):
        return "high"
    if decision == "strict_core_B_method_evidence" and explicit_bpr_vdf_signal(s) and core_b_evidence_signal(s):
        return "high"
    if decision in {"exclude_application_only", "exclude_out_of_scope"} and not explicit_bpr_vdf_signal(s):
        return "high"
    return "medium"


def reason(decision: str, evidence_terms: str) -> str:
    reasons = {
        "strict_core_A_method_evolution": "Strict core A: title/abstract indicates a new or modified BPR/VDF/link performance function or model structure.",
        "strict_core_B_method_evidence": "Strict core B: title/abstract indicates method-relevant calibration, validation, comparison, uncertainty, or transferability evidence.",
        "structured_secondary": "Structured secondary: title/abstract indicates useful local calibration/validation evidence but no clear generalisable method contribution.",
        "contextual_background": "Contextual: title/abstract indicates review, manual, standard, historical, or background source.",
        "exclude_application_only": "Exclude application-only: BPR/VDF appears to be used as assignment/routing/planning input without method contribution.",
        "exclude_out_of_scope": "Exclude out of scope: no road BPR/VDF/link performance modelling contribution is evident from title/abstract.",
        "full_text_needed": "Full text needed: metadata is ambiguous for strict BPR/VDF method-evolution screening.",
    }
    return f"{reasons[decision]} Evidence: {evidence_terms}."


def process(df: pd.DataFrame, pool: str) -> pd.DataFrame:
    rows = []
    screened_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    for raw in df.fillna("").to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        if pool == "supplementary":
            row["review_record_id"] = clean(row.get("raw_record_id", row.get("review_record_id", "")))
        s = text(row)
        decision = strict_decision(row)
        ev = evidence(s, decision)
        row.update(
            {
                "strict_screening_pool": pool,
                "strict_method_evolution_decision": decision,
                "strict_method_evolution_scope": "strict_core" if decision.startswith("strict_core") else decision,
                "strict_bpr_modification_or_improvement": "yes" if decision == "strict_core_A_method_evolution" else ("method_evidence" if decision == "strict_core_B_method_evidence" else "no"),
                "strict_method_contribution_type": contribution_type(s, decision),
                "strict_confidence": confidence(row, decision),
                "strict_needs_full_text": "yes" if decision in {"strict_core_A_method_evolution", "strict_core_B_method_evidence", "structured_secondary", "contextual_background", "full_text_needed"} else "no",
                "strict_evidence_terms": ev,
                "strict_reason": reason(decision, ev),
                "strict_decision_status": "assistant_strict_screening_unverified",
                "strict_screened_by": "ai_screening_assistant",
                "strict_ai_model_or_tool": "codex",
                "strict_screened_at": screened_at,
                "human_verified_strict_decision": "",
                "human_verified_strict_reason": "",
                "human_verified_by": "",
                "human_verified_at": "",
                "human_override_notes": "",
            }
        )
        rows.append(row)
    return pd.DataFrame(rows)


def write_outputs(manual: pd.DataFrame, supp: pd.DataFrame) -> None:
    combined = pd.concat([manual, supp], ignore_index=True, sort=False).fillna("")
    manual.to_csv(STRICT_CSV, index=False)
    supp.to_csv(STRICT_SUPP_CSV, index=False)
    log_cols = [
        "review_record_id",
        "strict_screening_pool",
        "title",
        "year",
        "strict_method_evolution_decision",
        "strict_bpr_modification_or_improvement",
        "strict_method_contribution_type",
        "strict_confidence",
        "strict_needs_full_text",
        "strict_evidence_terms",
        "strict_reason",
        "strict_decision_status",
        "ai_recommended_decision",
        "ai_final_recommendation_scope",
        "suggested_screening_label",
    ]
    for col in log_cols:
        if col not in combined.columns:
            combined[col] = ""
    combined[log_cols].to_csv(STRICT_LOG, index=False)
    rows = []
    for pool, group in combined.groupby("strict_screening_pool"):
        rows.append({"metric": f"{pool}_records", "records": len(group)})
        for col in ["strict_method_evolution_decision", "strict_method_contribution_type", "strict_confidence", "strict_needs_full_text"]:
            for value, count in sorted(Counter(group[col]).items()):
                rows.append({"metric": f"{pool}_{col}:{value}", "records": count})
    pd.DataFrame(rows).to_csv(STRICT_SUMMARY, index=False)
    with pd.ExcelWriter(STRICT_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "Strict BPR/VDF method-evolution title/abstract screening."},
                {"item": "status", "value": "assistant_strict_screening_unverified; not final PRISMA included counts."},
                {"item": "manual_records", "value": str(len(manual))},
                {"item": "supplementary_records", "value": str(len(supp))},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        pd.read_csv(STRICT_SUMMARY, dtype=str).to_excel(writer, sheet_name="summary", index=False)
        manual.to_excel(writer, sheet_name="manual_strict_screening", index=False)
        supp.to_excel(writer, sheet_name="supplementary_strict", index=False)
        combined[log_cols].to_excel(writer, sheet_name="strict_decision_log", index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions


def validate(manual: pd.DataFrame, supp: pd.DataFrame) -> None:
    errors = []
    if len(manual) != 1362:
        errors.append(f"manual strict rows {len(manual)} != 1362")
    if len(supp) != 86:
        errors.append(f"supplementary strict rows {len(supp)} != 86")
    for name, df in [("manual", manual), ("supplementary", supp)]:
        if not set(df["strict_method_evolution_decision"]).issubset(STRICT_DECISIONS):
            errors.append(f"{name} has invalid strict decisions")
        if (df["strict_evidence_terms"].astype(str).str.strip() == "").any():
            errors.append(f"{name} has blank strict evidence")
        if (df["strict_decision_status"] != "assistant_strict_screening_unverified").any():
            errors.append(f"{name} has non-unverified strict status")
        if df["human_verified_strict_decision"].astype(str).str.strip().any():
            errors.append(f"{name} has nonblank human verified strict decision")
    manual_core = int(manual["strict_method_evolution_decision"].isin(["strict_core_A_method_evolution", "strict_core_B_method_evidence"]).sum())
    supp_core = int(supp["strict_method_evolution_decision"].isin(["strict_core_A_method_evolution", "strict_core_B_method_evidence"]).sum())
    lines = [
        "# Strict BPR/VDF Method-Evolution Screening Validation",
        "",
        f"- Manual records screened: {len(manual)}",
        f"- Supplementary records screened: {len(supp)}",
        f"- Manual strict core candidates: {manual_core}",
        f"- Supplementary strict core candidates: {supp_core}",
        f"- Workbook: `{STRICT_XLSX.relative_to(PROJECT_ROOT)}`",
        "- Final included counts generated: no",
        "",
    ]
    if errors:
        lines.append("## FAIL")
        lines.extend(f"- {error}" for error in errors)
    else:
        lines.append("## PASS")
        lines.extend(
            [
                "- All 1,362 manual records have strict method-evolution decisions.",
                "- All 86 supplementary records have strict method-evolution decisions.",
                "- Strict decisions remain assistant-unverified and do not create final PRISMA included counts.",
                "- Every record has evidence terms and reason text.",
            ]
        )
    STRICT_VALIDATION.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("strict method-evolution validation failed: " + "; ".join(errors))


def run() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    manual = pd.read_csv(MANUAL_REVIEW, dtype=str).fillna("")
    supp = pd.read_csv(SUPP_REVIEW, dtype=str).fillna("")
    decisions = pd.read_csv(AI_DECISIONS, dtype=str).fillna("")
    supp = supp.copy()
    supp["review_record_id"] = supp["raw_record_id"]
    supp_decisions = decisions[decisions["review_record_id"].str.startswith("SUPP", na=False)]
    supp = supp.merge(supp_decisions, on="review_record_id", how="left", suffixes=("", "_decision")).fillna("")
    manual_strict = process(manual, "manual")
    supp_strict = process(supp, "supplementary")
    write_outputs(manual_strict, supp_strict)
    validate(manual_strict, supp_strict)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
