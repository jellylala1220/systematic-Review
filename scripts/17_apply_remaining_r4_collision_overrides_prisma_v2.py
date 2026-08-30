#!/usr/bin/env python3
"""Append curated non-core overrides for remaining R4 collision records.

R4 records have already passed through the medium false-negative audit and were
classified as non-road/pavement/acronym collisions. This script only documents
non-core assistant-curated decisions for those records. It does not create final
human-verified PRISMA counts.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
QUEUE = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2" / "remaining_m4_m5_false_negative_detailed_audit_queue_prisma_v2.csv"
OVERRIDES = PROJECT_ROOT / "config" / "curated_assistant_screening_overrides_prisma_v2.csv"
LOG = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2" / "remaining_r4_collision_override_application_log.csv"
VALIDATION = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2" / "remaining_r4_collision_override_validation.md"

ALLOWED_NON_CORE = {"exclude_out_of_scope", "exclude_application_only"}


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def reason_for(row: dict[str, str]) -> str:
    title = row.get("title", "")
    terms = row.get("remaining_signal_terms", "")
    if "network_security_or_backpressure" in terms:
        return f"Remaining R4 collision audit: non-road network/security/backpressure context in '{title}'; not Bureau of Public Roads/VDF modelling."
    if "hydraulics_bridge" in terms and "pavement_roughness_materials" not in terms:
        return f"Remaining R4 collision audit: bridge/hydraulics context in '{title}'; not BPR/VDF/link travel-time modelling."
    if "pavement_roughness_materials" in terms:
        return f"Remaining R4 collision audit: pavement/materials/roughness context in '{title}'; not BPR/VDF/link travel-time modelling."
    if "emergency_evacuation" in terms or "routing_navigation" in terms:
        return f"Remaining R4 audit: application/routing/emergency context in '{title}'; no BPR/VDF method contribution from metadata."
    return f"Remaining R4 collision audit: title/metadata indicate non-core context in '{title}'; no BPR/VDF method contribution."


def build_rows() -> pd.DataFrame:
    queue = pd.read_csv(QUEUE, dtype=str).fillna("")
    current = pd.read_csv(OVERRIDES, dtype=str).fillna("")
    existing_ids = set(current["review_record_id"])
    r4 = queue[queue["remaining_audit_category"].eq("R4_non_road_or_pavement_acronym_collision")].copy()
    rows = []
    skipped = []
    for raw in r4.to_dict("records"):
        row = {str(k): clean(v) for k, v in raw.items()}
        rid = row.get("review_record_id", "")
        if rid in existing_ids:
            skipped.append({**row, "override_application_status": "skipped_existing_override"})
            continue
        decision = row.get("assistant_final_decision", "exclude_out_of_scope")
        if decision not in ALLOWED_NON_CORE:
            decision = "exclude_out_of_scope"
        rows.append(
            {
                "review_record_id": rid,
                "assistant_final_decision_override": decision,
                "override_reason": reason_for(row),
                "override_evidence_terms": row.get("remaining_signal_terms", ""),
                "override_by": "ai_screening_assistant",
                "override_status": "assistant_curated_unverified",
            }
        )
        skipped.append({**row, "override_application_status": "appended_r4_collision_override"})
    log = pd.DataFrame(skipped)
    log.to_csv(LOG, index=False)
    return pd.DataFrame(rows)


def append_rows(rows: pd.DataFrame) -> None:
    current = pd.read_csv(OVERRIDES, dtype=str).fillna("")
    if rows.empty:
        combined = current.copy()
    else:
        combined = pd.concat([current, rows], ignore_index=True)
    errors = []
    if combined["review_record_id"].duplicated().any():
        dupes = sorted(combined.loc[combined["review_record_id"].duplicated(keep=False), "review_record_id"].unique())
        errors.append(f"duplicate override ids after append: {dupes[:20]}")
    combined.to_csv(OVERRIDES, index=False)
    lines = [
        "# Remaining R4 Collision Override Validation",
        "",
        f"- R4 overrides appended: {len(rows)}",
        f"- Override config rows after append: {len(combined)}",
        f"- Unique override ids after append: {combined['review_record_id'].nunique()}",
        f"- Application log: `{LOG.relative_to(PROJECT_ROOT)}`",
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
                "- R4 collision records were documented as assistant-curated non-core decisions.",
                "- No duplicate override ids were introduced.",
                "- Human verification status remains assistant_curated_unverified.",
            ]
        )
    VALIDATION.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise RuntimeError("remaining R4 collision override validation failed: " + "; ".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    rows = build_rows()
    append_rows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
