#!/usr/bin/env python3
"""Audit final-manuscript reference traceability and figure-preview availability.

This is an internal consistency audit. It does not query publishers, resolve
DOIs online, or extend the systematic search.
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
REGISTER = ROOT / "data" / "extracted" / "prisma_v2" / "merged_full_text_assessment_register_lead_confirmed_prisma_v2.csv"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
CSV_AUDIT = LOGS / "manuscript_v04_reference_internal_consistency_audit_prisma_v2.csv"
MD_AUDIT = LOGS / "manuscript_v04_reference_internal_consistency_audit_prisma_v2.md"
VISUAL_REVIEW = LOGS / "final_figure_visual_review_v04_maturity_architecture_prisma_v2.md"
PREVIEW_DIR = LOGS / "figure_previews_v04_maturity_architecture"
REPORTING_REFERENCES = {"Page", "Rethlefsen"}


def norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def parse_references(text: str) -> list[dict[str, str]]:
    references = text.split("## References Cited in the Manuscript", 1)[1].strip()
    rows: list[dict[str, str]] = []
    for entry in [block.replace("\n", " ").strip() for block in references.split("\n\n") if block.strip()]:
        match = re.match(r"(?P<authors>.+?) \((?P<year>\d{4})\)\. (?P<rest>.+)", entry)
        require(bool(match), f"Unable to parse reference entry: {entry}")
        authors = match.group("authors")
        year = match.group("year")
        rest = match.group("rest")
        if rest.startswith("*") and "*" in rest[1:]:
            title = rest[1:].split("*", 1)[0].strip()
        else:
            title = rest.split(". *", 1)[0].strip("* ")
        doi_match = re.search(r"https://doi\.org/(\S+)", entry)
        rows.append(
            {
                "first_author": authors.split(",", 1)[0].strip().rstrip("."),
                "year": year,
                "title": title,
                "doi": doi_match.group(1).rstrip(".") if doi_match else "",
                "reference_entry": entry,
            }
        )
    return rows


def citation_present(body: str, author: str, year: str) -> bool:
    for paragraph in body.split("\n\n"):
        if author in paragraph and year in paragraph:
            return True
    return False


def main() -> None:
    text = MANUSCRIPT.read_text(encoding="utf-8")
    body = text.split("## References Cited in the Manuscript", 1)[0]
    register = pd.read_csv(REGISTER, keep_default_na=False)
    register_titles = [norm(title) for title in register["title"]]
    register_dois = register["doi"].str.lower()
    audit_rows: list[dict[str, str]] = []
    for reference in parse_references(text):
        author = reference["first_author"]
        doi = reference["doi"]
        scores = [SequenceMatcher(None, norm(reference["title"]), title).ratio() for title in register_titles]
        best_idx = scores.index(max(scores))
        best_score = scores[best_idx]
        matched_id = register.iloc[best_idx]["review_record_id"]
        doi_in_register = bool(doi and (register_dois == doi.lower()).any())
        is_reporting_source = author in REPORTING_REFERENCES
        corpus_traceable = doi_in_register or best_score >= 0.75
        if not is_reporting_source:
            require(corpus_traceable, f"Corpus reference cannot be traced to confirmed register: {reference['reference_entry']}")
            if doi:
                require(doi_in_register, f"Corpus reference DOI does not match confirmed register: {doi}")
        cited = citation_present(body, author, reference["year"])
        require(cited, f"Reference is not explicitly cited in manuscript prose: {author} {reference['year']}")
        audit_rows.append(
            {
                "first_author": author,
                "year": reference["year"],
                "title": reference["title"],
                "doi": doi,
                "reference_role": "reporting_guideline_source" if is_reporting_source else "confirmed_review_evidence_source",
                "explicitly_cited_in_manuscript": "yes",
                "doi_matches_confirmed_register": "not_applicable_reporting_source" if is_reporting_source else ("yes" if doi_in_register else "no_doi_in_reference"),
                "title_match_score_to_confirmed_register": "" if is_reporting_source else f"{best_score:.3f}",
                "matched_review_record_id": "" if is_reporting_source else matched_id,
                "audit_disposition": "pass",
            }
        )
    LOGS.mkdir(parents=True, exist_ok=True)
    with CSV_AUDIT.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(audit_rows[0]))
        writer.writeheader()
        writer.writerows(audit_rows)
    preview_paths = [
        PREVIEW_DIR / "figure1_prisma_flow_final_lead_confirmed_prisma_v2.png",
        PREVIEW_DIR / "figure2_core_A_structural_evolution_timeline_prisma_v2.png",
        PREVIEW_DIR / "figure3_next_generation_bpr_vdf_framework_prisma_v2.png",
    ]
    require(all(path.exists() for path in preview_paths), "One or more rendered final figure previews are missing.")
    require(VISUAL_REVIEW.exists(), "The final human-readable visual review record has not been created.")
    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    MD_AUDIT.write_text(
        "# Manuscript Reference Internal Consistency Audit\n\n"
        f"- Generated: `{timestamp}`\n"
        "- Status: `PASS`.\n"
        f"- Reference entries checked: `{len(audit_rows)}`; all are explicitly cited in manuscript prose.\n"
        "- BPR/VDF evidence references were traced to the lead-confirmed full-text register using stored DOI values where supplied and title matching where the reference has no DOI.\n"
        "- PRISMA and PRISMA-S references are method-reporting sources and are therefore not expected in the BPR/VDF evidence register.\n"
        "- This audit checks internal project consistency only; it performs no online DOI-resolution or new literature search.\n"
        "- Rendered previews for Figures 1-3 and the recorded visual-review note are present.\n",
        encoding="utf-8",
    )
    print(f"PASS references={len(audit_rows)} visual_previews=3")
    print(f"audit={MD_AUDIT}")


if __name__ == "__main__":
    main()
