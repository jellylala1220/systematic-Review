#!/usr/bin/env python3
"""Prepare PRISMA v2 AI-assisted title/abstract screening workflow.

This script does not search databases, retrieve full texts, or create final
included counts. It creates first-pass AI recommendations and verification
queues for transparent human review.
"""

from __future__ import annotations

import argparse
import hashlib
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

SCREENING_SOURCE = PROCESSED / "screening_worklist_manual.csv"
SUPPLEMENTARY_SOURCE = PROCESSED / "supplementary_recovery_candidates.csv"
SEED_AUDIT_SOURCE = LOGS / "seed_recall_audit.csv"

MASTER_OUT = PROCESSED / "master_title_abstract_screening_prisma_v2.csv"
AI_DECISIONS_OUT = PROCESSED / "ai_screening_decisions_prisma_v2.csv"
FINAL_DECISIONS_OUT = PROCESSED / "final_title_abstract_decisions_prisma_v2.csv"
HUMAN_QUEUE_OUT = PROCESSED / "human_verification_queue_prisma_v2.csv"
PRIORITY_SUMMARY_OUT = TABLES / "screening_priority_summary.csv"
FALSE_POSITIVE_AUDIT_OUT = LOGS / "likely_false_positive_audit.csv"
SEED_AUDIT_UPDATED_OUT = LOGS / "seed_recall_audit_updated.csv"
VALIDATION_OUT = LOGS / "ai_screening_workflow_validation.md"

ALLOWED_DECISIONS = {
    "include_core_A_original_method",
    "include_core_B_method_evidence",
    "structured_secondary",
    "contextual_background",
    "exclude_application_only",
    "exclude_out_of_scope",
    "maybe_full_text_required",
}
ALLOWED_CONFIDENCE = {"high", "medium", "low"}
ALLOWED_STATUS = {"ai_first_pass_unverified", "human_verified", "human_overridden"}
ALLOWED_AUDIT_FLAGS = {
    "",
    "standalone_bpr_collision",
    "brp_typo",
    "unbound_travel_time_function",
    "metadata_insufficient",
    "possible_application_only_false_positive",
    "possible_core_false_negative",
    "seed_paper",
    "supplementary_recovery_candidate",
    "non_road_acronym_collision",
}
PRIORITY_ORDER = {
    "P1_high_priority_core_candidate": 1,
    "P2_likely_core_but_check_scope": 2,
    "P3_likely_secondary_or_contextual": 3,
    "P4_likely_exclusion": 4,
    "P5_manual_check_required": 5,
}
P5_AUDIT_FLAGS = {
    "standalone_bpr_collision",
    "brp_typo",
    "unbound_travel_time_function",
    "metadata_insufficient",
    "non_road_acronym_collision",
}


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return re.sub(r"\s+", " ", text)


def combined_text(row: dict[str, str]) -> str:
    return " ".join(
        clean(row.get(field, ""))
        for field in ["title", "abstract", "keywords", "venue", "document_type", "database", "query_no"]
    )


def metadata_insufficient(row: dict[str, str]) -> bool:
    return not clean(row.get("title", "")) or (
        not clean(row.get("abstract", "")) and not clean(row.get("keywords", ""))
    )


def has_pattern(text: str, pattern: str) -> bool:
    return bool(re.search(pattern, text, flags=re.I))


def first_matches(text: str, patterns: list[str], limit: int = 3) -> list[str]:
    matches: list[str] = []
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.I)
        if match:
            term = clean(match.group(0))
            if term and term.lower() not in {m.lower() for m in matches}:
                matches.append(term[:140])
        if len(matches) >= limit:
            break
    return matches


def deterministic_sample(record_id: str, percent: int = 15) -> bool:
    digest = hashlib.sha1(record_id.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % 100 < percent


def explicit_method_patterns() -> list[str]:
    return [
        r"\bBPR function(s)?\b",
        r"\bBPR model(s)?\b",
        r"\bBPR parameter(s)?\b",
        r"\bBPR formula\b",
        r"\bBureau of Public Roads\b",
        r"\bvolume[- ]delay function(s)?\b",
        r"\blink performance function(s)?\b",
        r"\broad impedance function(s)?\b",
        r"\btraffic impedance function(s)?\b",
        r"\bstochastic capacity\b",
        r"\bfundamental diagram(s)?\b",
        r"\bconical\b",
        r"\bakcelik\b|\bakçelik\b",
        r"\bdavidson\b",
        r"\bspiess\b",
        r"\b(HGV|truck|heavy vehicle|heavy vehicles).{0,40}\b(VDF|BPR|volume[- ]delay)\b",
        r"\b(VDF|BPR|volume[- ]delay).{0,40}\b(HGV|truck|heavy vehicle|heavy vehicles)\b",
        r"\bcalibrat\w*.{0,50}\b(VDF|BPR|volume[- ]delay|link performance)\b",
        r"\b(VDF|BPR|volume[- ]delay|link performance).{0,50}\bcalibrat\w*\b",
    ]


def contribution_patterns() -> list[str]:
    return [
        r"\bpropos\w*\b",
        r"\bdevelop\w*\b",
        r"\bderiv\w*\b",
        r"\bformulat\w*\b",
        r"\bmodif\w*\b",
        r"\bimprov\w*\b",
        r"\brevis\w*\b",
        r"\bextend\w*\b|\bextension\b",
        r"\bnew\b|\bnovel\b",
        r"\bframework\b|\bmethodology\b",
    ]


def method_evidence_patterns() -> list[str]:
    return [
        r"\bcalibrat\w*\b",
        r"\bestimat\w*\b",
        r"\bvalidat\w*\b",
        r"\bcompar\w*\b",
        r"\btransferab\w*\b",
        r"\buncertainty\b",
        r"\bsensitivity\b",
        r"\bparameter[- ]validity\b",
        r"\bbenchmark\w*\b",
        r"\bmultiple function(s)?\b",
    ]


def generic_prediction_patterns() -> list[str]:
    return [
        r"\bETA\b",
        r"\barrival time\b",
        r"\btravel time prediction\b",
        r"\btravel time forecasting\b",
        r"\bforecasting\b",
        r"\bLSTM\b|\bGRU\b|\btransformer\b",
        r"\bmachine learning\b|\bdeep learning\b",
    ]


def non_road_domain_patterns() -> list[str]:
    return [
        r"\bprotein\b",
        r"\brhodopsin\b",
        r"\bbacteria\b|\bEscherichia\b|\bmembrane\b|\bgene expression\b",
        r"\brail\b|\brailway\b|\baviation\b|\bmaritime\b",
        r"\bAGV\b|\bautomated guided vehicle\b",
        r"\bairline\b|\baircraft\b",
    ]


def road_context(text: str) -> bool:
    return has_pattern(
        text,
        r"traffic|road|roadway|highway|freeway|expressway|arterial|vehicle|truck|HGV|"
        r"assignment|transportation network|road network|route choice|link travel time|"
        r"volume[- ]delay|link performance|road impedance|traffic impedance|Bureau of Public Roads",
    )


def contextual_source(text: str) -> bool:
    return has_pattern(
        text,
        r"\breview\b|\bsurvey\b|\bmanual\b|\bhandbook\b|\bguideline\b|\bstandard\b|"
        r"\bHighway Capacity Manual\b|\bHCM\b|\bhistorical\b|\borigin\b|\boverview\b",
    )


def local_only_signal(text: str) -> bool:
    return has_pattern(
        text,
        r"\bcase study\b|\blocal\b|\bcity\b|\bcorridor\b|\burban road(s)? in\b|"
        r"\bfreeway segment\b|\bfield data from\b",
    )


def general_method_signal(text: str) -> bool:
    return has_pattern(
        text,
        r"compar\w*|transferab\w*|uncertainty|sensitivity|parameter[- ]validity|"
        r"multiple function(s)?|framework|methodology|benchmark|theoretical",
    )


def application_only_signal(text: str) -> bool:
    return has_pattern(
        text,
        r"traffic assignment|user equilibrium|route choice|routing|network design|planning|"
        r"bi[- ]level optimization|system optimal|toll|pricing|evacuation",
    )


def explicit_method_signal(text: str) -> bool:
    return bool(first_matches(text, explicit_method_patterns(), limit=1))


def determine_preliminary_audit_flag(row: dict[str, str], source_pool: str) -> str:
    text = combined_text(row)
    bpr_scope = clean(row.get("bpr_scope_flag", ""))
    ttf_scope = clean(row.get("travel_time_function_scope_flag", ""))
    if metadata_insufficient(row):
        return "metadata_insufficient"
    if has_pattern(text, r"\bBRP\b"):
        return "brp_typo"
    if (
        bpr_scope == "ambiguous_standalone_bpr_not_core_eligible_without_manual_confirmation"
        and has_pattern(text, "|".join(non_road_domain_patterns()))
    ):
        return "non_road_acronym_collision"
    if bpr_scope == "ambiguous_standalone_bpr_not_core_eligible_without_manual_confirmation":
        return "standalone_bpr_collision"
    if ttf_scope == "unbound_generic_not_core_eligible":
        return "unbound_travel_time_function"
    if source_pool == "supplementary_recovery":
        return "supplementary_recovery_candidate"
    return ""


def recommend_decision(row: dict[str, str], source_pool: str) -> str:
    text = combined_text(row)
    suggested = clean(row.get("suggested_screening_label", ""))
    preliminary_flag = determine_preliminary_audit_flag(row, source_pool)
    if preliminary_flag == "metadata_insufficient":
        return "maybe_full_text_required"
    if preliminary_flag in {"non_road_acronym_collision"}:
        return "exclude_out_of_scope"
    if preliminary_flag in {"brp_typo", "standalone_bpr_collision"} and not road_context(text):
        return "maybe_full_text_required"
    if preliminary_flag == "unbound_travel_time_function":
        if first_matches(text, generic_prediction_patterns(), limit=1):
            return "exclude_out_of_scope"
        return "maybe_full_text_required"
    if first_matches(text, non_road_domain_patterns(), limit=1) and not road_context(text):
        return "exclude_out_of_scope"
    if contextual_source(text) and suggested == "contextual_background":
        return "contextual_background"

    has_explicit_method = explicit_method_signal(text)
    has_contribution = bool(first_matches(text, contribution_patterns(), limit=1))
    has_method_evidence = bool(first_matches(text, method_evidence_patterns(), limit=1))

    if has_explicit_method and has_contribution:
        return "include_core_A_original_method"
    if has_explicit_method and has_method_evidence:
        if local_only_signal(text) and not general_method_signal(text):
            return "structured_secondary"
        return "include_core_B_method_evidence"
    if suggested in {"include_core_A_original_method", "include_core_B_method_evidence"}:
        if road_context(text) and (has_contribution or has_method_evidence or has_explicit_method):
            return suggested
        if application_only_signal(text):
            return "exclude_application_only"
        return "maybe_full_text_required"
    if suggested == "structured_secondary":
        return "structured_secondary"
    if suggested == "contextual_background":
        return "contextual_background"
    if suggested == "exclude_application_only":
        return "exclude_application_only"
    if suggested == "exclude_out_of_scope":
        return "exclude_out_of_scope"
    return "maybe_full_text_required"


def determine_audit_flag(row: dict[str, str], source_pool: str, seed_ids: set[str], ai_decision: str) -> str:
    preliminary = determine_preliminary_audit_flag(row, source_pool)
    if preliminary:
        return preliminary
    record_id = clean(row.get("review_record_id", "")) or clean(row.get("raw_record_id", ""))
    suggested = clean(row.get("suggested_screening_label", ""))
    if record_id in seed_ids:
        return "seed_paper"
    if suggested in {"exclude_application_only", "exclude_out_of_scope"} and ai_decision in {
        "include_core_A_original_method",
        "include_core_B_method_evidence",
        "structured_secondary",
    }:
        return "possible_core_false_negative"
    if suggested in {"include_core_A_original_method", "include_core_B_method_evidence"} and ai_decision == "exclude_application_only":
        return "possible_application_only_false_positive"
    return ""


def determine_priority(row: dict[str, str], ai_decision: str, audit_flag: str) -> str:
    text = combined_text(row)
    suggested = clean(row.get("suggested_screening_label", ""))
    if audit_flag in P5_AUDIT_FLAGS:
        return "P5_manual_check_required"
    if explicit_method_signal(text):
        return "P1_high_priority_core_candidate"
    if ai_decision in {"include_core_A_original_method", "include_core_B_method_evidence"} or suggested in {
        "include_core_A_original_method",
        "include_core_B_method_evidence",
    }:
        return "P2_likely_core_but_check_scope"
    if ai_decision in {"structured_secondary", "contextual_background"} or suggested in {
        "structured_secondary",
        "contextual_background",
    }:
        return "P3_likely_secondary_or_contextual"
    if ai_decision in {"exclude_application_only", "exclude_out_of_scope"}:
        return "P4_likely_exclusion"
    return "P5_manual_check_required"


def needs_full_text(row: dict[str, str], ai_decision: str) -> str:
    text = combined_text(row)
    if ai_decision in {
        "include_core_A_original_method",
        "include_core_B_method_evidence",
        "structured_secondary",
        "maybe_full_text_required",
    }:
        return "yes"
    if ai_decision == "contextual_background":
        if has_pattern(text, r"BPR|Bureau of Public Roads|HCM|Highway Capacity Manual|manual|standard|review|survey|origin|historical"):
            return "yes"
        return "no"
    return "no"


def determine_confidence(row: dict[str, str], ai_decision: str, priority: str, audit_flag: str) -> str:
    suggested = clean(row.get("suggested_screening_label", ""))
    if priority == "P5_manual_check_required" or audit_flag in P5_AUDIT_FLAGS:
        return "low"
    if ai_decision == "maybe_full_text_required":
        return "low"
    if suggested and suggested != ai_decision:
        return "medium"
    if priority == "P1_high_priority_core_candidate" and ai_decision in {
        "include_core_A_original_method",
        "include_core_B_method_evidence",
    }:
        return "high"
    if ai_decision in {"exclude_out_of_scope", "contextual_background"} and suggested == ai_decision:
        return "high"
    return "medium"


def evidence_terms(row: dict[str, str], ai_decision: str, audit_flag: str) -> str:
    text = combined_text(row)
    if audit_flag == "metadata_insufficient":
        return "metadata insufficient"
    if audit_flag == "brp_typo":
        return "BRP"
    if audit_flag == "standalone_bpr_collision":
        return "standalone BPR"
    if audit_flag == "unbound_travel_time_function":
        return "travel time function without assignment/VDF/impedance context"
    if audit_flag == "non_road_acronym_collision":
        terms = first_matches(text, non_road_domain_patterns(), limit=2)
        return "; ".join(terms) if terms else "non-road BPR acronym context"

    patterns: list[str] = []
    if ai_decision in {"include_core_A_original_method", "include_core_B_method_evidence", "structured_secondary"}:
        patterns.extend(explicit_method_patterns())
        patterns.extend(contribution_patterns())
        patterns.extend(method_evidence_patterns())
    elif ai_decision == "contextual_background":
        patterns.extend([r"\breview\b", r"\bsurvey\b", r"\bmanual\b", r"\bHighway Capacity Manual\b", r"\bHCM\b", r"\borigin\b"])
        patterns.extend(explicit_method_patterns())
    elif ai_decision == "exclude_application_only":
        patterns.extend([r"\btraffic assignment\b", r"\brouting\b", r"\broute choice\b", r"\bnetwork design\b", r"\bplanning\b"])
        patterns.extend(explicit_method_patterns())
    else:
        patterns.extend(generic_prediction_patterns())
        patterns.extend(non_road_domain_patterns())
        patterns.extend(explicit_method_patterns())

    terms = first_matches(text, patterns, limit=3)
    if terms:
        return "; ".join(terms)
    title = clean(row.get("title", ""))
    if title:
        return title[:140]
    return "no usable title/abstract/keyword terms"


def ai_reason(ai_decision: str, evidence: str) -> str:
    reason_map = {
        "include_core_A_original_method": "Recommended core A because metadata indicates a new or modified BPR/VDF/link performance formulation.",
        "include_core_B_method_evidence": "Recommended core B because metadata indicates method-relevant calibration, validation, comparison, uncertainty, or transferability evidence.",
        "structured_secondary": "Recommended structured secondary because metadata indicates local calibration/validation evidence without a clear new general method.",
        "contextual_background": "Recommended contextual background because metadata indicates a review, manual, standard, historical, or positioning source.",
        "exclude_application_only": "Recommended application-only exclusion because metadata indicates use of BPR/VDF as assignment, routing, or planning input without a method contribution.",
        "exclude_out_of_scope": "Recommended out-of-scope exclusion because metadata does not indicate a road BPR/VDF/link performance method contribution.",
        "maybe_full_text_required": "Recommended full-text check because title/abstract metadata is ambiguous or insufficient for a defensible decision.",
    }
    return f"{reason_map[ai_decision]} Evidence: {evidence}."


def load_seed_ids() -> set[str]:
    if not SEED_AUDIT_SOURCE.exists():
        return set()
    seed = pd.read_csv(SEED_AUDIT_SOURCE, dtype=str).fillna("")
    ids: set[str] = set()
    for matched in seed.get("matched_record_ids", pd.Series(dtype=str)):
        ids.update(clean(part) for part in str(matched).split(";") if clean(part))
    return ids


def prepare_rows(df: pd.DataFrame, source_pool: str, screened_at: str, seed_ids: set[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    master_rows: list[dict[str, str]] = []
    decision_rows: list[dict[str, str]] = []
    for raw in df.fillna("").to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        if source_pool == "supplementary_recovery":
            row["review_record_id"] = clean(row.get("raw_record_id", ""))
        ai_decision = recommend_decision(row, source_pool)
        audit = determine_audit_flag(row, source_pool, seed_ids, ai_decision)
        priority = determine_priority(row, ai_decision, audit)
        full_text = needs_full_text(row, ai_decision)
        confidence = determine_confidence(row, ai_decision, priority, audit)
        evidence = evidence_terms(row, ai_decision, audit)
        enriched = {
            **row,
            "screening_priority": priority,
            "needs_full_text_ai": full_text,
            "audit_flag": audit,
        }
        decision = {
            "review_record_id": clean(row.get("review_record_id", "")),
            "ai_recommended_decision": ai_decision,
            "ai_reason": ai_reason(ai_decision, evidence),
            "ai_confidence": confidence,
            "needs_full_text_ai": full_text,
            "evidence_used": "title_abstract_keywords_venue_provenance",
            "evidence_quote_or_terms": evidence,
            "audit_flag": audit,
            "screened_by": "ai_screening_assistant",
            "ai_model_or_tool": "codex",
            "screened_at": screened_at,
            "decision_status": "ai_first_pass_unverified",
            "human_verified_decision": "",
            "human_reason": "",
            "human_verified_by": "",
            "human_verified_at": "",
            "human_override_notes": "",
        }
        master_rows.append(enriched)
        decision_rows.append(decision)
    return pd.DataFrame(master_rows), pd.DataFrame(decision_rows)


def verification_reasons(row: dict[str, str]) -> list[str]:
    reasons: list[str] = []
    priority = clean(row.get("screening_priority", ""))
    decision = clean(row.get("ai_recommended_decision", ""))
    confidence = clean(row.get("ai_confidence", ""))
    audit = clean(row.get("audit_flag", ""))
    if priority in {"P1_high_priority_core_candidate", "P5_manual_check_required"}:
        reasons.append(priority)
    if decision in {"include_core_A_original_method", "include_core_B_method_evidence"}:
        reasons.append("ai_core_recommendation")
    if confidence == "low":
        reasons.append("low_confidence")
    if decision == "maybe_full_text_required":
        reasons.append("maybe_full_text_required")
    if audit:
        reasons.append(audit)
    if not reasons and priority in {"P3_likely_secondary_or_contextual", "P4_likely_exclusion"}:
        if deterministic_sample(clean(row.get("review_record_id", "")), percent=15):
            reasons.append("deterministic_15_percent_P3_P4_audit_sample")
    return reasons


def build_human_queue(master: pd.DataFrame, supp_master: pd.DataFrame, decisions: pd.DataFrame) -> pd.DataFrame:
    manual = master.copy()
    manual["source_pool"] = "manual_database_search"
    supp = supp_master.copy()
    supp["source_pool"] = "supplementary_recovery"
    combined = pd.concat([manual, supp], ignore_index=True, sort=False).fillna("")
    merged = combined.merge(decisions, on="review_record_id", how="left", suffixes=("", "_decision")).fillna("")
    queue_rows = []
    for raw in merged.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        reasons = verification_reasons(row)
        if reasons:
            row["verification_reason"] = ";".join(dict.fromkeys(reasons))
            row["verification_status"] = "pending_human_verification"
            queue_rows.append(row)
    queue = pd.DataFrame(queue_rows)
    if not queue.empty:
        queue["_priority_order"] = queue["screening_priority"].map(PRIORITY_ORDER).fillna(9)
        queue = queue.sort_values(["_priority_order", "ai_confidence", "review_record_id"]).drop(columns=["_priority_order"])
    return queue


def build_false_positive_audit(master: pd.DataFrame, decisions: pd.DataFrame) -> pd.DataFrame:
    merged = master.merge(decisions, on="review_record_id", how="left", suffixes=("", "_decision")).fillna("")
    rows = []
    for raw in merged.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        suggested = row.get("suggested_screening_label", "")
        decision = row.get("ai_recommended_decision", "")
        audit = row.get("audit_flag", "")
        reasons: list[str] = []
        if audit in P5_AUDIT_FLAGS:
            reasons.append(audit)
        if suggested in {"include_core_A_original_method", "include_core_B_method_evidence"} and decision in {
            "exclude_application_only",
            "exclude_out_of_scope",
            "maybe_full_text_required",
        }:
            reasons.append("advisory_core_not_accepted_by_ai_first_pass")
        if suggested in {"exclude_application_only", "exclude_out_of_scope"} and decision in {
            "include_core_A_original_method",
            "include_core_B_method_evidence",
            "structured_secondary",
        }:
            reasons.append("possible_core_false_negative")
        if decision == "exclude_application_only" and row.get("screening_priority", "") == "P1_high_priority_core_candidate":
            reasons.append("possible_application_only_false_positive")
        if reasons:
            rows.append(
                {
                    "review_record_id": row.get("review_record_id", ""),
                    "title": row.get("title", ""),
                    "suggested_screening_label": suggested,
                    "ai_recommended_decision": decision,
                    "ai_confidence": row.get("ai_confidence", ""),
                    "screening_priority": row.get("screening_priority", ""),
                    "audit_flag": audit,
                    "audit_reason": ";".join(dict.fromkeys(reasons)),
                    "evidence_quote_or_terms": row.get("evidence_quote_or_terms", ""),
                }
            )
    return pd.DataFrame(rows)


def update_seed_audit(master: pd.DataFrame, supp_master: pd.DataFrame, decisions: pd.DataFrame) -> pd.DataFrame:
    if not SEED_AUDIT_SOURCE.exists():
        return pd.DataFrame()
    seed = pd.read_csv(SEED_AUDIT_SOURCE, dtype=str).fillna("")
    manual_ids = set(master["review_record_id"].astype(str))
    supp_ids = set(supp_master["review_record_id"].astype(str)) if not supp_master.empty else set()
    decision_by_id = decisions.set_index("review_record_id").to_dict("index") if not decisions.empty else {}
    rows = []
    for raw in seed.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        ids = [clean(part) for part in row.get("matched_record_ids", "").split(";") if clean(part)]
        matched_decisions = [decision_by_id.get(record_id, {}).get("ai_recommended_decision", "") for record_id in ids]
        matched_priorities = []
        for record_id in ids:
            if record_id in set(master["review_record_id"]):
                matched_priorities.extend(master.loc[master["review_record_id"] == record_id, "screening_priority"].astype(str).tolist())
            if record_id in set(supp_master.get("review_record_id", pd.Series(dtype=str))):
                matched_priorities.extend(supp_master.loc[supp_master["review_record_id"] == record_id, "screening_priority"].astype(str).tolist())
        rows.append(
            {
                **row,
                "matched_in_master": str(any(record_id in manual_ids for record_id in ids)).lower(),
                "matched_in_supplementary": str(any(record_id in supp_ids for record_id in ids)).lower(),
                "ai_recommended_decisions": ";".join(sorted({d for d in matched_decisions if d})),
                "screening_priorities": ";".join(sorted({p for p in matched_priorities if p})),
                "decision_status": "ai_first_pass_unverified" if ids else "",
                "requires_human_verification": str(bool(ids)).lower(),
            }
        )
    return pd.DataFrame(rows)


def write_priority_summary(master: pd.DataFrame) -> None:
    counts = Counter(master["screening_priority"])
    rows = [
        {"screening_priority": priority, "records": counts.get(priority, 0)}
        for priority in PRIORITY_ORDER
    ]
    pd.DataFrame(rows).to_csv(PRIORITY_SUMMARY_OUT, index=False)


def write_final_decisions(decisions: pd.DataFrame) -> None:
    final = decisions[decisions["decision_status"].isin({"human_verified", "human_overridden"})].copy()
    final.to_csv(FINAL_DECISIONS_OUT, index=False)


def validate_outputs(master: pd.DataFrame, decisions: pd.DataFrame, priority_summary: pd.DataFrame) -> None:
    errors: list[str] = []
    source = pd.read_csv(SCREENING_SOURCE, dtype=str).fillna("")
    priority_total = int(pd.to_numeric(priority_summary["records"], errors="coerce").fillna(0).sum())
    if len(master) != 1362:
        errors.append(f"master row count is {len(master)}, expected 1362")
    if len(master) != len(source):
        errors.append(f"master row count {len(master)} does not match source {len(source)}")
    if master["review_record_id"].duplicated().any():
        errors.append("master review_record_id contains duplicates")
    missing_columns = [col for col in source.columns if col not in master.columns]
    if missing_columns:
        errors.append("master missing original columns: " + ", ".join(missing_columns))
    if priority_total != len(master):
        errors.append("priority summary does not sum to master row count")
    if not set(decisions["ai_recommended_decision"]).issubset(ALLOWED_DECISIONS):
        errors.append("AI decisions contain disallowed decision values")
    if not set(decisions["ai_confidence"]).issubset(ALLOWED_CONFIDENCE):
        errors.append("AI decisions contain disallowed confidence values")
    if not set(decisions["decision_status"]).issubset(ALLOWED_STATUS):
        errors.append("AI decisions contain disallowed status values")
    if not set(decisions["audit_flag"].fillna("")).issubset(ALLOWED_AUDIT_FLAGS):
        errors.append("AI decisions contain disallowed audit flags")
    if (decisions["evidence_quote_or_terms"].astype(str).str.strip() == "").any():
        errors.append("one or more AI decisions has blank evidence_quote_or_terms")
    final = pd.read_csv(FINAL_DECISIONS_OUT, dtype=str).fillna("") if FINAL_DECISIONS_OUT.exists() else pd.DataFrame()
    if not final.empty and not set(final["decision_status"]).issubset({"human_verified", "human_overridden"}):
        errors.append("final decisions contain unverified AI-only statuses")

    lines = [
        "# AI-Assisted Screening Workflow Validation",
        "",
        f"- Master records: {len(master)}",
        f"- AI first-pass decision records: {len(decisions)}",
        f"- Priority summary total: {priority_total}",
        f"- Final verified decision records: {len(final)}",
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
                "- Master row count is exactly 1,362.",
                "- review_record_id is unique in master.",
                "- All original columns are preserved in master.",
                "- Priority summary sums to 1,362.",
                "- AI first-pass decisions use approved enumerations.",
                "- Every AI decision includes evidence_quote_or_terms.",
                "- Final decision export excludes ai_first_pass_unverified records.",
            ]
        )
    VALIDATION_OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("AI-assisted screening workflow validation failed: " + "; ".join(errors))


def run() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)

    screened_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    seed_ids = load_seed_ids()
    source = pd.read_csv(SCREENING_SOURCE, dtype=str).fillna("")
    supplementary = pd.read_csv(SUPPLEMENTARY_SOURCE, dtype=str).fillna("") if SUPPLEMENTARY_SOURCE.exists() else pd.DataFrame()

    master, manual_decisions = prepare_rows(source, "manual_database_search", screened_at, seed_ids)
    supp_master, supp_decisions = prepare_rows(supplementary, "supplementary_recovery", screened_at, seed_ids) if not supplementary.empty else (pd.DataFrame(), pd.DataFrame())
    decisions = pd.concat([manual_decisions, supp_decisions], ignore_index=True, sort=False).fillna("")

    master.to_csv(MASTER_OUT, index=False)
    decisions.to_csv(AI_DECISIONS_OUT, index=False)
    write_final_decisions(decisions)
    write_priority_summary(master)
    priority_summary = pd.read_csv(PRIORITY_SUMMARY_OUT, dtype=str).fillna("")

    false_positive = build_false_positive_audit(master, decisions)
    false_positive.to_csv(FALSE_POSITIVE_AUDIT_OUT, index=False)
    seed_updated = update_seed_audit(master, supp_master, decisions)
    seed_updated.to_csv(SEED_AUDIT_UPDATED_OUT, index=False)
    human_queue = build_human_queue(master, supp_master, decisions)
    human_queue.to_csv(HUMAN_QUEUE_OUT, index=False)
    validate_outputs(master, decisions, priority_summary)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
