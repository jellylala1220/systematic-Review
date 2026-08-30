#!/usr/bin/env python3
"""Build the Core A bibliography-completion audit for manuscript v04.

This output is a submission-preparation register. It does not alter evidence
layers, add studies, resolve DOIs online or silently insert generated
references into the manuscript.
"""

from __future__ import annotations

import csv
import re
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
MANUSCRIPT = ROOT / "outputs" / "drafts" / "transport_reviews" / "bpr_vdf_systematic_review_manuscript_v04_maturity_architecture_revision.md"
CORE_MATRIX = ROOT / "data" / "extracted" / "prisma_v2" / "validated_core_A_extraction_matrix_lead_confirmed_prisma_v2.csv"
OUTPUT_CSV = ROOT / "data" / "extracted" / "prisma_v2" / "core_A_reference_completion_audit_v04_pending_bibliographic_confirmation_prisma_v2.csv"
LOG_MD = ROOT / "outputs" / "logs" / "prisma_v2" / "core_A_reference_completion_audit_v04_validation_prisma_v2.md"


def normalise(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def parse_references(text: str) -> list[dict[str, str]]:
    reference_text = text.split("## References Cited in the Manuscript", 1)[1].strip()
    rows: list[dict[str, str]] = []
    blocks = [block.replace("\n", " ").strip() for block in reference_text.split("\n\n") if block.strip()]
    for entry in blocks:
        match = re.match(r"(?P<authors>.+?) \((?P<year>\d{4})\)\. (?P<rest>.+)", entry)
        if not match:
            raise AssertionError(f"Unable to parse manuscript reference entry: {entry}")
        rest = match.group("rest")
        title = rest[1:].split("*", 1)[0].strip() if rest.startswith("*") and "*" in rest[1:] else rest.split(". *", 1)[0].strip("* ")
        doi_match = re.search(r"https://doi\.org/(\S+)", entry)
        rows.append(
            {
                "authors": match.group("authors"),
                "year": match.group("year"),
                "title": title,
                "doi": doi_match.group(1).rstrip(".") if doi_match else "",
                "reference_entry": entry,
            }
        )
    return rows


def draft_citation_from_stored_metadata(row: pd.Series) -> str:
    parts = [
        str(row["authors"]).strip(),
        f"({str(row['year']).strip()}).",
        f"{str(row['title']).strip()}.",
        str(row["venue"]).strip() + ".",
    ]
    if str(row["doi"]).strip():
        parts.append("https://doi.org/" + str(row["doi"]).strip())
    return " ".join(part for part in parts if part)


def main() -> None:
    text = MANUSCRIPT.read_text(encoding="utf-8")
    manuscript_references = parse_references(text)
    core = pd.read_csv(CORE_MATRIX, keep_default_na=False)

    if len(core) != 56:
        raise AssertionError(f"Expected 56 confirmed Core A studies; found {len(core)}")
    if core["review_record_id"].duplicated().any():
        raise AssertionError("Core A review_record_id values must be unique.")
    if set(core["lead_reviewer_final_evidence_layer"]) != {"include_core_A_original_method"}:
        raise AssertionError("Core A matrix contains a non-Core-A evidence layer.")

    output_rows: list[dict[str, str]] = []
    listed_count = 0
    missing_doi_count = 0
    for _, row in core.iterrows():
        doi = str(row["doi"]).strip()
        title = str(row["title"]).strip()
        best = None
        best_score = 0.0
        matching_basis = ""
        for reference in manuscript_references:
            reference_doi = reference["doi"].lower()
            if doi and reference_doi and doi.lower() == reference_doi:
                best = reference
                best_score = 1.0
                matching_basis = "doi_exact"
                break
            score = SequenceMatcher(None, normalise(title), normalise(reference["title"])).ratio()
            if score > best_score:
                best = reference
                best_score = score
        if matching_basis != "doi_exact" and best_score >= 0.82:
            matching_basis = "normalised_title_similarity"
        listed = matching_basis in {"doi_exact", "normalised_title_similarity"}
        if listed:
            listed_count += 1
        if not doi:
            missing_doi_count += 1
        output_rows.append(
            {
                "review_record_id": row["review_record_id"],
                "identification_route": row["identification_route"],
                "lead_reviewer_final_evidence_layer": row["lead_reviewer_final_evidence_layer"],
                "primary_structural_family": row["lead_reviewer_confirmed_primary_structural_family"],
                "authors_stored": row["authors"],
                "year": row["year"],
                "title": title,
                "venue_stored": row["venue"],
                "doi_stored": doi,
                "doi_status": "stored_doi_available" if doi else "doi_not_recorded_requires_bibliographic_check",
                "currently_in_working_manuscript_reference_list": "yes" if listed else "no",
                "matching_basis": matching_basis if listed else "no_match_in_current_reference_section",
                "matched_working_reference_entry": best["reference_entry"] if listed and best else "",
                "stored_metadata_citation_draft_for_review": draft_citation_from_stored_metadata(row),
                "bibliographic_review_status": (
                    "listed_requires_final_style_and_metadata_check"
                    if listed
                    else "not_listed_requires_confirmation_and_final_bibliography_entry"
                ),
                "lead_reviewer_corrected_citation": "",
                "lead_reviewer_reference_confirmation": "",
                "lead_reviewer_notes": "",
            }
        )

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(output_rows[0]))
        writer.writeheader()
        writer.writerows(output_rows)

    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    LOG_MD.parent.mkdir(parents=True, exist_ok=True)
    LOG_MD.write_text(
        "# Core A Reference Completion Audit - Manuscript v04\n\n"
        f"- Generated: `{timestamp}`\n"
        "- Purpose: identify whether every lead-confirmed Core A primary study has a final-bibliography task before submission.\n"
        "- Boundary: this audit uses retained project metadata and the current manuscript reference section only; it performs no database search, DOI resolution or reference insertion.\n\n"
        "## Results\n\n"
        f"- Confirmed Core A primary studies audited: `{len(core)}`.\n"
        f"- Core A studies currently represented in the working manuscript reference list: `{listed_count}`.\n"
        f"- Core A studies not currently represented in that reference list: `{len(core) - listed_count}`.\n"
        f"- Core A studies without a DOI recorded in the retained metadata: `{missing_doi_count}`.\n\n"
        "## Interpretation\n\n"
        "- The working manuscript reference section presently supports the narrative citations already made in prose; it is not yet a complete bibliography for the primary-study corpus.\n"
        "- All 56 Core A studies require bibliographic confirmation for the final submission reference list, including records already cited in prose.\n"
        "- A missing stored DOI is a bibliographic-check item, not an eligibility exclusion.\n"
        "- Automatically constructed citation strings are review aids derived from stored metadata and must not be treated as final publisher-formatted references until confirmed by the lead reviewer.\n",
        encoding="utf-8",
    )
    print(
        f"PASS core_A={len(core)} listed_in_working_references={listed_count} "
        f"not_listed={len(core) - listed_count} doi_not_recorded={missing_doi_count}"
    )
    print(f"csv={OUTPUT_CSV}")
    print(f"log={LOG_MD}")


if __name__ == "__main__":
    main()
