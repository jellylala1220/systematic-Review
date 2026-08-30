#!/usr/bin/env python3
"""Generate method-evolution overview tables from the PRISMA v2 extraction matrix."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXTRACTED = PROJECT_ROOT / "data" / "extracted" / "prisma_v2"
TABLES = PROJECT_ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"

MATRIX_CSV = EXTRACTED / "method_evolution_extraction_matrix_prisma_v2.csv"
TIMELINE_CSV = TABLES / "method_evolution_timeline_prisma_v2.csv"
FAMILY_COVERAGE_CSV = TABLES / "method_family_coverage_from_core_prisma_v2.csv"
CONTRIBUTION_DECADE_CSV = TABLES / "method_contribution_by_decade_prisma_v2.csv"
RELATION_CONTRIBUTION_CSV = TABLES / "bpr_vdf_relation_by_contribution_prisma_v2.csv"
VALIDATION_MD = LOGS / "method_evolution_overview_validation_prisma_v2.md"


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def split_labels(value: str) -> list[str]:
    labels = [clean(piece) for piece in clean(value).split(";")]
    return [label for label in labels if label]


def decade(year: str) -> str:
    try:
        y = int(float(clean(year)))
    except ValueError:
        return "year_unknown"
    return f"{(y // 10) * 10}s"


def build_tables() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    matrix = pd.read_csv(MATRIX_CSV, dtype=str).fillna("")
    matrix["_year_num"] = pd.to_numeric(matrix["year"], errors="coerce")
    timeline_cols = [
        "study_id",
        "primary_review_record_id",
        "year",
        "title",
        "assistant_study_level_decision",
        "core_tier_prefill",
        "extraction_priority",
        "bpr_vdf_relation_prefill",
        "method_contribution_prefill",
        "function_family_prefill",
        "modified_components_prefill",
        "road_environment_prefill",
        "data_source_type_prefill",
        "evidence_confidence",
        "duplicate_record_count",
        "source_databases",
    ]
    timeline = (
        matrix.sort_values(["_year_num", "study_id"], na_position="last")[timeline_cols]
        .reset_index(drop=True)
    )

    family_rows: list[dict[str, str | int]] = []
    for _, row in matrix.iterrows():
        for family in split_labels(row.get("function_family_prefill", "")):
            family_rows.append(
                {
                    "function_family": family,
                    "study_id": row.get("study_id", ""),
                    "year": row.get("year", ""),
                    "decade": decade(row.get("year", "")),
                    "core_tier_prefill": row.get("core_tier_prefill", ""),
                    "method_contribution_prefill": row.get("method_contribution_prefill", ""),
                    "bpr_vdf_relation_prefill": row.get("bpr_vdf_relation_prefill", ""),
                    "title": row.get("title", ""),
                }
            )
    family_long = pd.DataFrame(family_rows)
    family_summary = (
        family_long.groupby(["function_family", "decade"], dropna=False)
        .agg(studies=("study_id", "nunique"))
        .reset_index()
        .sort_values(["function_family", "decade"])
    )

    contribution = matrix.copy()
    contribution["decade"] = contribution["year"].map(decade)
    contribution_by_decade = (
        contribution.groupby(["decade", "method_contribution_prefill", "core_tier_prefill"], dropna=False)
        .agg(studies=("study_id", "nunique"))
        .reset_index()
        .sort_values(["decade", "method_contribution_prefill", "core_tier_prefill"])
    )
    relation_by_contribution = (
        matrix.groupby(["bpr_vdf_relation_prefill", "method_contribution_prefill"], dropna=False)
        .agg(studies=("study_id", "nunique"))
        .reset_index()
        .sort_values(["bpr_vdf_relation_prefill", "method_contribution_prefill"])
    )
    return timeline, family_summary, contribution_by_decade, relation_by_contribution


def write_outputs() -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    timeline, family_summary, contribution_by_decade, relation_by_contribution = build_tables()
    timeline.to_csv(TIMELINE_CSV, index=False)
    family_summary.to_csv(FAMILY_COVERAGE_CSV, index=False)
    contribution_by_decade.to_csv(CONTRIBUTION_DECADE_CSV, index=False)
    relation_by_contribution.to_csv(RELATION_CONTRIBUTION_CSV, index=False)
    validate(timeline, family_summary, contribution_by_decade, relation_by_contribution)


def validate(
    timeline: pd.DataFrame,
    family_summary: pd.DataFrame,
    contribution_by_decade: pd.DataFrame,
    relation_by_contribution: pd.DataFrame,
) -> None:
    matrix = pd.read_csv(MATRIX_CSV, dtype=str).fillna("")
    errors: list[str] = []
    if len(timeline) != len(matrix):
        errors.append(f"timeline rows {len(timeline)} != matrix rows {len(matrix)}")
    for name, df in [
        ("family_summary", family_summary),
        ("contribution_by_decade", contribution_by_decade),
        ("relation_by_contribution", relation_by_contribution),
    ]:
        if df.empty:
            errors.append(f"{name} is empty")
    family_counter = Counter()
    for value in matrix["function_family_prefill"]:
        family_counter.update(split_labels(value))
    lines = [
        "# Method Evolution Overview Validation",
        "",
        f"- Timeline rows: {len(timeline)}",
        f"- Family coverage rows: {len(family_summary)}",
        f"- Contribution-by-decade rows: {len(contribution_by_decade)}",
        f"- BPR/VDF relation-by-contribution rows: {len(relation_by_contribution)}",
        f"- Distinct function-family labels: {len(family_counter)}",
        f"- Timeline table: `{TIMELINE_CSV.relative_to(PROJECT_ROOT)}`",
        f"- Family coverage table: `{FAMILY_COVERAGE_CSV.relative_to(PROJECT_ROOT)}`",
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
                "- Overview tables are derived from the current metadata-prefilled extraction matrix.",
                "- Tables are for method-evolution planning and do not replace full-text extraction.",
                "- No final included counts are generated.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("method evolution overview validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    write_outputs()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
