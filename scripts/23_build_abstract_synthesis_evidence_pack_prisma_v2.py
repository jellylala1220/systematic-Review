#!/usr/bin/env python3
"""Build abstract-level synthesis evidence pack for BPR/VDF PRISMA v2.

This evidence pack supports Transport Reviews-style writing by turning the
AI-assisted core screening outputs into traceable synthesis tables. It is not a
full-text synthesis and does not generate final PRISMA included counts.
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
DRAFTS = PROJECT_ROOT / "outputs" / "drafts"

CORE_METHOD = EXTRACTED / "core_abstract_method_review_matrix_prisma_v2.csv"
SATURATION = TABLES / "method_family_saturation_audit_prisma_v2.csv"
MEMBERS = LOGS / "method_family_saturation_members_prisma_v2.csv"
ELIGIBILITY = PROJECT_ROOT / "data" / "processed" / "prisma_v2" / "full_text_eligibility_worklist_prisma_v2.csv"
NEAR_DUPLICATES = LOGS / "core_near_duplicate_audit_prisma_v2.csv"

TAXONOMY_CSV = TABLES / "abstract_synthesis_taxonomy_table_prisma_v2.csv"
DECADE_FAMILY_CSV = TABLES / "abstract_synthesis_decade_family_matrix_prisma_v2.csv"
DIFFERENCE_CSV = TABLES / "abstract_synthesis_method_difference_matrix_prisma_v2.csv"
CLAIMS_CSV = TABLES / "abstract_synthesis_current_status_claims_prisma_v2.csv"
AGENDA_CSV = TABLES / "abstract_synthesis_future_agenda_prisma_v2.csv"
WORKBOOK_XLSX = TABLES / "abstract_synthesis_evidence_pack_prisma_v2.xlsx"
DRAFT_MD = DRAFTS / "abstract_synthesis_evidence_pack_prisma_v2.md"
VALIDATION_MD = LOGS / "abstract_synthesis_evidence_pack_validation_prisma_v2.md"

STATUS = "ai_abstract_synthesis_unverified"


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def decade(year: str) -> str:
    try:
        y = int(float(year))
    except Exception:
        return "unknown"
    return f"{(y // 10) * 10}s"


def reps(df: pd.DataFrame, limit: int = 8) -> str:
    if df.empty:
        return ""
    tmp = df.copy()
    rank = {"high": 0, "medium": 1, "low": 2}
    if "core_audit_confidence" in tmp.columns:
        tmp["_rank"] = tmp["core_audit_confidence"].map(rank).fillna(9)
    else:
        tmp["_rank"] = 9
    tmp["_year"] = pd.to_numeric(tmp["year"], errors="coerce").fillna(9999)
    tmp = tmp.sort_values(["_rank", "_year", "primary_review_record_id"]).head(limit)
    return " | ".join(
        f"{row.get('primary_review_record_id','')} ({row.get('year','')}): {row.get('title','')}"
        for row in tmp.to_dict("records")
    )


def ids(df: pd.DataFrame, limit: int = 20) -> str:
    return ";".join(df["primary_review_record_id"].astype(str).drop_duplicates().head(limit).tolist())


def year_span(df: pd.DataFrame) -> tuple[str, str]:
    years = pd.to_numeric(df["year"], errors="coerce").dropna()
    if years.empty:
        return "", ""
    return str(int(years.min())), str(int(years.max()))


def build_taxonomy(core: pd.DataFrame, members: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (family_id, family_label, novelty), part in members.groupby(
        ["family_id", "family_label", "bpr_vdf_method_novelty_level"], dropna=False
    ):
        matched_ids = part["primary_review_record_id"].drop_duplicates().tolist()
        core_part = core[core["primary_review_record_id"].isin(matched_ids)].copy()
        earliest, latest = year_span(core_part)
        rows.append(
            {
                "family_id": family_id,
                "family_label": family_label,
                "method_novelty_level": novelty,
                "n_unique_core_records": core_part["primary_review_record_id"].nunique(),
                "n_core_A": int(core_part["assistant_abstract_core_decision"].eq("include_core_A_original_method").sum()),
                "n_core_B": int(core_part["assistant_abstract_core_decision"].eq("include_core_B_method_evidence").sum()),
                "earliest_year": earliest,
                "latest_year": latest,
                "dominant_full_text_priority": most_common(core_part, "full_text_review_priority"),
                "dominant_modification_type": most_common(core_part, "bpr_vdf_modification_type_audit"),
                "representative_records": reps(core_part, 6),
                "evidence_record_ids": ids(core_part),
                "synthesis_status": STATUS,
            }
        )
    return pd.DataFrame(rows).sort_values(["family_id", "method_novelty_level"]).reset_index(drop=True)


def most_common(df: pd.DataFrame, col: str) -> str:
    if df.empty or col not in df.columns:
        return ""
    counts = Counter(clean(v) for v in df[col] if clean(v))
    if not counts:
        return ""
    return counts.most_common(1)[0][0]


def build_decade_family(core: pd.DataFrame, members: pd.DataFrame) -> pd.DataFrame:
    core_decades = core[["primary_review_record_id", "year"]].copy()
    core_decades["decade"] = core_decades["year"].map(decade)
    merged = members.merge(core_decades, on="primary_review_record_id", how="left", suffixes=("", "_core"))
    rows = []
    for (family_id, family_label, dec), part in merged.groupby(["family_id", "family_label", "decade"], dropna=False):
        rows.append(
            {
                "family_id": family_id,
                "family_label": family_label,
                "decade": dec,
                "n_family_record_memberships": part["primary_review_record_id"].nunique(),
                "n_core_A": int(part["assistant_abstract_core_decision"].eq("include_core_A_original_method").sum()),
                "n_core_B": int(part["assistant_abstract_core_decision"].eq("include_core_B_method_evidence").sum()),
                "representative_record_ids": ";".join(part["primary_review_record_id"].drop_duplicates().head(12).tolist()),
                "synthesis_status": STATUS,
            }
        )
    return pd.DataFrame(rows).sort_values(["family_id", "decade"]).reset_index(drop=True)


def build_difference_matrix(core: pd.DataFrame) -> pd.DataFrame:
    rows = []
    exploded = []
    for row in core.to_dict("records"):
        mods = [clean(x) for x in clean(row.get("bpr_vdf_modification_type_audit", "")).split(";") if clean(x)]
        if not mods:
            mods = ["not_explicit_in_metadata"]
        for mod in mods:
            item = dict(row)
            item["modification_dimension"] = mod
            exploded.append(item)
    ex = pd.DataFrame(exploded)
    for mod, part in ex.groupby("modification_dimension", dropna=False):
        earliest, latest = year_span(part)
        rows.append(
            {
                "modification_dimension": mod,
                "n_core_records": part["primary_review_record_id"].nunique(),
                "n_core_A": int(part["assistant_abstract_core_decision"].eq("include_core_A_original_method").sum()),
                "n_core_B": int(part["assistant_abstract_core_decision"].eq("include_core_B_method_evidence").sum()),
                "earliest_year": earliest,
                "latest_year": latest,
                "dominant_novelty_level": most_common(part, "bpr_vdf_method_novelty_level"),
                "dominant_full_text_priority": most_common(part, "full_text_review_priority"),
                "dominant_data_source_signal": most_common(part, "data_source_type_audit"),
                "dominant_application_boundary": most_common(part, "application_boundary_context_audit"),
                "representative_records": reps(part, 8),
                "evidence_record_ids": ids(part),
                "synthesis_status": STATUS,
            }
        )
    return pd.DataFrame(rows).sort_values(["n_core_records", "modification_dimension"], ascending=[False, True]).reset_index(drop=True)


def claim_row(claim_id: str, claim: str, basis: str, df: pd.DataFrame, caveat: str, confidence: str) -> dict[str, object]:
    earliest, latest = year_span(df)
    return {
        "claim_id": claim_id,
        "abstract_level_synthesis_claim": claim,
        "claim_basis": basis,
        "n_supporting_core_records": df["primary_review_record_id"].nunique(),
        "n_core_A": int(df["assistant_abstract_core_decision"].eq("include_core_A_original_method").sum()) if len(df) else 0,
        "n_core_B": int(df["assistant_abstract_core_decision"].eq("include_core_B_method_evidence").sum()) if len(df) else 0,
        "earliest_year": earliest,
        "latest_year": latest,
        "representative_records": reps(df, 8),
        "evidence_record_ids": ids(df, 30),
        "caveat_for_manuscript": caveat,
        "claim_confidence_abstract_level": confidence,
        "synthesis_status": STATUS,
    }


def representative_ids_from_text(values: pd.Series, limit: int = 40) -> str:
    found: list[str] = []
    id_pattern = re.compile(r"\b(?:BPRVDFV2\d+|SUPP\d+)\b")
    for value in values.astype(str):
        for token in id_pattern.findall(value):
            if token not in found:
                found.append(token)
            if len(found) >= limit:
                return ";".join(found)
    return ";".join(found)


def build_claims(core: pd.DataFrame, saturation: pd.DataFrame, near_duplicates: pd.DataFrame) -> pd.DataFrame:
    claims = []
    core_a = core[core["assistant_abstract_core_decision"].eq("include_core_A_original_method")]
    core_b = core[core["assistant_abstract_core_decision"].eq("include_core_B_method_evidence")]
    bpr = core[core["method_family_from_core_queue"].str.contains("original_bpr_or_bpr_based|modified_bpr", case=False, na=False)]
    calibration = core[core["bpr_vdf_method_novelty_level"].eq("N3_calibration_validation_or_comparison")]
    uncertainty = core[core["bpr_vdf_method_novelty_level"].eq("N5_uncertainty_reliability_or_capacity_treatment")]
    equation = core[core["full_text_review_priority"].eq("FT1_extract_exact_equation_and_modified_terms")]
    application_boundary = core[core["full_text_review_priority"].eq("FT4_check_application_boundary_and_generalizability")]
    medium_low = core[core["core_audit_confidence"].isin(["medium", "low"])]
    duplicate_ids = set()
    if not near_duplicates.empty:
        for col in ["record_id_a", "record_id_b"]:
            if col in near_duplicates.columns:
                duplicate_ids.update(clean(v) for v in near_duplicates[col].tolist() if clean(v))
    duplicate_core = core[core["primary_review_record_id"].isin(duplicate_ids)]

    claims.append(
        claim_row(
            "C01",
            "Classic BPR remains the central baseline or reference point for the abstract-level core corpus.",
            "Records mapped to original/static BPR or modified BPR family signals.",
            bpr if not bpr.empty else core,
            "Full text must distinguish baseline use from genuine method contribution.",
            "moderate",
        )
    )
    claims.append(
        claim_row(
            "C02",
            "The core corpus is method-heavy rather than only application-heavy: most Core A records claim new or modified function forms.",
            "Core A and N1_new_or_modified_function_form labels in the method review matrix.",
            core_a,
            "This is abstract-level evidence; equations and novelty must be verified in full text.",
            "moderate",
        )
    )
    claims.append(
        claim_row(
            "C03",
            "Calibration, validation, and comparison form a major secondary evidence stream for BPR/VDF use.",
            "N3 calibration/validation/comparison novelty level.",
            calibration,
            "Local calibration studies should be separated from generalizable method evidence during full-text review.",
            "moderate",
        )
    )
    claims.append(
        claim_row(
            "C04",
            "Recent method evolution appears to expand BPR/VDF around uncertainty, reliability, and capacity treatment.",
            "N5 uncertainty/reliability/capacity-treatment novelty level.",
            uncertainty,
            "Full text must verify whether uncertainty modifies the function itself or only the assignment objective.",
            "moderate",
        )
    )
    claims.append(
        claim_row(
            "C05",
            "A large share of records require exact equation extraction, so final synthesis should be equation-led rather than only topic-led.",
            "FT1 full-text priority assigned for exact equation and modified term extraction.",
            equation,
            "Do not finalize taxonomy until exact equations and modified terms are extracted.",
            "high",
        )
    )
    claims.append(
        claim_row(
            "C06",
            "Application-bound method signals are a small but high-risk subset requiring full-text boundary checks.",
            "FT4 application-bound full-text priority and medium/low confidence flags.",
            pd.concat([application_boundary, medium_low]).drop_duplicates("primary_review_record_id"),
            "These records should not anchor major synthesis claims until full text confirms reusable BPR/VDF method content.",
            "high",
        )
    )
    claims.append(
        {
            "claim_id": "C07",
            "abstract_level_synthesis_claim": "At abstract level, all 11 planned BPR/VDF method families are represented in the AI core corpus.",
            "claim_basis": "Method-family saturation audit over the 11 planned families.",
            "n_supporting_core_records": "",
            "n_core_A": "",
            "n_core_B": "",
            "earliest_year": "",
            "latest_year": "",
            "representative_records": "See method_family_saturation_audit_prisma_v2.xlsx",
            "evidence_record_ids": representative_ids_from_text(
                saturation.get("representative_records_for_full_text_check", pd.Series(dtype=str))
            ),
            "caveat_for_manuscript": "Family assignment is abstract-level and multi-label; full-text verification may narrow family coverage.",
            "claim_confidence_abstract_level": "moderate",
            "synthesis_status": STATUS,
        }
    )
    claims.append(
        claim_row(
            "C08",
            "Near-duplicate title variants and medium/low-confidence records must be resolved before reporting final PRISMA full-text or inclusion counts.",
            "Core near-duplicate audit plus medium/low confidence flags in the method review matrix.",
            pd.concat([duplicate_core, medium_low]).drop_duplicates("primary_review_record_id"),
            "This is a workflow-control claim, not a substantive conclusion about BPR/VDF method evolution.",
            "high",
        )
    )
    return pd.DataFrame(claims)


def build_agenda(core: pd.DataFrame, claims: pd.DataFrame) -> pd.DataFrame:
    items = [
        {
            "agenda_id": "A01",
            "future_agenda_item": "Build an equation-level taxonomy of BPR/VDF variants.",
            "rationale": "FT1 records dominate the full-text priority distribution.",
            "traceable_basis": "Use exact_function_equation_to_extract and bpr_vdf_modified_terms_to_extract in the full-text workbook.",
            "priority": "high",
            "synthesis_status": STATUS,
        },
        {
            "agenda_id": "A02",
            "future_agenda_item": "Separate generalizable calibration evidence from one-off local calibration.",
            "rationale": "Calibration/validation/comparison is a major abstract-level evidence stream.",
            "traceable_basis": "Use N3 records and full-text calibration data/metrics columns.",
            "priority": "high",
            "synthesis_status": STATUS,
        },
        {
            "agenda_id": "A03",
            "future_agenda_item": "Audit uncertainty and reliability papers for whether they change the VDF or only the network equilibrium objective.",
            "rationale": "Uncertainty/reliability/capacity treatment is visible but method role can differ by paper.",
            "traceable_basis": "Use N5 records and full_text_reviewer_question.",
            "priority": "high",
            "synthesis_status": STATUS,
        },
        {
            "agenda_id": "A04",
            "future_agenda_item": "Resolve duplicate title variants before reporting full-text counts.",
            "rationale": "Near-duplicate audit identified possible duplicate groups in the core queue.",
            "traceable_basis": "Use core_near_duplicate_audit_prisma_v2.xlsx and duplicate_check sheet in eligibility workbook.",
            "priority": "high",
            "synthesis_status": STATUS,
        },
        {
            "agenda_id": "A05",
            "future_agenda_item": "Use road environment and data source as cross-cutting synthesis dimensions.",
            "rationale": "Method families overlap heavily; environment/data dimensions may explain why functions diverge.",
            "traceable_basis": "Use road_environment_from_core_queue and data_source_type_audit fields.",
            "priority": "medium",
            "synthesis_status": STATUS,
        },
    ]
    return pd.DataFrame(items)


def build_full_text_retrieval_snapshot(eligibility: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for col in [
        "pdf_file_available",
        "markdown_file_available",
        "full_text_retrieval_status",
        "full_text_eligibility_status",
        "assistant_eligibility_status",
    ]:
        if col not in eligibility.columns:
            continue
        for value, count in Counter(clean(v) for v in eligibility[col]).most_common():
            rows.append(
                {
                    "snapshot_dimension": col,
                    "value": value,
                    "records": count,
                    "synthesis_status": STATUS,
                }
            )
    rows.append(
        {
            "snapshot_dimension": "core_records_in_full_text_worklist",
            "value": "records",
            "records": len(eligibility),
            "synthesis_status": STATUS,
        }
    )
    return pd.DataFrame(rows)


def build_near_duplicate_summary(near_duplicates: pd.DataFrame) -> pd.DataFrame:
    if near_duplicates.empty:
        return pd.DataFrame(
            [
                {
                    "duplicate_audit_metric": "possible_duplicate_pairs",
                    "value": 0,
                    "synthesis_status": STATUS,
                }
            ]
        )
    group_col = "duplicate_group_candidate_id"
    return pd.DataFrame(
        [
            {
                "duplicate_audit_metric": "possible_duplicate_pairs",
                "value": len(near_duplicates),
                "synthesis_status": STATUS,
            },
            {
                "duplicate_audit_metric": "possible_duplicate_groups",
                "value": near_duplicates[group_col].nunique() if group_col in near_duplicates.columns else "",
                "synthesis_status": STATUS,
            },
            {
                "duplicate_audit_metric": "human_verified_duplicate_decisions",
                "value": int(
                    near_duplicates.get("human_duplicate_decision", pd.Series(dtype=str))
                    .astype(str)
                    .str.strip()
                    .ne("")
                    .sum()
                ),
                "synthesis_status": STATUS,
            },
        ]
    )


def build_markdown(
    core: pd.DataFrame,
    taxonomy: pd.DataFrame,
    differences: pd.DataFrame,
    claims: pd.DataFrame,
    agenda: pd.DataFrame,
    near_duplicate_summary: pd.DataFrame,
) -> str:
    lines = [
        "# Abstract-Level Synthesis Evidence Pack",
        "",
        "Status: AI-assisted abstract-level synthesis, unverified by human/full text. Do not report as final PRISMA included evidence.",
        "",
        "## Corpus Snapshot",
        "",
        f"- Study-level core candidates: {len(core)}",
        f"- Core A: {int(core['assistant_abstract_core_decision'].eq('include_core_A_original_method').sum())}",
        f"- Core B: {int(core['assistant_abstract_core_decision'].eq('include_core_B_method_evidence').sum())}",
        f"- Records requiring exact equation extraction: {int(core['full_text_review_priority'].eq('FT1_extract_exact_equation_and_modified_terms').sum())}",
        f"- Medium/low confidence records: {int(core['core_audit_confidence'].isin(['medium','low']).sum())}",
        f"- Possible near-duplicate pairs: {near_duplicate_summary.loc[near_duplicate_summary['duplicate_audit_metric'].eq('possible_duplicate_pairs'), 'value'].iloc[0]}",
        "",
        "## Traceable Claims",
        "",
    ]
    for row in claims.to_dict("records"):
        lines.extend(
            [
                f"### {row['claim_id']}",
                "",
                f"Claim: {row['abstract_level_synthesis_claim']}",
                "",
                f"Basis: {row['claim_basis']}",
                "",
                f"Evidence IDs: {row['evidence_record_ids']}",
                "",
                f"Caveat: {row['caveat_for_manuscript']}",
                "",
            ]
        )
    lines.extend(["## Future Agenda", ""])
    for row in agenda.to_dict("records"):
        lines.append(f"- {row['agenda_id']}: {row['future_agenda_item']} ({row['priority']})")
    lines.append("")
    return "\n".join(lines)


def write_outputs() -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    DRAFTS.mkdir(parents=True, exist_ok=True)

    core = pd.read_csv(CORE_METHOD, dtype=str).fillna("")
    saturation = pd.read_csv(SATURATION, dtype=str).fillna("")
    members = pd.read_csv(MEMBERS, dtype=str).fillna("")
    eligibility = pd.read_csv(ELIGIBILITY, dtype=str).fillna("")
    near_duplicates = pd.read_csv(NEAR_DUPLICATES, dtype=str).fillna("")

    taxonomy = build_taxonomy(core, members)
    decade_family = build_decade_family(core, members)
    differences = build_difference_matrix(core)
    claims = build_claims(core, saturation, near_duplicates)
    agenda = build_agenda(core, claims)
    full_text_snapshot = build_full_text_retrieval_snapshot(eligibility)
    near_duplicate_summary = build_near_duplicate_summary(near_duplicates)
    generated_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    for df in [taxonomy, decade_family, differences, claims, agenda, full_text_snapshot, near_duplicate_summary]:
        df["assistant_synthesis_generated_by"] = "ai_screening_assistant"
        df["assistant_synthesis_model_or_tool"] = "codex"
        df["assistant_synthesis_generated_at"] = generated_at

    taxonomy.to_csv(TAXONOMY_CSV, index=False)
    decade_family.to_csv(DECADE_FAMILY_CSV, index=False)
    differences.to_csv(DIFFERENCE_CSV, index=False)
    claims.to_csv(CLAIMS_CSV, index=False)
    agenda.to_csv(AGENDA_CSV, index=False)
    DRAFT_MD.write_text(
        build_markdown(core, taxonomy, differences, claims, agenda, near_duplicate_summary),
        encoding="utf-8",
    )

    with pd.ExcelWriter(WORKBOOK_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "Abstract-level synthesis evidence pack for BPR/VDF systematic review writing."},
                {"item": "status", "value": f"{STATUS}; no final included counts."},
        {"item": "core_records", "value": str(len(core))},
        {"item": "claims", "value": str(len(claims))},
        {"item": "full_text_records_prepared", "value": str(len(eligibility))},
        {"item": "near_duplicate_pairs", "value": str(len(near_duplicates))},
        {"item": "final_human_verified_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        taxonomy.to_excel(writer, sheet_name="taxonomy", index=False)
        decade_family.to_excel(writer, sheet_name="decade_family", index=False)
        differences.to_excel(writer, sheet_name="method_differences", index=False)
        claims.to_excel(writer, sheet_name="traceable_claims", index=False)
        agenda.to_excel(writer, sheet_name="future_agenda", index=False)
        full_text_snapshot.to_excel(writer, sheet_name="full_text_snapshot", index=False)
        near_duplicate_summary.to_excel(writer, sheet_name="near_duplicates", index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions

    validate(core, taxonomy, decade_family, differences, claims, agenda, eligibility, near_duplicates)


def validate(
    core: pd.DataFrame,
    taxonomy: pd.DataFrame,
    decade_family: pd.DataFrame,
    differences: pd.DataFrame,
    claims: pd.DataFrame,
    agenda: pd.DataFrame,
    eligibility: pd.DataFrame,
    near_duplicates: pd.DataFrame,
) -> None:
    errors = []
    if len(core) != 226:
        errors.append(f"core records {len(core)} != 226")
    if len(eligibility) != len(core):
        errors.append(f"full-text eligibility rows {len(eligibility)} != core records {len(core)}")
    for name, df in [
        ("taxonomy", taxonomy),
        ("decade_family", decade_family),
        ("differences", differences),
        ("claims", claims),
        ("agenda", agenda),
    ]:
        if df.empty:
            errors.append(f"{name} output is empty")
        if "synthesis_status" in df.columns and df["synthesis_status"].ne(STATUS).any():
            errors.append(f"{name} contains non-unverified synthesis status")
    if claims["evidence_record_ids"].astype(str).str.strip().eq("").any():
        errors.append("blank evidence_record_ids in claims")
    for col in [
        "human_verified_method_review_decision",
        "human_verified_method_review_reason",
        "human_verified_method_review_by",
        "human_verified_method_review_at",
        "human_method_review_override_notes",
    ]:
        if col in core.columns and core[col].astype(str).str.strip().ne("").any():
            errors.append(f"human method-review field is not blank: {col}")
    for col in ["pdf_file_available", "markdown_file_available"]:
        if col in eligibility.columns and eligibility[col].astype(str).str.lower().str.strip().eq("yes").any():
            errors.append(f"full-text file availability unexpectedly yes in {col}")
    if "full_text_retrieval_status" in eligibility.columns:
        bad = ~eligibility["full_text_retrieval_status"].astype(str).str.strip().isin({"full_text_not_retrieved", ""})
        if bad.any():
            errors.append("full_text_retrieval_status contains retrieved or unexpected values")
    if "human_duplicate_decision" in near_duplicates.columns and near_duplicates["human_duplicate_decision"].astype(str).str.strip().ne("").any():
        errors.append("human duplicate decisions are not blank")
    missing_outputs = [
        path
        for path in [TAXONOMY_CSV, DECADE_FAMILY_CSV, DIFFERENCE_CSV, CLAIMS_CSV, AGENDA_CSV, WORKBOOK_XLSX, DRAFT_MD]
        if not path.exists()
    ]
    if missing_outputs:
        errors.append("missing output files: " + ", ".join(str(p) for p in missing_outputs))

    lines = [
        "# Abstract Synthesis Evidence Pack Validation",
        "",
        f"- Core records used: {len(core)}",
        f"- Taxonomy rows: {len(taxonomy)}",
        f"- Decade-family rows: {len(decade_family)}",
        f"- Method-difference rows: {len(differences)}",
        f"- Traceable claims: {len(claims)}",
        f"- Future agenda rows: {len(agenda)}",
        f"- Full-text eligibility rows checked: {len(eligibility)}",
        f"- Near-duplicate pairs checked: {len(near_duplicates)}",
        f"- Evidence pack workbook: `{WORKBOOK_XLSX.relative_to(PROJECT_ROOT)}`",
        f"- Draft markdown: `{DRAFT_MD.relative_to(PROJECT_ROOT)}`",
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
                "- Synthesis tables are traceable to core record IDs.",
                "- Claims are labelled as abstract-level AI-unverified synthesis.",
                "- Outputs do not alter PRISMA counts or full-text eligibility decisions.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("abstract synthesis evidence pack validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    write_outputs()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
