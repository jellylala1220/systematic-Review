#!/usr/bin/env python3
"""Prepare lead-approved V06 maturity and Core A bibliography artifacts.

This script derives final synthesis-supporting files from existing confirmed
inputs. It does not alter screening decisions, PRISMA counts, or the source
confirmation workbooks.
"""

from __future__ import annotations

import csv
import json
import re
import time
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
EXTRACTED = ROOT / "data" / "extracted" / "prisma_v2"
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
V06 = ROOT / "outputs" / "revisions" / "v06_submission_candidate"

MATURITY_SOURCE = EXTRACTED / "core_A_evidence_maturity_audit_v04_ai_assisted_pending_confirmation_prisma_v2.csv"
MATURITY_FINAL = EXTRACTED / "core_A_evidence_maturity_lead_approved_final_prisma_v2.csv"
SUMMARY_SOURCE = TABLES / "table3_evidence_maturity_matrix_v04_ai_assisted_pending_confirmation_prisma_v2.csv"
SUMMARY_FINAL = TABLES / "table3_evidence_maturity_matrix_final_prisma_v2.csv"
REFERENCE_SOURCE = EXTRACTED / "core_A_reference_completion_audit_v04_pending_bibliographic_confirmation_prisma_v2.csv"
REFERENCE_FINAL = V06 / "core_A_complete_bibliography_v06.csv"
TABLE_S1_FINAL = TABLES / "tableS1_core_A_complete_bibliography_v06.csv"
MATURITY_LOG = LOGS / "core_A_evidence_maturity_final_approval_log_prisma_v2.md"
BIB_LOG = LOGS / "core_A_bibliographic_verification_v06.md"

CONFIRMATION = "approved_existing_ai_assisted_coding_for_final_synthesis"
CONFIRMED_AT = "2026-05-27"
EXPECTED_TOTALS = {
    "formulated_new_or_modified_function": 56,
    "calibrated_empirical_or_high_fidelity_simulation": 38,
    "validated_independent_or_out_of_sample": 17,
    "cross_setting_transfer_test": 2,
    "network_assignment_or_convergence_test": 10,
    "uncertainty_representation_or_quantification": 12,
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, str]], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    output_fields = fields or list(rows[0].keys())
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=output_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def is_reported(value: str) -> bool:
    return value.strip() not in {"", "not_identified_in_extracted_evidence"}


def normalise_title(value: str) -> str:
    text = value.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def title_score(a: str, b: str) -> float:
    return SequenceMatcher(None, normalise_title(a), normalise_title(b)).ratio()


def crossref_get(url: str, params: dict[str, str] | None = None) -> dict | None:
    headers = {"User-Agent": "BPR-VDF-review-bibliographic-verification/1.0 (mailto:review.audit@example.org)"}
    try:
        requested_url = f"{url}?{urlencode(params)}" if params else url
        request = Request(requested_url, headers=headers)
        with urlopen(request, timeout=20) as response:
            if response.status == 200:
                return json.loads(response.read().decode("utf-8"))["message"]
    except Exception:
        return None
    return None


def crossref_year(message: dict) -> str:
    for key in ("published-print", "published-online", "published", "issued"):
        parts = (message.get(key) or {}).get("date-parts") or []
        if parts and parts[0]:
            return str(parts[0][0])
    return ""


def crossref_title(message: dict) -> str:
    titles = message.get("title") or []
    return titles[0].strip() if titles else ""


def crossref_venue(message: dict) -> str:
    venues = message.get("container-title") or []
    return venues[0].strip() if venues else ""


def citation_from_record(row: dict[str, str], doi: str) -> str:
    authors = row["authors_stored"].replace(";", ",")
    citation = f"{authors} ({row['year']}). {row['title'].rstrip('.')}. {row['venue_stored']}."
    if doi:
        citation += f" https://doi.org/{doi}"
    return citation


def approve_maturity() -> None:
    rows = read_csv(MATURITY_SOURCE)
    if len(rows) != 56 or len({row["review_record_id"] for row in rows}) != 56:
        raise ValueError("Maturity input must contain 56 unique Core A records.")
    observed = {field: sum(is_reported(row[field]) for row in rows) for field in EXPECTED_TOTALS}
    if observed != EXPECTED_TOTALS:
        raise ValueError(f"Maturity totals conflict with locked synthesis counts: {observed}")
    fields = list(rows[0].keys()) + ["lead_reviewer_maturity_confirmed_at"]
    for row in rows:
        row["coding_status"] = "lead_reviewer_approved_for_final_synthesis"
        row["lead_reviewer_maturity_confirmation"] = CONFIRMATION
        row["lead_reviewer_maturity_notes"] = (
            "Existing AI-assisted coding approved by the lead reviewer for final synthesis on 2026-05-27."
        )
        row["lead_reviewer_maturity_confirmed_at"] = CONFIRMED_AT
    write_csv(MATURITY_FINAL, rows, fields)

    summaries = read_csv(SUMMARY_SOURCE)
    for row in summaries:
        row["interpretive_boundary"] = (
            "Counts indicate evidence recorded in the approved extraction; non-identification is not proof "
            "that evidence is absent from the original report."
        )
        row["confirmation_status"] = "lead_reviewer_approved_for_final_synthesis"
    write_csv(SUMMARY_FINAL, summaries)
    total = next(row for row in summaries if row["structural_family"] == "All Core A studies")
    expected_cells = {
        "n_core_A": "56",
        "formulated_n": "56/56",
        "calibrated_n": "38/56",
        "validated_n": "17/56",
        "cross_setting_transfer_n": "2/56",
        "assignment_or_convergence_test_n": "10/56",
        "uncertainty_representation_n": "12/56",
    }
    for field, expected in expected_cells.items():
        if total[field] != expected:
            raise ValueError(f"Final Table 3 total conflict for {field}: {total[field]}")
    MATURITY_LOG.parent.mkdir(parents=True, exist_ok=True)
    MATURITY_LOG.write_text(
        "# Core A Evidence Maturity Final Approval Log - PRISMA v2\n\n"
        f"- Source retained unchanged: `{MATURITY_SOURCE.name}`\n"
        f"- Derived final register: `{MATURITY_FINAL.name}`\n"
        f"- Derived final Table 3 source: `{SUMMARY_FINAL.name}`\n"
        f"- Confirmation: `{CONFIRMATION}`\n"
        f"- Confirmation date: `{CONFIRMED_AT}`\n"
        "- Scope: the approved coding is used for synthesis and maturity comparison only; it does not "
        "change Core A eligibility or PRISMA classification.\n"
        "- Interpretive boundary: evidence not identified in the extraction is not claimed to be absent "
        "from the original report.\n\n"
        "## Locked Totals\n\n"
        "| Dimension | Confirmed count |\n| --- | ---: |\n"
        "| Formulated | 56/56 |\n| Calibrated | 38/56 |\n| Validated | 17/56 |\n"
        "| Cross-setting transfer-tested | 2/56 |\n| Assignment/deployment-tested | 10/56 |\n"
        "| Uncertainty represented or quantified | 12/56 |\n",
        encoding="utf-8",
    )


def verify_bibliography() -> None:
    source_rows = read_csv(REFERENCE_SOURCE)
    if len(source_rows) != 56 or len({row["review_record_id"] for row in source_rows}) != 56:
        raise ValueError("Reference audit input must contain 56 unique Core A records.")
    output: list[dict[str, str]] = []
    recovered: list[str] = []
    unresolved: list[str] = []
    for row in source_rows:
        stored_doi = row["doi_stored"].strip().lower().replace("https://doi.org/", "")
        verified_doi = stored_doi
        status = ""
        method = ""
        source_url = ""
        verified_title = ""
        verified_venue = ""
        verified_year = ""
        score = ""
        if stored_doi:
            source_url = f"https://api.crossref.org/works/{quote(stored_doi, safe='')}"
            record = crossref_get(source_url)
            method = "crossref_doi_lookup"
            if record:
                verified_title = crossref_title(record)
                verified_venue = crossref_venue(record)
                verified_year = crossref_year(record)
                similarity = title_score(row["title"], verified_title)
                score = f"{similarity:.3f}"
                status = (
                    "stored_doi_crossref_verified"
                    if similarity >= 0.65
                    else "stored_doi_resolves_title_requires_manual_metadata_check"
                )
            else:
                status = "stored_doi_crossref_unresolved_retain_stored_metadata"
        else:
            source_url = "https://api.crossref.org/works"
            method = "crossref_title_year_check"
            results = crossref_get(
                source_url,
                {"query.title": row["title"], "filter": f"from-pub-date:{row['year']}-01-01,until-pub-date:{row['year']}-12-31", "rows": "3"},
            )
            best: tuple[float, dict] | None = None
            for item in (results or {}).get("items", []):
                similarity = title_score(row["title"], crossref_title(item))
                if not best or similarity > best[0]:
                    best = (similarity, item)
            if best and best[0] >= 0.86 and best[1].get("DOI"):
                record = best[1]
                verified_doi = str(record["DOI"]).lower()
                verified_title = crossref_title(record)
                verified_venue = crossref_venue(record)
                verified_year = crossref_year(record)
                score = f"{best[0]:.3f}"
                status = "missing_doi_recovered_by_crossref_title_year_match"
                recovered.append(f"{row['review_record_id']}: {verified_doi}")
            else:
                status = "doi_not_identified_via_crossref_title_check"
                unresolved.append(row["review_record_id"])
                if best:
                    verified_title = crossref_title(best[1])
                    score = f"{best[0]:.3f}"
            time.sleep(0.05)
        final_doi = verified_doi or stored_doi
        output.append(
            {
                "review_record_id": row["review_record_id"],
                "identification_route": row["identification_route"],
                "evidence_layer": row["lead_reviewer_final_evidence_layer"],
                "primary_structural_family": row["primary_structural_family"],
                "authors": row["authors_stored"],
                "year": row["year"],
                "title": row["title"],
                "venue": row["venue_stored"],
                "doi_stored": stored_doi,
                "doi_verified_or_recovered": final_doi,
                "bibliographic_verification_status": status,
                "verification_method": method,
                "verification_source_url": source_url,
                "crossref_title_if_resolved": verified_title,
                "crossref_venue_if_resolved": verified_venue,
                "crossref_year_if_resolved": verified_year,
                "normalised_title_similarity": score,
                "main_manuscript_reference_preexisting": row["currently_in_working_manuscript_reference_list"],
                "verified_citation_for_supplement": citation_from_record(row, final_doi),
                "verification_boundary": (
                    "Bibliographic verification supports citation reporting only and does not alter eligibility or study role."
                ),
            }
        )
    write_csv(REFERENCE_FINAL, output)
    write_csv(TABLE_S1_FINAL, output)
    BIB_LOG.parent.mkdir(parents=True, exist_ok=True)
    verified = sum("verified" in row["bibliographic_verification_status"] for row in output)
    BIB_LOG.write_text(
        "# Core A Bibliographic Verification Log - V06\n\n"
        "- Scope: bibliographic checking of the 56 already confirmed Core A study identities; this is not "
        "a new systematic search and does not change the PRISMA boundary.\n"
        f"- Records checked: **{len(output)}**.\n"
        f"- Stored DOI records resolving with title-consistent Crossref metadata: **{verified}**.\n"
        f"- Previously missing DOI values recovered by close title/year match: **{len(recovered)}**.\n"
        f"- DOI values not identified through title/year Crossref checking: **{len(unresolved)}**.\n\n"
        "## Recovered DOI Values\n\n"
        + ("\n".join(f"- `{item}`" for item in recovered) if recovered else "- None")
        + "\n\n## DOI Not Identified Through Title Check\n\n"
        + ("\n".join(f"- `{item}`" for item in unresolved) if unresolved else "- None")
        + "\n\nA missing DOI status records an unresolved bibliographic field, not exclusion of a confirmed study.\n",
        encoding="utf-8",
    )


def main() -> None:
    V06.mkdir(parents=True, exist_ok=True)
    approve_maturity()
    verify_bibliography()
    print(f"created={MATURITY_FINAL}")
    print(f"created={SUMMARY_FINAL}")
    print(f"created={REFERENCE_FINAL}")
    print(f"created={TABLE_S1_FINAL}")
    print("validated=56_core_A_and_locked_maturity_totals")


if __name__ == "__main__":
    main()
