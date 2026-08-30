#!/usr/bin/env python3
"""Build a study-level full-text retrieval queue for core BPR/VDF candidates.

This script collapses current assistant core title/abstract candidates into a
study-level retrieval queue while preserving all duplicate/source provenance.
It does not create final PRISMA included counts.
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

CORE_MATRIX = PROCESSED / "core_candidate_reviewer_matrix_prisma_v2.csv"
STUDY_QUEUE_CSV = PROCESSED / "core_unique_full_text_retrieval_queue_prisma_v2.csv"
STUDY_QUEUE_XLSX = PROCESSED / "core_unique_full_text_retrieval_queue_prisma_v2.xlsx"
DUPLICATE_LOG_CSV = LOGS / "core_full_text_duplicate_resolution_log_prisma_v2.csv"
SUMMARY_CSV = TABLES / "core_unique_full_text_retrieval_summary.csv"
VALIDATION_MD = LOGS / "core_unique_full_text_retrieval_validation.md"


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", clean(text).lower()).strip()


def split_values(text: str) -> list[str]:
    pieces = re.split(r"[;|]", clean(text))
    return [p.strip() for p in pieces if p.strip()]


def unique_join(values: list[str]) -> str:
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


def doi_norm(text: str) -> str:
    text = clean(text).lower()
    if not text:
        return ""
    text = re.sub(r"^https?://(dx\.)?doi\.org/", "", text)
    return text.strip().rstrip(".")


def count_sources(row: pd.Series) -> int:
    database_count = len(split_values(row.get("database", "")))
    source_count = len(split_values(row.get("source_file", "")))
    return max(database_count, source_count, 1)


def primary_score(row: pd.Series) -> tuple[int, int, int, int, str]:
    doi_score = 100 if doi_norm(row.get("doi", "")) else 0
    pool_score = 20 if row.get("assistant_screening_pool", "") == "manual_database_search" else 0
    source_score = count_sources(row) * 10
    abstract_score = min(len(clean(row.get("abstract", ""))) // 250, 10)
    return (doi_score + pool_score + source_score + abstract_score, doi_score, source_score, abstract_score, row.get("review_record_id", ""))


def choose_primary(group: pd.DataFrame) -> pd.Series:
    ranked = group.copy()
    ranked["_primary_score_tuple"] = ranked.apply(primary_score, axis=1)
    ranked = ranked.sort_values("_primary_score_tuple", ascending=False)
    return ranked.iloc[0]


def aggregate_group(study_n: int, group_key: str, group: pd.DataFrame, reviewed_at: str) -> dict[str, str]:
    primary = choose_primary(group)
    record_ids = [clean(v) for v in group["review_record_id"].tolist()]
    duplicate_count = len(group)
    decisions = group["assistant_title_abstract_final_decision"].astype(str).tolist()
    if "include_core_A_original_method" in decisions:
        study_decision = "include_core_A_original_method"
    else:
        study_decision = "include_core_B_method_evidence"

    primary_priority = clean(primary.get("full_text_priority_reviewed", ""))
    if duplicate_count > 1:
        full_text_action = "retrieve_primary_full_text_then_verify_duplicate_records"
        study_priority = "FT2_retrieve_and_merge_duplicate_records"
    elif study_decision == "include_core_A_original_method":
        full_text_action = "retrieve_full_text_for_core_method_evolution"
        study_priority = primary_priority or "FT1_retrieve_for_core_method_evolution"
    else:
        full_text_action = "retrieve_full_text_for_method_evidence"
        study_priority = primary_priority or "FT2_retrieve_for_method_evidence"

    all_databases: list[str] = []
    all_files: list[str] = []
    all_dois: list[str] = []
    all_pools: list[str] = []
    for _, row in group.iterrows():
        all_databases.extend(split_values(row.get("database", "")))
        all_files.extend(split_values(row.get("source_file", "")))
        all_pools.append(clean(row.get("assistant_screening_pool", "")))
        doi = doi_norm(row.get("doi", ""))
        if doi:
            all_dois.append(doi)

    row = {
        "study_id": f"BPRVDF_STUDY_{study_n:04d}",
        "study_group_key": group_key,
        "primary_review_record_id": clean(primary.get("review_record_id", "")),
        "duplicate_record_count": str(duplicate_count),
        "duplicate_record_ids": "; ".join(record_ids),
        "duplicate_resolution_status": "study_level_grouped_for_full_text_retrieval_unverified",
        "assistant_study_level_decision": study_decision,
        "assistant_study_level_status": "assistant_study_level_unverified",
        "full_text_retrieval_priority": study_priority,
        "full_text_retrieval_action": full_text_action,
        "full_text_retrieval_reason": (
            "duplicate title group requires one primary full text plus duplicate verification"
            if duplicate_count > 1
            else clean(primary.get("full_text_priority_reason_reviewed", ""))
        ),
        "primary_title": clean(primary.get("title", "")),
        "primary_authors": clean(primary.get("authors", "")),
        "primary_year": clean(primary.get("year", "")),
        "primary_venue": clean(primary.get("venue", "")),
        "primary_doi": doi_norm(primary.get("doi", "")),
        "all_known_dois": unique_join(all_dois),
        "source_pools": unique_join(all_pools),
        "source_databases": unique_join(all_databases),
        "source_files": unique_join(all_files),
        "method_contribution_primary_reviewed": clean(primary.get("method_contribution_primary_reviewed", "")),
        "method_contribution_dimensions_reviewed": unique_join(group["method_contribution_dimensions_reviewed"].tolist()),
        "function_family_reviewed": unique_join(group["function_family_reviewed"].tolist()),
        "road_environment_reviewed": unique_join(group["road_environment_reviewed"].tolist()),
        "data_source_type_reviewed": unique_join(group["data_source_type_reviewed"].tolist()),
        "evaluation_metrics_or_focus_reviewed": unique_join(group["evaluation_metrics_or_focus_reviewed"].tolist()),
        "bpr_vdf_modification_or_improvement_signal": clean(primary.get("bpr_vdf_modification_or_improvement_signal", "")),
        "application_only_risk_reviewed": clean(primary.get("application_only_risk_reviewed", "")),
        "evidence_terms_from_title_abstract_keywords_reviewed": unique_join(
            group["evidence_terms_from_title_abstract_keywords_reviewed"].tolist()
        ),
        "assistant_study_reviewer_note": (
            f"Study-level full-text retrieval group from {duplicate_count} record(s). "
            f"Primary record selected by DOI/source/abstract completeness: {clean(primary.get('review_record_id', ''))}. "
            f"Decision remains assistant-unverified."
        ),
        "assistant_study_reviewer_by": "ai_screening_assistant",
        "assistant_study_reviewer_model_or_tool": "codex",
        "assistant_study_reviewer_reviewed_at": reviewed_at,
        "full_text_status": "not_retrieved",
        "full_text_expected_input_folder": "data/full_text/",
        "pdf_file_path": "",
        "markdown_file_path": "",
        "full_text_source": "",
        "full_text_retrieval_notes": "",
        "full_text_eligibility_decision": "",
        "full_text_eligibility_reason": "",
        "full_text_reviewed_by": "",
        "full_text_reviewed_at": "",
        "primary_abstract": clean(primary.get("abstract", "")),
        "primary_keywords": clean(primary.get("keywords", "")),
        "human_verified_study_decision": "",
        "human_verified_study_reason": "",
        "human_verified_study_by": "",
        "human_verified_study_at": "",
        "human_study_override_notes": "",
    }
    return row


def build_queue() -> tuple[pd.DataFrame, pd.DataFrame]:
    df = pd.read_csv(CORE_MATRIX, dtype=str).fillna("")
    if "possible_duplicate_title_key" in df.columns:
        df["study_group_key"] = df["possible_duplicate_title_key"].where(
            df["possible_duplicate_title_key"].astype(str).str.strip().ne(""),
            df["title"].map(norm_title),
        )
    else:
        df["study_group_key"] = df["title"].map(norm_title)
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows: list[dict[str, str]] = []
    duplicate_rows: list[dict[str, str]] = []
    for study_n, (group_key, group) in enumerate(df.groupby("study_group_key", sort=True), start=1):
        group = group.copy()
        rows.append(aggregate_group(study_n, group_key, group, reviewed_at))
    queue = pd.DataFrame(rows)

    primary_by_key = queue.set_index("study_group_key")["primary_review_record_id"].to_dict()
    study_id_by_key = queue.set_index("study_group_key")["study_id"].to_dict()
    duplicate_count_by_key = queue.set_index("study_group_key")["duplicate_record_count"].to_dict()
    for _, row in df.iterrows():
        group_key = clean(row.get("study_group_key", ""))
        duplicate_rows.append(
            {
                "study_id": study_id_by_key.get(group_key, ""),
                "study_group_key": group_key,
                "review_record_id": clean(row.get("review_record_id", "")),
                "is_primary_record": "yes" if clean(row.get("review_record_id", "")) == primary_by_key.get(group_key, "") else "no",
                "duplicate_record_count": duplicate_count_by_key.get(group_key, "1"),
                "title": clean(row.get("title", "")),
                "doi": clean(row.get("doi", "")),
                "database": clean(row.get("database", "")),
                "source_file": clean(row.get("source_file", "")),
                "assistant_title_abstract_final_decision": clean(row.get("assistant_title_abstract_final_decision", "")),
                "full_text_priority_reviewed": clean(row.get("full_text_priority_reviewed", "")),
                "duplicate_resolution_note": "preserved as provenance; retrieve primary record first" if duplicate_count_by_key.get(group_key, "1") != "1" else "unique title group",
            }
        )
    duplicate_log = pd.DataFrame(duplicate_rows)
    return queue, duplicate_log


def build_summary(queue: pd.DataFrame, duplicate_log: pd.DataFrame) -> pd.DataFrame:
    rows = [
        {"metric": "record_level_core_candidates", "records": len(duplicate_log)},
        {"metric": "study_level_core_retrieval_candidates", "records": len(queue)},
        {
            "metric": "records_collapsed_as_duplicate_title_groups",
            "records": int(len(duplicate_log) - len(queue)),
        },
        {
            "metric": "study_groups_with_duplicate_records",
            "records": int(queue["duplicate_record_count"].astype(int).gt(1).sum()),
        },
    ]
    for col in [
        "assistant_study_level_decision",
        "full_text_retrieval_priority",
        "source_pools",
        "method_contribution_primary_reviewed",
        "application_only_risk_reviewed",
    ]:
        for value, count in sorted(Counter(queue[col]).items()):
            rows.append({"metric": f"{col}:{value}", "records": count})
    rows.append({"metric": "final_human_verified_counts_generated", "records": 0})
    return pd.DataFrame(rows)


def write_outputs(queue: pd.DataFrame, duplicate_log: pd.DataFrame) -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    queue.to_csv(STUDY_QUEUE_CSV, index=False)
    duplicate_log.to_csv(DUPLICATE_LOG_CSV, index=False)
    summary = build_summary(queue, duplicate_log)
    summary.to_csv(SUMMARY_CSV, index=False)
    with pd.ExcelWriter(STUDY_QUEUE_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "Study-level full-text retrieval queue for assistant core BPR/VDF candidates."},
                {"item": "status", "value": "assistant_study_level_unverified; not final PRISMA included studies."},
                {"item": "record_level_core_candidates", "value": str(len(duplicate_log))},
                {"item": "study_level_core_retrieval_candidates", "value": str(len(queue))},
                {"item": "human_verified_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        queue.to_excel(writer, sheet_name="study_level_retrieval_queue", index=False)
        duplicate_log[duplicate_log["duplicate_record_count"].astype(int).gt(1)].to_excel(
            writer, sheet_name="duplicate_resolution_log", index=False
        )
        queue[queue["full_text_retrieval_priority"].str.startswith("FT1")].to_excel(
            writer, sheet_name="FT1_core_methods", index=False
        )
        queue[~queue["full_text_retrieval_priority"].str.startswith("FT1")].to_excel(
            writer, sheet_name="FT2_method_or_duplicates", index=False
        )
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions


def validate(queue: pd.DataFrame, duplicate_log: pd.DataFrame) -> None:
    errors: list[str] = []
    current_record_n = len(pd.read_csv(CORE_MATRIX, dtype=str).fillna(""))
    if len(duplicate_log) != current_record_n:
        errors.append(f"duplicate log rows {len(duplicate_log)} != current core matrix records {current_record_n}")
    if len(queue) > len(duplicate_log):
        errors.append("study queue has more rows than record-level duplicate log")
    if queue["study_id"].duplicated().any():
        errors.append("study_id is not unique")
    if queue["primary_review_record_id"].astype(str).str.strip().eq("").any():
        errors.append("blank primary_review_record_id found")
    if not set(queue["assistant_study_level_decision"]).issubset(
        {"include_core_A_original_method", "include_core_B_method_evidence"}
    ):
        errors.append("invalid assistant_study_level_decision found")
    human_cols = [
        "pdf_file_path",
        "markdown_file_path",
        "full_text_source",
        "full_text_retrieval_notes",
        "full_text_eligibility_decision",
        "full_text_eligibility_reason",
        "full_text_reviewed_by",
        "full_text_reviewed_at",
        "human_verified_study_decision",
        "human_verified_study_reason",
        "human_verified_study_by",
        "human_verified_study_at",
        "human_study_override_notes",
    ]
    for col in human_cols:
        if queue[col].astype(str).str.strip().any():
            errors.append(f"{col} is not blank")
    collapsed_n = int(len(duplicate_log) - len(queue))
    duplicate_group_n = int(queue["duplicate_record_count"].astype(int).gt(1).sum())
    lines = [
        "# Core Unique Full-Text Retrieval Validation",
        "",
        f"- Record-level assistant core candidates: {len(duplicate_log)}",
        f"- Study-level full-text retrieval candidates: {len(queue)}",
        f"- Records collapsed through duplicate-title grouping: {collapsed_n}",
        f"- Study groups with duplicate records: {duplicate_group_n}",
        f"- Core A study-level candidates: {int(queue['assistant_study_level_decision'].eq('include_core_A_original_method').sum())}",
        f"- Core B study-level candidates: {int(queue['assistant_study_level_decision'].eq('include_core_B_method_evidence').sum())}",
        f"- Workbook: `{STUDY_QUEUE_XLSX.relative_to(PROJECT_ROOT)}`",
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
                "- All current assistant core records are represented in the duplicate/provenance log.",
                "- Study-level queue has unique study IDs and primary records.",
                "- Duplicate records are preserved as provenance rather than silently removed.",
                "- Human verification fields remain blank.",
                "- No final included counts are generated.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("core full-text retrieval queue validation failed: " + "; ".join(errors))


def run() -> None:
    queue, duplicate_log = build_queue()
    write_outputs(queue, duplicate_log)
    validate(queue, duplicate_log)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
