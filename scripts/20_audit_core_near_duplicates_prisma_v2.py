#!/usr/bin/env python3
"""Audit possible near-duplicates inside the study-level core queue.

This script does not merge records and does not change PRISMA counts. It
creates an AI-assisted queue of possible duplicate study records for human
verification before final full-text eligibility counts are reported.
"""

from __future__ import annotations

import argparse
import re
from collections import Counter, defaultdict
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXTRACTED = PROJECT_ROOT / "data" / "extracted" / "prisma_v2"
TABLES = PROJECT_ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"

INPUT_CSV = EXTRACTED / "core_abstract_method_review_matrix_prisma_v2.csv"
OUTPUT_CSV = LOGS / "core_near_duplicate_audit_prisma_v2.csv"
OUTPUT_XLSX = LOGS / "core_near_duplicate_audit_prisma_v2.xlsx"
SUMMARY_CSV = TABLES / "core_near_duplicate_audit_summary_prisma_v2.csv"
VALIDATION_MD = LOGS / "core_near_duplicate_audit_validation_prisma_v2.md"


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def normalize_title(title: str) -> str:
    text = clean(title).lower()
    text = re.sub(r"\[[^\]]+\]", " ", text)
    text = re.sub(r"\([^)]*\b(c|copyright|from|in)\b[^)]*\)", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    stop = {
        "the",
        "a",
        "an",
        "and",
        "of",
        "for",
        "to",
        "in",
        "on",
        "with",
        "by",
        "using",
        "based",
        "study",
        "research",
    }
    tokens = [tok for tok in text.split() if tok not in stop]
    return " ".join(tokens)


def ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def year_close(a: str, b: str) -> bool:
    try:
        return abs(int(float(a)) - int(float(b))) <= 1
    except Exception:
        return True


def pair_reason(a: dict[str, str], b: dict[str, str]) -> tuple[str, float]:
    doi_a = clean(a.get("doi", "")).lower()
    doi_b = clean(b.get("doi", "")).lower()
    title_a = normalize_title(a.get("title", ""))
    title_b = normalize_title(b.get("title", ""))
    sim = ratio(title_a, title_b)
    close_year = year_close(a.get("year", ""), b.get("year", ""))

    if doi_a and doi_b and doi_a == doi_b:
        return "same_doi_core_duplicate_candidate", max(sim, 1.0)
    if close_year and sim >= 0.92:
        return "very_high_title_similarity_same_or_adjacent_year", sim
    if close_year and sim >= 0.86:
        return "high_title_similarity_same_or_adjacent_year", sim
    if close_year and min(len(title_a), len(title_b)) >= 35:
        shorter, longer = sorted([title_a, title_b], key=len)
        if shorter and shorter in longer and ratio(shorter, longer[: len(shorter)]) >= 0.75:
            return "title_containment_same_or_adjacent_year", sim
    return "", sim


def connected_components(edges: list[tuple[str, str]]) -> dict[str, str]:
    graph: dict[str, set[str]] = defaultdict(set)
    for a, b in edges:
        graph[a].add(b)
        graph[b].add(a)
    seen: set[str] = set()
    comp_map: dict[str, str] = {}
    comp_i = 0
    for node in sorted(graph):
        if node in seen:
            continue
        comp_i += 1
        stack = [node]
        members = []
        seen.add(node)
        while stack:
            cur = stack.pop()
            members.append(cur)
            for nxt in graph[cur]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        comp_id = f"CORE_DUP_GROUP_{comp_i:03d}"
        for member in members:
            comp_map[member] = comp_id
    return comp_map


def build_audit() -> pd.DataFrame:
    df = pd.read_csv(INPUT_CSV, dtype=str).fillna("")
    records = df.to_dict("records")
    pairs = []
    for i, a in enumerate(records):
        for b in records[i + 1 :]:
            reason, sim = pair_reason(a, b)
            if not reason:
                continue
            pairs.append((a, b, reason, sim))

    comp_map = connected_components([(a["primary_review_record_id"], b["primary_review_record_id"]) for a, b, _, _ in pairs])
    reviewed_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows = []
    for a, b, reason, sim in pairs:
        id_a = clean(a.get("primary_review_record_id", ""))
        id_b = clean(b.get("primary_review_record_id", ""))
        rows.append(
            {
                "duplicate_group_candidate_id": comp_map.get(id_a, ""),
                "record_id_a": id_a,
                "record_id_b": id_b,
                "duplicate_audit_reason": reason,
                "title_similarity": f"{sim:.3f}",
                "year_a": clean(a.get("year", "")),
                "year_b": clean(b.get("year", "")),
                "title_a": clean(a.get("title", "")),
                "title_b": clean(b.get("title", "")),
                "doi_a": clean(a.get("doi", "")),
                "doi_b": clean(b.get("doi", "")),
                "decision_a": clean(a.get("assistant_abstract_core_decision", "")),
                "decision_b": clean(b.get("assistant_abstract_core_decision", "")),
                "method_novelty_a": clean(a.get("bpr_vdf_method_novelty_level", "")),
                "method_novelty_b": clean(b.get("bpr_vdf_method_novelty_level", "")),
                "source_pools_a": clean(a.get("source_pools", "")),
                "source_pools_b": clean(b.get("source_pools", "")),
                "assistant_duplicate_audit_recommendation": "possible_same_study_manual_verify",
                "assistant_duplicate_audit_status": "ai_duplicate_audit_unverified",
                "assistant_duplicate_audit_by": "ai_screening_assistant",
                "assistant_duplicate_audit_model_or_tool": "codex",
                "assistant_duplicate_audit_at": reviewed_at,
                "human_duplicate_decision": "",
                "human_duplicate_reason": "",
                "human_duplicate_verified_by": "",
                "human_duplicate_verified_at": "",
            }
        )
    out = pd.DataFrame(rows)
    if out.empty:
        columns = [
            "duplicate_group_candidate_id",
            "record_id_a",
            "record_id_b",
            "duplicate_audit_reason",
            "title_similarity",
            "year_a",
            "year_b",
            "title_a",
            "title_b",
            "doi_a",
            "doi_b",
            "decision_a",
            "decision_b",
            "method_novelty_a",
            "method_novelty_b",
            "source_pools_a",
            "source_pools_b",
            "assistant_duplicate_audit_recommendation",
            "assistant_duplicate_audit_status",
            "assistant_duplicate_audit_by",
            "assistant_duplicate_audit_model_or_tool",
            "assistant_duplicate_audit_at",
            "human_duplicate_decision",
            "human_duplicate_reason",
            "human_duplicate_verified_by",
            "human_duplicate_verified_at",
        ]
        return pd.DataFrame(columns=columns)
    return out.sort_values(
        by=["duplicate_group_candidate_id", "duplicate_audit_reason", "title_similarity"],
        ascending=[True, True, False],
    ).reset_index(drop=True)


def build_summary(audit: pd.DataFrame) -> pd.DataFrame:
    rows = [{"metric": "possible_duplicate_pairs", "records": len(audit)}]
    rows.append({"metric": "possible_duplicate_groups", "records": audit["duplicate_group_candidate_id"].nunique() if len(audit) else 0})
    for col in ["duplicate_audit_reason", "assistant_duplicate_audit_recommendation"]:
        for value, count in sorted(Counter(audit[col]).items()):
            rows.append({"metric": f"{col}:{value}", "records": count})
    rows.append({"metric": "records_merged_by_this_script", "records": 0})
    rows.append({"metric": "final_human_verified_counts_generated", "records": 0})
    return pd.DataFrame(rows)


def write_outputs(audit: pd.DataFrame) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    audit.to_csv(OUTPUT_CSV, index=False)
    summary = build_summary(audit)
    summary.to_csv(SUMMARY_CSV, index=False)
    with pd.ExcelWriter(OUTPUT_XLSX, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"item": "purpose", "value": "Possible near-duplicate audit for study-level core BPR/VDF records."},
                {"item": "status", "value": "ai_duplicate_audit_unverified; no records merged."},
                {"item": "possible_duplicate_pairs", "value": str(len(audit))},
                {"item": "possible_duplicate_groups", "value": str(audit["duplicate_group_candidate_id"].nunique() if len(audit) else 0)},
                {"item": "final_human_verified_counts_generated", "value": "no"},
            ]
        ).to_excel(writer, sheet_name="README", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)
        audit.to_excel(writer, sheet_name="possible_duplicate_pairs", index=False)
        for group_id, part in audit.groupby("duplicate_group_candidate_id", sort=True):
            part.to_excel(writer, sheet_name=group_id[-8:] if group_id else "ungrouped", index=False)
        for ws in writer.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    validate(audit)


def validate(audit: pd.DataFrame) -> None:
    errors = []
    if audit.duplicated(subset=["record_id_a", "record_id_b"]).any():
        errors.append("duplicate pair rows found")
    if len(audit) and audit["assistant_duplicate_audit_status"].ne("ai_duplicate_audit_unverified").any():
        errors.append("non-unverified duplicate audit status found")
    for col in ["human_duplicate_decision", "human_duplicate_reason", "human_duplicate_verified_by", "human_duplicate_verified_at"]:
        if len(audit) and audit[col].astype(str).str.strip().any():
            errors.append(f"{col} is not blank")
    lines = [
        "# Core Near-Duplicate Audit Validation",
        "",
        f"- Possible duplicate pairs: {len(audit)}",
        f"- Possible duplicate groups: {audit['duplicate_group_candidate_id'].nunique() if len(audit) else 0}",
        f"- Audit CSV: `{OUTPUT_CSV.relative_to(PROJECT_ROOT)}`",
        f"- Audit workbook: `{OUTPUT_XLSX.relative_to(PROJECT_ROOT)}`",
        "- Records merged by this script: no",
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
                "- Possible duplicate records are queued only for manual verification.",
                "- Human verification fields remain blank.",
                "- No core records are merged or removed.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("core near-duplicate audit validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    audit = build_audit()
    write_outputs(audit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
