#!/usr/bin/env python3
"""Build manuscript-stage full-text registers and reconciliation outputs.

The script preserves all source artifacts. It migrates the lead reviewer's
reported online full-text decisions from the existing 226-row table, reconciles
language and confirmed duplicate handling, and adds locally archived Markdown
reports that were not in that table. It does not issue final inclusion counts.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed" / "prisma_v2"
EXTRACTED = ROOT / "data" / "extracted" / "prisma_v2"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"
FIGURES = ROOT / "outputs" / "figures" / "prisma_v2"

HUMAN_SOURCE = PROCESSED / "human_quick_screening_merged_prisma_v2.csv"
MARKDOWN_QUEUE = PROCESSED / "full_text_eligibility_from_markdown_worklist_prisma_v2.csv"
CORPUS_MASTER = PROCESSED / "full_text_corpus_master_prisma_v2.csv"
MANUAL_DEDUP = PROCESSED / "deduplicated_records_manual.csv"
LANGUAGE = PROCESSED / "language_exclusions_prisma_v2.csv"
NOT_RETRIEVED = PROCESSED / "reports_not_retrieved_prisma_v2.csv"
DUPLICATES = LOGS / "full_text_duplicate_resolution_log_prisma_v2.csv"
MANUSCRIPT_DUPLICATE_ADDENDUM = LOGS / "full_text_duplicate_resolution_addendum_manuscript_stage_prisma_v2.csv"

HUMAN_REGISTER = EXTRACTED / "human_full_text_assessment_register_226_prisma_v2.csv"
SUPPLEMENTARY_REGISTER = EXTRACTED / "supplementary_full_text_assessment_register_prisma_v2.csv"
MERGED_REGISTER = EXTRACTED / "merged_full_text_assessment_register_prisma_v2.csv"
AI_MD_RECOMMENDATIONS = EXTRACTED / "ai_markdown_extraction_recommendations_prisma_v2.csv"
CORE_A_MATRIX = EXTRACTED / "validated_core_A_extraction_matrix_prisma_v2.csv"
SUPPORT_REGISTER = EXTRACTED / "supporting_evidence_register_core_B_secondary_contextual_prisma_v2.csv"
EXCLUSION_REGISTER = EXTRACTED / "protocol_exclusions_and_pending_full_text_register_prisma_v2.csv"
LEAD_CONFIRMATION_QUEUE = EXTRACTED / "lead_reviewer_next_confirmation_queue_prisma_v2.csv"
COUNTS = TABLES / "prisma_manuscript_stage_counts_prisma_v2.csv"
PICOS_TABLE = TABLES / "table1_adapted_picos_and_evidence_layers_prisma_v2.csv"
VALIDATION = LOGS / "full_text_and_prisma_reconciliation_validation_prisma_v2.md"
CLAIM_AUDIT = LOGS / "manuscript_claim_to_evidence_audit_prisma_v2.csv"
FLOW_DRAFT = FIGURES / "prisma_manuscript_stage_flow_draft.md"
USER_EDITED_SOURCES = (
    PROCESSED / "manual_review_translation_table_core_226_prisma_v2.xlsx",
    PROCESSED / "human_core_A_pdf_retrieval_status_prisma_v2.csv",
    PROCESSED / "human_core_A_supplementary_core_candidates_prisma_v2.xlsx",
)

CORE_A = "include_core_A_original_method"
CORE_B = "include_core_B_method_evidence"
SECONDARY = "structured_secondary"
CONTEXTUAL = "contextual_background"
APPLICATION = "exclude_application_only"
OUT_SCOPE = "exclude_out_of_scope"

FAMILY_PATTERNS: dict[str, tuple[str, ...]] = {
    "alternative_static_analytic_vdf": ("conical", "davidson", "akcelik", "spiess", "exponential"),
    "flow_speed_density_or_fd_derived_function": (
        "fundamental diagram",
        "density",
        "speed-flow",
        "speed flow",
        "greenshields",
    ),
    "capacity_queue_or_oversaturation_based_function": (
        "oversaturat",
        "queue",
        "spillback",
        "capacity constraint",
        "bottleneck",
    ),
    "stochastic_reliability_uncertainty_embedded_function": (
        "stochastic",
        "uncertaint",
        "reliab",
        "probabilistic",
    ),
    "dynamic_time_dependent_link_performance_function": (
        "dynamic",
        "time-dependent",
        "time dependent",
        "adaptive",
        "instantaneous",
    ),
    "data_driven_or_hybrid_impedance_function": (
        "data-driven",
        "data driven",
        "machine learning",
        "neural network",
        "mars",
        "deep learning",
    ),
    "bpr_power_family": ("bpr", "bureau of public roads", "volume-delay", "volume delay"),
}

TAG_PATTERNS: dict[str, tuple[str, ...]] = {
    "parameter_recalibration": ("calibrat", "recalibrat", "parameter estimation"),
    "capacity_voc_treatment": ("capacity", "v/c", "volume-to-capacity", "volume capacity"),
    "hgv_truck_multiclass_adjustment": ("truck", "heavy vehicle", "hgv", "multi-class", "multiclass"),
    "weather_or_road_condition_adjustment": ("rain", "weather", "snow", "flood", "road condition"),
    "signal_intersection_interrupted_flow": ("signal", "intersection", "interrupted flow"),
    "queue_spillback_oversaturation": ("queue", "spillback", "oversaturat"),
    "stochasticity_reliability_uncertainty": ("stochastic", "reliab", "uncertaint", "probabilistic"),
    "dynamic_adaptive_representation": ("dynamic", "adaptive", "real-time", "time-dependent"),
    "connected_autonomous_traffic": ("autonomous", "connected vehicle", "cav"),
    "data_driven_hybrid_estimation": ("data-driven", "machine learning", "neural", "mars", "deep learning"),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean(value: object) -> str:
    return "" if pd.isna(value) else str(value).strip()


def norm_title(value: str) -> str:
    value = value.lower()
    value = re.sub(r"\[[^\]]+\]", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def normalise_doi(value: str) -> str:
    value = value.lower().strip()
    value = re.sub(r"^https?://(dx\.)?doi\.org/", "", value)
    return value


def first_nonblank(*values: object) -> str:
    for value in values:
        text = clean(value)
        if text:
            return text
    return ""


def count_row(stage: str, count: object, interpretation: str, status: str) -> dict[str, object]:
    return {"stage": stage, "records_or_studies": count, "interpretation": interpretation, "status": status}


def markdown_triage(queue: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for _, record in queue.iterrows():
        path = Path(record["expected_markdown_path"])
        text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
        lower = text.lower()
        title_lower = record["title"].lower()
        matches: dict[str, list[str]] = {}
        for family, terms in FAMILY_PATTERNS.items():
            hits = [term for term in terms if term in lower]
            if hits:
                matches[family] = hits
        if any(term in title_lower for term in ("manual", "a review", "highway capacity manual")):
            recommended_role = CONTEXTUAL
            recommended_family = ""
        else:
            recommended_role = "requires_lead_reviewer_full_text_decision"
            scored = sorted(
                matches.items(),
                key=lambda item: (
                    -sum(2 if term in title_lower else 1 for term in item[1]),
                    list(FAMILY_PATTERNS).index(item[0]),
                ),
            )
            recommended_family = scored[0][0] if scored else "other_structural_family_requires_adjudication"
        tags = [
            tag
            for tag, terms in TAG_PATTERNS.items()
            if any(term in lower for term in terms)
        ]
        evidence_lines: list[str] = []
        all_terms = [term for terms in FAMILY_PATTERNS.values() for term in terms]
        for line_no, line in enumerate(text.splitlines(), start=1):
            line_clean = re.sub(r"\s+", " ", line).strip()
            if len(line_clean) < 20:
                continue
            if any(term in line_clean.lower() for term in all_terms):
                evidence_lines.append(f"L{line_no}: {line_clean[:240]}")
            if len(evidence_lines) == 3:
                break
        rows.append(
            {
                "corpus_record_id": record["corpus_record_id"],
                "review_record_id": record["review_record_id"],
                "title": record["title"],
                "source_route": record["source_route"],
                "provisional_role_before_full_text_adjudication": record["provisional_role"],
                "markdown_path": str(path),
                "ai_recommended_evidence_layer": recommended_role,
                "ai_candidate_primary_structural_family": recommended_family,
                "ai_candidate_cross_cutting_tags": "; ".join(tags),
                "ai_evidence_terms": "; ".join(sorted({t for hit in matches.values() for t in hit})),
                "ai_evidence_anchor_excerpt": " | ".join(evidence_lines),
                "ai_extraction_confidence": "low" if not evidence_lines else "medium",
                "ai_extraction_status": "ai_keyword_supported_first_pass_unverified",
                "lead_reviewer_confirmed_role": "",
                "lead_reviewer_confirmed_family": "",
                "lead_reviewer_notes": "",
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    for directory in (EXTRACTED, LOGS, TABLES, FIGURES):
        directory.mkdir(parents=True, exist_ok=True)

    human = pd.read_csv(HUMAN_SOURCE, keep_default_na=False).map(clean)
    queue = pd.read_csv(MARKDOWN_QUEUE, keep_default_na=False).map(clean)
    corpus = pd.read_csv(CORPUS_MASTER, keep_default_na=False).map(clean)
    manual = pd.read_csv(MANUAL_DEDUP, keep_default_na=False).map(clean)
    language = pd.read_csv(LANGUAGE, keep_default_na=False).map(clean)
    not_retrieved = pd.read_csv(NOT_RETRIEVED, keep_default_na=False).map(clean)
    existing_duplicate = pd.read_csv(DUPLICATES, keep_default_na=False).map(clean)

    if len(human) != 226 or not human["primary_review_record_id"].is_unique:
        raise ValueError("The migrated lead-reviewer source must contain 226 unique records.")
    if len(queue) != 92 or not queue["corpus_record_id"].is_unique:
        raise ValueError("The local Markdown queue must contain 92 unique corpus records.")

    source_audit_paths = (
        HUMAN_SOURCE,
        MARKDOWN_QUEUE,
        CORPUS_MASTER,
        LANGUAGE,
        DUPLICATES,
        *USER_EDITED_SOURCES,
    )
    missing_sources = [path for path in source_audit_paths if not path.exists()]
    if missing_sources:
        raise FileNotFoundError(f"Missing auditable source files: {missing_sources}")
    source_checksums_before = {
        str(path.relative_to(ROOT)): sha256(path)
        for path in source_audit_paths
    }
    duplicate_addendum = pd.DataFrame(
        [
            {
                "duplicate_group_id": "DUP004_TESTING_NEW_VDF_2023",
                "canonical_review_record_id": "BPRVDFV2000249",
                "duplicate_review_record_id": "BPRVDFV2001259",
                "canonical_pdf_path": str(
                    ROOT
                    / "data/full_text/pdfs/for_markdown_prisma_v2/BPRVDF_STUDY_0204_BPRVDFV2000249_2023_testing_a_new_volume_delay_function.pdf"
                ),
                "duplicate_pdf_path_retained_in_place": str(
                    ROOT
                    / "data/full_text/pdfs/for_markdown_prisma_v2/BPRVDF_SUPP_LOCAL_BPRVDFV2001259_2023_testing_a_new_volume_delay_function.pdf"
                ),
                "canonical_doi": "10.1061/9780784484883.003",
                "resolution_basis": "normalised_markdown_full_text_equal_and_bibliographic_identity",
                "resolution_reason": "Same title, authors and year; normalised converted Markdown text is identical; canonical record includes DOI.",
                "resolution_status": "confirmed_duplicate_copy_retained_not_counted_as_independent_study",
            }
        ]
    )
    duplicate_addendum.to_csv(MANUSCRIPT_DUPLICATE_ADDENDUM, index=False, encoding="utf-8-sig")
    duplicate = pd.concat(
        [
            existing_duplicate[
                ["duplicate_group_id", "canonical_review_record_id", "duplicate_review_record_id"]
            ],
            duplicate_addendum[
                ["duplicate_group_id", "canonical_review_record_id", "duplicate_review_record_id"]
            ],
        ],
        ignore_index=True,
    )
    main_ids = set(manual["review_record_id"])
    language_ids = set(language["review_record_id"])
    duplicate_to_canonical = dict(
        zip(duplicate["duplicate_review_record_id"], duplicate["canonical_review_record_id"])
    )
    canonical_ids = set(duplicate["canonical_review_record_id"])
    queue_by_review = queue.drop_duplicates("review_record_id").set_index("review_record_id")
    corpus_by_review = corpus.drop_duplicates("review_record_id").set_index("review_record_id")

    migrated_rows: list[dict[str, object]] = []
    for position, row in human.iterrows():
        record_id = row["primary_review_record_id"]
        qrow = queue_by_review.loc[record_id] if record_id in queue_by_review.index else None
        crow = corpus_by_review.loc[record_id] if record_id in corpus_by_review.index else None
        is_language = record_id in language_ids
        is_duplicate_copy = record_id in duplicate_to_canonical
        canonical_id = duplicate_to_canonical.get(record_id, record_id)
        if qrow is not None:
            access = "local_pdf_markdown_available"
            md_path = qrow["expected_markdown_path"]
            pdf_path = qrow["canonical_pdf_path"]
        elif is_language and crow is not None and crow["stored_pdf_path"]:
            access = "local_non_english_pdf_archived"
            md_path = ""
            pdf_path = crow["stored_pdf_path"]
        elif is_duplicate_copy and crow is not None and crow["stored_pdf_path"]:
            access = "local_duplicate_pdf_archived"
            md_path = ""
            pdf_path = crow["stored_pdf_path"]
        else:
            access = "online_read_by_lead_reviewer_not_archived"
            md_path = ""
            pdf_path = ""

        reported = row["human_quick_decision"]
        if is_language:
            adjudicated = "excluded_language"
            decision_status = "protocol_language_exclusion_applied_after_reported_full_text_decision"
        elif is_duplicate_copy:
            adjudicated = "duplicate_of_canonical_not_counted"
            decision_status = "protocol_duplicate_resolution_applied_after_reported_full_text_decision"
        else:
            adjudicated = reported
            decision_status = "lead_reviewer_reported_full_text_decision_migrated_reason_completion_required"
        migrated_rows.append(
            {
                "assessment_record_id": f"FTA226_{position + 1:04d}",
                "review_record_id": record_id,
                "study_identity_id": canonical_id,
                "identification_route": "main_database_search" if record_id in main_ids else "supplementary_recovery",
                "file_acquisition_route": qrow["source_route"] if qrow is not None else "",
                "title": first_nonblank(row["title_en"], row["title"]),
                "authors": row["authors"],
                "year": row["year"],
                "venue": row["venue"],
                "doi": row["doi"],
                "full_text_access_mode": access,
                "local_pdf_path": pdf_path,
                "local_markdown_path": md_path,
                "lead_reviewer_reported_full_text_decision": reported,
                "lead_reviewer_reason": row.get("human_notes", ""),
                "decision_provenance": "lead_reviewer_reported_online_full_text_assessment_migrated_from_existing_226_table",
                "decision_confirmed_status": decision_status,
                "protocol_adjudicated_evidence_layer": adjudicated,
                "language_status": "non_english_excluded" if is_language else "english_scope_or_no_language_exclusion_recorded",
                "duplicate_group_id": (
                    duplicate.loc[
                        (duplicate["duplicate_review_record_id"] == record_id)
                        | (duplicate["canonical_review_record_id"] == record_id),
                        "duplicate_group_id",
                    ].iloc[0]
                    if record_id in duplicate_to_canonical or record_id in canonical_ids
                    else ""
                ),
                "duplicate_disposition": (
                    "confirmed_duplicate_report_copy_not_counted_as_separate_study"
                    if is_duplicate_copy
                    else "canonical_record_for_confirmed_duplicate_group"
                    if record_id in canonical_ids
                    else "not_a_confirmed_duplicate"
                ),
                "count_in_unique_assessed_studies": "no" if is_duplicate_copy else "yes",
                "eligible_for_current_core_A_working_set": "yes" if adjudicated == CORE_A else "no",
                "reason_completion_required": "yes" if not row.get("human_notes", "") else "no",
                "core_A_model_contribution_summary": "",
                "non_core_exclusion_or_context_reason": "",
                "exact_function_or_equation_evidence": "",
                "evidence_location_or_online_review_note": "",
                "lead_reviewer_final_confirmation": "",
            }
        )
    human_register = pd.DataFrame(migrated_rows)
    human_register.to_csv(HUMAN_REGISTER, index=False, encoding="utf-8-sig")

    human_ids = set(human_register["review_record_id"])
    additional = queue[~queue["review_record_id"].isin(human_ids)].copy()
    addition_rows: list[dict[str, object]] = []
    for position, row in additional.iterrows():
        record_id = row["review_record_id"]
        is_duplicate_copy = record_id in duplicate_to_canonical
        addition_rows.append(
            {
                "assessment_record_id": f"ADDED_MD_{len(addition_rows) + 1:04d}",
                "review_record_id": record_id,
                "study_identity_id": duplicate_to_canonical.get(record_id, record_id),
                "identification_route": "main_database_search" if record_id in main_ids else "supplementary_recovery",
                "file_acquisition_route": row["source_route"],
                "title": row["title"],
                "authors": row["authors"],
                "year": row["year"],
                "venue": row["venue"],
                "doi": row["doi"],
                "full_text_access_mode": "local_pdf_markdown_available",
                "local_pdf_path": row["canonical_pdf_path"],
                "local_markdown_path": row["expected_markdown_path"],
                "lead_reviewer_reported_full_text_decision": "",
                "lead_reviewer_reason": "",
                "decision_provenance": "local_markdown_report_added_after_226_online_assessment_register",
                "decision_confirmed_status": (
                    "protocol_duplicate_resolution_applied_to_added_markdown_report"
                    if is_duplicate_copy
                    else "pending_lead_reviewer_full_text_decision"
                ),
                "protocol_adjudicated_evidence_layer": (
                    "duplicate_of_canonical_not_counted"
                    if is_duplicate_copy
                    else "pending_lead_reviewer_full_text_decision"
                ),
                "language_status": "english_scope_or_no_language_exclusion_recorded",
                "duplicate_group_id": (
                    duplicate.loc[duplicate["duplicate_review_record_id"] == record_id, "duplicate_group_id"].iloc[0]
                    if is_duplicate_copy
                    else row["duplicate_group_id"]
                ),
                "duplicate_disposition": (
                    "confirmed_duplicate_report_copy_not_counted_as_separate_study_retained_in_place"
                    if is_duplicate_copy
                    else row["duplicate_disposition"]
                ),
                "count_in_unique_assessed_studies": "no" if is_duplicate_copy else "yes",
                "eligible_for_current_core_A_working_set": "no_duplicate_copy" if is_duplicate_copy else "no_pending_decision",
                "reason_completion_required": "no_duplicate_resolved" if is_duplicate_copy else "yes",
                "core_A_model_contribution_summary": "",
                "non_core_exclusion_or_context_reason": "",
                "exact_function_or_equation_evidence": "",
                "evidence_location_or_online_review_note": "",
                "lead_reviewer_final_confirmation": "",
            }
        )
    additions = pd.DataFrame(addition_rows, columns=human_register.columns)
    merged = pd.concat([human_register, additions], ignore_index=True)
    merged["doi_key"] = merged["doi"].map(normalise_doi)
    merged["title_year_key"] = merged.apply(
        lambda record: f"{norm_title(record['title'])}|{record['year']}", axis=1
    )

    candidate_duplicate_groups: set[str] = set()
    for field in ("doi_key", "title_year_key"):
        for key, group in merged[merged[field] != ""].groupby(field):
            if len(group) > 1 and group["study_identity_id"].nunique() > 1:
                candidate_duplicate_groups.update(group["review_record_id"])
    merged["potential_unresolved_duplicate_flag"] = merged["review_record_id"].map(
        lambda record_id: "yes_manual_duplicate_check_required"
        if record_id in candidate_duplicate_groups
        else ""
    )
    merged.to_csv(MERGED_REGISTER, index=False, encoding="utf-8-sig")

    supplementary = merged[merged["identification_route"] == "supplementary_recovery"].copy()
    supplementary.to_csv(SUPPLEMENTARY_REGISTER, index=False, encoding="utf-8-sig")

    ai_recommendations = markdown_triage(queue)
    ai_recommendations.to_csv(AI_MD_RECOMMENDATIONS, index=False, encoding="utf-8-sig")

    core = merged[
        (merged["protocol_adjudicated_evidence_layer"] == CORE_A)
        & (merged["count_in_unique_assessed_studies"] == "yes")
    ].copy()
    core = core.merge(
        ai_recommendations[
            [
                "review_record_id",
                "ai_candidate_primary_structural_family",
                "ai_candidate_cross_cutting_tags",
                "ai_evidence_anchor_excerpt",
            ]
        ],
        on="review_record_id",
        how="left",
    )
    for column in (
        "confirmed_primary_structural_family",
        "confirmed_cross_cutting_tags",
        "function_name",
        "baseline_comparator",
        "changed_parameters_variables_or_mechanism",
        "calibration_or_estimation_procedure",
        "road_environment_and_traffic_regime",
        "data_source_and_application_setting",
        "evaluation_metrics_and_validation_strategy",
        "transferability_or_uncertainty_evidence",
        "reported_or_inferred_limitation",
        "implication_for_next_generation_bpr_vdf",
        "lead_reviewer_extraction_confirmation",
    ):
        core[column] = ""
    core["core_A_validation_status"] = (
        "lead_reviewer_reported_core_A_protocol_reconciled_pending_structural_evidence_confirmation"
    )
    core.to_csv(CORE_A_MATRIX, index=False, encoding="utf-8-sig")

    supporting = merged[
        merged["protocol_adjudicated_evidence_layer"].isin([CORE_B, SECONDARY, CONTEXTUAL])
        & (merged["count_in_unique_assessed_studies"] == "yes")
    ].copy()
    supporting["supporting_evidence_use"] = supporting["protocol_adjudicated_evidence_layer"].map(
        {
            CORE_B: "method_comparison_validation_transferability_support",
            SECONDARY: "environment_data_metric_descriptive_support",
            CONTEXTUAL: "historical_positioning_or_citation_chasing_only",
        }
    )
    supporting["supporting_evidence_extraction_notes"] = ""
    supporting["lead_reviewer_use_confirmation"] = ""
    supporting.to_csv(SUPPORT_REGISTER, index=False, encoding="utf-8-sig")

    excluded_or_pending = merged[
        ~merged["protocol_adjudicated_evidence_layer"].isin([CORE_A, CORE_B, SECONDARY, CONTEXTUAL])
    ].copy()
    excluded_or_pending.to_csv(EXCLUSION_REGISTER, index=False, encoding="utf-8-sig")

    pending_role_confirmation = additions[
        additions["protocol_adjudicated_evidence_layer"] == "pending_lead_reviewer_full_text_decision"
    ].copy()
    pending_role_confirmation["confirmation_task"] = "assign_evidence_layer_for_added_markdown_study"
    pending_role_confirmation["confirmation_priority"] = "P1_decide_before_final_prisma"
    pending_role_confirmation["required_confirmation_fields"] = (
        "protocol_adjudicated_evidence_layer; lead_reviewer_reason; "
        "evidence_location_or_online_review_note; lead_reviewer_final_confirmation"
    )
    core_confirmation = core.copy()
    core_confirmation["confirmation_task"] = "complete_core_A_function_evidence_and_structural_family"
    core_confirmation["confirmation_priority"] = "P1_required_for_primary_synthesis"
    core_confirmation["required_confirmation_fields"] = (
        "core_A_model_contribution_summary; exact_function_or_equation_evidence; "
        "confirmed_primary_structural_family; function_name; baseline_comparator; "
        "changed_parameters_variables_or_mechanism; road_environment_and_traffic_regime; "
        "data_source_and_application_setting; evaluation_metrics_and_validation_strategy; "
        "reported_or_inferred_limitation; implication_for_next_generation_bpr_vdf; "
        "lead_reviewer_extraction_confirmation"
    )
    queue_columns = [
        "confirmation_task",
        "confirmation_priority",
        "assessment_record_id",
        "review_record_id",
        "study_identity_id",
        "identification_route",
        "title",
        "authors",
        "year",
        "venue",
        "doi",
        "full_text_access_mode",
        "local_markdown_path",
        "protocol_adjudicated_evidence_layer",
        "required_confirmation_fields",
        "lead_reviewer_reason",
        "core_A_model_contribution_summary",
        "exact_function_or_equation_evidence",
        "evidence_location_or_online_review_note",
        "confirmed_primary_structural_family",
        "confirmed_cross_cutting_tags",
        "function_name",
        "baseline_comparator",
        "changed_parameters_variables_or_mechanism",
        "calibration_or_estimation_procedure",
        "road_environment_and_traffic_regime",
        "data_source_and_application_setting",
        "evaluation_metrics_and_validation_strategy",
        "transferability_or_uncertainty_evidence",
        "reported_or_inferred_limitation",
        "implication_for_next_generation_bpr_vdf",
        "lead_reviewer_extraction_confirmation",
        "lead_reviewer_final_confirmation",
    ]
    for column in queue_columns:
        if column not in pending_role_confirmation.columns:
            pending_role_confirmation[column] = ""
        if column not in core_confirmation.columns:
            core_confirmation[column] = ""
    confirmation_queue = pd.concat(
        [
            pending_role_confirmation[queue_columns],
            core_confirmation[queue_columns],
        ],
        ignore_index=True,
    )
    confirmation_queue.to_csv(LEAD_CONFIRMATION_QUEUE, index=False, encoding="utf-8-sig")

    former_not_retrieved_ids = set(not_retrieved["review_record_id"])
    superseded_online = human_register[human_register["review_record_id"].isin(former_not_retrieved_ids)]
    still_not_retrieved = not_retrieved[
        ~not_retrieved["review_record_id"].isin(set(human_register["review_record_id"]))
    ]
    known_duplicates_in_register = int(
        merged["duplicate_disposition"].str.startswith("confirmed_duplicate_report_copy_not_counted").sum()
    )
    unique_studies = int((merged["count_in_unique_assessed_studies"] == "yes").sum())
    language_in_register = int(language["review_record_id"].isin(set(merged["review_record_id"])).sum())
    language_outside_register = len(language) - language_in_register
    core_access_counts = core.groupby("full_text_access_mode").size().to_dict()
    pending_added_studies = int(
        (additions["protocol_adjudicated_evidence_layer"] == "pending_lead_reviewer_full_text_decision").sum()
    )
    identification_counts = merged.groupby("identification_route").size().to_dict()
    human_route_counts = human_register.groupby("identification_route").size().to_dict()
    added_route_counts = additions.groupby("identification_route").size().to_dict()
    counts_rows = [
        count_row("records_identified_main_databases", 2367, "Raw manual-export records.", "verified_existing_prisma_v2"),
        count_row("duplicates_removed_main_database_search", 1005, "Duplicates removed before record screening.", "verified_existing_prisma_v2"),
        count_row("unique_main_database_records_screened", 1362, "Record-screening universe.", "verified_existing_prisma_v2"),
        count_row("lead_reviewer_reported_full_text_assessments_migrated", len(human_register), "Reported online/local full-text decisions migrated without overwriting the source table.", "registered"),
        count_row("new_local_markdown_report_records_outside_226_register", len(additions), "Report records with local Markdown outside the 226-register, including one newly confirmed duplicate copy.", "registered"),
        count_row("new_local_markdown_studies_pending_lead_decision", pending_added_studies, "Distinct added study identities requiring role adjudication.", "pending_decision"),
        count_row("assembled_full_text_report_records", len(merged), "Combined full-text register before confirmed duplicate copies are removed from study counts.", "registered"),
        count_row("assembled_main_database_route_records", identification_counts.get("main_database_search", 0), "Reports linked to the formal manual-export deduplicated universe.", "registered"),
        count_row("assembled_supplementary_route_records", identification_counts.get("supplementary_recovery", 0), "Reports absent from the formal manual-export deduplicated universe.", "registered"),
        count_row("confirmed_duplicate_report_copies_in_full_text_register", known_duplicates_in_register, "Duplicate copies retained in log/files but not counted as independent studies.", "verified"),
        count_row("unique_full_text_study_identities_after_confirmed_duplicate_resolution", unique_studies, "Study identities pending any unresolved duplicate check.", "working_count"),
        count_row("language_exclusions_recorded_all_routes", len(language), "All recorded non-English exclusions; includes one supplementary record excluded before report retrieval and therefore outside the assembled full-text register.", "protocol_applied"),
        count_row("language_exclusions_within_assembled_full_text_register", language_in_register, "Non-English records represented in the assembled full-text register.", "protocol_applied"),
        count_row("language_exclusions_before_full_text_register_assembly", language_outside_register, "Non-English supplementary record excluded before report retrieval; logged but not counted as full-text assessed.", "protocol_applied"),
        count_row("reported_core_A_records_before_protocol_reconciliation", int((human_register["lead_reviewer_reported_full_text_decision"] == CORE_A).sum()), "Lead-reviewer reported decision before language/duplicate reconciliation.", "reported_not_final"),
        count_row("current_unique_english_core_A_working_set_from_226", len(core), "Core A after recorded language and confirmed duplicate handling; extraction confirmation still required.", "working_not_final"),
        count_row("current_core_A_working_set_with_local_markdown", core_access_counts.get("local_pdf_markdown_available", 0), "Current working Core A studies with a local Markdown evidence source.", "working_not_final"),
        count_row("current_core_A_working_set_online_read_not_archived", core_access_counts.get("online_read_by_lead_reviewer_not_archived", 0), "Current working Core A studies requiring lead-reviewer online evidence-location completion.", "working_not_final"),
        count_row("local_markdown_extraction_subset_reports", len(queue), "Validated local Markdown reports, not final Core A count.", "verified_local_subset"),
        count_row("prior_not_retrieved_rows_superseded_by_reported_online_assessment", len(superseded_online), "Previously unavailable files now recorded as read online by the lead reviewer.", "requires_prisma_replacement"),
        count_row("reports_not_retrieved_not_superseded_by_226_register", len(still_not_retrieved), "Previously sought reports without a migrated online assessment record.", "working_count"),
        count_row("lead_reviewer_confirmation_queue_tasks", len(confirmation_queue), "Core A extraction completion plus evidence-layer decisions for added distinct Markdown studies.", "pending_confirmation"),
        count_row("final_included_core_A_studies", "", "Generated only after pending decisions, reasons and structural extraction are confirmed.", "not_yet_available"),
    ]
    counts = pd.DataFrame(counts_rows)
    counts.to_csv(COUNTS, index=False, encoding="utf-8-sig")

    picos = pd.DataFrame(
        [
            ["Population / Context", "Road links or road networks used for traffic assignment, link impedance or assignment-compatible link travel-time modelling."],
            ["Intervention / Phenomenon", "New or substantively modified BPR/VDF/link performance/road impedance function or modelling framework."],
            ["Comparator", "Conventional BPR, alternative VDF families, baseline calibrated functions or theoretical benchmark models."],
            ["Outcomes", "Function form, parameters/variables, capacity or VOC treatment, validation, transferability, environmental applicability and limitations."],
            ["Study design", "Original road-traffic function-development studies; supporting method evidence and contextual sources retained separately."],
            ["Primary synthesis", "Confirmed include_core_A_original_method studies only."],
            ["Supporting layers", "Core B for validation/comparison; structured secondary for descriptive comparison; contextual sources for history only."],
        ],
        columns=["element", "operational_definition"],
    )
    picos.to_csv(PICOS_TABLE, index=False, encoding="utf-8-sig")

    claims = pd.DataFrame(
        [
            ["Database records identified", "2,367", "prisma_manuscript_stage_counts_prisma_v2.csv", "verified_existing_prisma_v2", "Methods / PRISMA"],
            ["Duplicates removed", "1,005", "prisma_manuscript_stage_counts_prisma_v2.csv", "verified_existing_prisma_v2", "Methods / PRISMA"],
            ["Unique records screened", "1,362", "prisma_manuscript_stage_counts_prisma_v2.csv", "verified_existing_prisma_v2", "Methods / PRISMA"],
            ["Lead-reviewer reported full-text decisions migrated", str(len(human_register)), HUMAN_REGISTER.name, "registered", "Methods / PRISMA"],
            ["Additional distinct Markdown studies needing lead-reviewer decision", str(pending_added_studies), MERGED_REGISTER.name, "pending_decision", "Methods / PRISMA"],
            ["Assembled full-text report records", str(len(merged)), MERGED_REGISTER.name, "registered", "Methods / working PRISMA flow"],
            ["Main-database route reports in assembled register", str(identification_counts.get("main_database_search", 0)), MERGED_REGISTER.name, "registered", "Methods / working PRISMA flow"],
            ["Supplementary route reports in assembled register", str(identification_counts.get("supplementary_recovery", 0)), SUPPLEMENTARY_REGISTER.name, "registered", "Methods / working PRISMA flow"],
            ["Confirmed duplicate report copies not counted independently", str(known_duplicates_in_register), MANUSCRIPT_DUPLICATE_ADDENDUM.name, "verified", "Methods / working PRISMA flow"],
            ["Language exclusions recorded across all routes", str(len(language)), LANGUAGE.name, "protocol_applied", "Methods / working PRISMA flow"],
            ["Working unique study identities after duplicate handling", str(unique_studies), MERGED_REGISTER.name, "working_count", "Methods only; not final included studies"],
            ["Current protocol-reconciled Core A working set from the migrated 226", str(len(core)), CORE_A_MATRIX.name, "working_not_final", "Not for final Results until extraction confirmed"],
            ["Current Core A working set with local Markdown evidence source", str(core_access_counts.get("local_pdf_markdown_available", 0)), CORE_A_MATRIX.name, "working_not_final", "Extraction planning only"],
            ["Current Core A working set read online without archived Markdown", str(core_access_counts.get("online_read_by_lead_reviewer_not_archived", 0)), CORE_A_MATRIX.name, "working_not_final", "Extraction planning only"],
            ["Final Core A included studies", "", CORE_A_MATRIX.name, "not_yet_available", "Do not claim yet"],
        ],
        columns=["claim", "current_value", "evidence_file", "claim_status", "permitted_manuscript_use"],
    )
    claims.to_csv(CLAIM_AUDIT, index=False, encoding="utf-8-sig")

    flow = f"""# PRISMA Manuscript-Stage Flow Draft

This flow reflects the reconciled manuscript-stage register. Final Core A
inclusion remains pending lead-reviewer decisions for added reports and
function-level extraction confirmation.

```mermaid
flowchart TD
  A["Records identified from five formal databases<br/>n = 2,367"]
  B["Duplicates removed<br/>n = 1,005"]
  C["Unique main-database records screened<br/>n = 1,362"]
  X["Record-stage exclusions / reports not sought<br/>n = pending final screening reconciliation"]
  M["Main-database route reports registered for full-text stage<br/>n = {identification_counts.get('main_database_search', 0)}<br/>(migrated assessments {human_route_counts.get('main_database_search', 0)}; added Markdown records {added_route_counts.get('main_database_search', 0)})"]
  S["Supplementary/external route reports registered for full-text stage<br/>n = {identification_counts.get('supplementary_recovery', 0)}<br/>(migrated assessments {human_route_counts.get('supplementary_recovery', 0)}; added Markdown records {added_route_counts.get('supplementary_recovery', 0)})"]
  F["Assembled full-text report records<br/>n = {len(merged)}"]
  G["Confirmed duplicate report copies retained but not counted separately<br/>n = {known_duplicates_in_register}"]
  H["Working unique study identities after confirmed duplicate handling<br/>n = {unique_studies}<br/>before final eligibility confirmation"]
  L["Language exclusions represented in full-text register<br/>n = {language_in_register}"]
  L0["Additional language exclusion before report retrieval<br/>n = {language_outside_register}<br/>(logged outside full-text assessed register)"]
  R["Reports sought but not retrieved after online-reading reconciliation<br/>n = {len(still_not_retrieved)}<br/>(outside assessed register)"]
  P["Added distinct Markdown studies awaiting evidence-layer decision<br/>n = {pending_added_studies}"]
  I["Current Core A working set from migrated decisions<br/>n = {len(core)}<br/>pending function-level evidence confirmation"]
  J["Final Core A model synthesis<br/>n = pending"]
  A --> B --> C --> M
  C -. final exclusion accounting pending .-> X
  M --> F
  S --> F
  F --> G --> H
  F -. language boundary .-> L
  L0 -. logged protocol exclusion .-> J
  R -. not assessed .-> J
  H --> P
  H --> I
  P --> J
  I --> J
```
"""
    FLOW_DRAFT.write_text(flow, encoding="utf-8")

    source_checksums_after = {
        str(path.relative_to(ROOT)): sha256(path)
        for path in source_audit_paths
    }
    unchanged = source_checksums_before == source_checksums_after
    unresolved = int((merged["potential_unresolved_duplicate_flag"] != "").sum())
    now = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    validation = f"""# Full-Text and PRISMA Manuscript-Stage Reconciliation Validation

- Generated at: `{now}`
- Status: `{"PASS_WITH_PENDING_DECISIONS" if unresolved == 0 else "REQUIRES_DUPLICATE_AUDIT"}`
- This stage registers reported full-text decisions and prepares extraction; it does **not** generate a final Core A included count.

## Source Integrity

| Check | Result |
| --- | --- |
| Source artifacts unchanged after register generation | {"PASS" if unchanged else "FAIL"} |
| Migrated lead-reviewer reported assessments equal 226 | {"PASS" if len(human_register) == 226 else "FAIL"} |
| Local Markdown subset remains 92 reports | {"PASS" if len(queue) == 92 else "FAIL"} |
| Additional Markdown report records outside migrated register equal 15 | {"PASS" if len(additions) == 15 else "FAIL"} |
| Newly confirmed manuscript-stage duplicate addendum recorded | PASS (`DUP004_TESTING_NEW_VDF_2023`) |
| Assembled report records equal 241 | {"PASS" if len(merged) == 241 else "FAIL"} |
| Confirmed duplicate report copies in register equal 4 | {"PASS" if known_duplicates_in_register == 4 else "FAIL"} |
| All recorded language exclusions remain traceable as 16 | {"PASS" if len(language) == 16 else "FAIL"} |
| Language exclusions in assembled full-text register equal 15 | {"PASS" if language_in_register == 15 else "FAIL"} |
| Confirmation queue tasks equal 100 | {"PASS" if len(confirmation_queue) == 100 else "FAIL"} |
| Potential unresolved duplicate records identified | {unresolved} |

## Current Reconciliation

| Item | Records / studies | Interpretation |
| --- | ---: | --- |
| Report records assembled for manuscript-stage full-text register | {len(merged)} | Before confirmed duplicate copy consolidation. |
| Main-database route records in assembled register | {identification_counts.get("main_database_search", 0)} | Linked to formal deduplicated database records. |
| Supplementary/external route records in assembled register | {identification_counts.get("supplementary_recovery", 0)} | Retained with separate provenance. |
| Unique study identities after confirmed duplicate resolution | {unique_studies} | Working count; final eligibility is not complete. |
| Reported Core A decisions in migrated 226 before protocol reconciliation | {int((human_register["lead_reviewer_reported_full_text_decision"] == CORE_A).sum())} | Preserves the lead-reviewer reported decision. |
| Non-English records represented and excluded within assembled full-text register | {language_in_register} | English-only synthesis boundary; the remaining recorded language exclusion occurred before retrieval and is not a full-text assessed report. |
| All recorded language exclusions across routes | {len(language)} | Maintained in the language exclusion log. |
| Current unique English Core A working set from migrated decisions | {len(core)} | Pending function-level evidence extraction confirmation. |
| Current working Core A studies with local Markdown source | {core_access_counts.get("local_pdf_markdown_available", 0)} | Can be populated from archived evidence with lead-reviewer confirmation. |
| Current working Core A studies read online without local Markdown | {core_access_counts.get("online_read_by_lead_reviewer_not_archived", 0)} | Require lead-reviewer online evidence note; not excluded due to file storage. |
| Added distinct Markdown studies requiring lead-reviewer full-text role confirmation | {pending_added_studies} | May change final Core A count. |

## Required Before Manuscript Results

- Complete `lead_reviewer_reason`, evidence location and final confirmation fields for migrated decisions used in the manuscript.
- Decide the evidence layer for the {pending_added_studies} additional distinct Markdown studies; the additional duplicate copy is already resolved.
- Complete structural-family and function-level extraction for every retained Core A study, including online-only studies.
- Work through `data/extracted/prisma_v2/lead_reviewer_next_confirmation_queue_prisma_v2.csv` ({len(confirmation_queue)} tasks) without treating its unconfirmed fields as Results.
- Recalculate the PRISMA flow and final Core A included count only after these fields are confirmed.

## Source Checksums

"""
    for path, digest in source_checksums_before.items():
        validation += f"- `{path}`: `{digest}` (unchanged: `{'yes' if digest == source_checksums_after[path] else 'no'}`)\n"
    VALIDATION.write_text(validation, encoding="utf-8")

    print(f"migrated_full_text_records={len(human_register)}")
    print(f"additional_markdown_pending={len(additions)}")
    print(f"additional_distinct_studies_pending={pending_added_studies}")
    print(f"assembled_report_records={len(merged)}")
    print(f"confirmed_duplicate_copies={known_duplicates_in_register}")
    print(f"unique_study_identities_working={unique_studies}")
    print(f"reported_core_A_before_reconciliation={(human_register['lead_reviewer_reported_full_text_decision'] == CORE_A).sum()}")
    print(f"current_core_A_working_set={len(core)}")
    print(f"lead_reviewer_confirmation_queue_tasks={len(confirmation_queue)}")
    print(f"potential_unresolved_duplicate_records={unresolved}")
    print(f"validation={VALIDATION}")


if __name__ == "__main__":
    main()
