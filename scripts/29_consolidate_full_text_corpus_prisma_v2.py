#!/usr/bin/env python3
"""Consolidate retrieved BPR/VDF reports for PRISMA v2 full-text screening.

This is a one-time, provenance-preserving consolidation step after human
selection and manual PDF retrieval. It does not alter the two human source
files, download reports, search databases, convert PDFs, or generate final
inclusion decisions. PDFs are moved into an active Markdown queue or an
archive location; none are deleted.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from pypdf import PdfReader


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED = PROJECT_ROOT / "data" / "processed" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"
TABLES = PROJECT_ROOT / "outputs" / "tables" / "prisma_v2"
PDF_DIR = PROJECT_ROOT / "data" / "full_text" / "pdfs"
MARKDOWN_DIR = PROJECT_ROOT / "data" / "full_text" / "markdowns" / "prisma_v2"
FOR_MARKDOWN_DIR = PDF_DIR / "for_markdown_prisma_v2"
ARCHIVE_NON_ENGLISH_DIR = PDF_DIR / "archive" / "excluded_non_english"
ARCHIVE_DUPLICATES_DIR = PDF_DIR / "archive" / "duplicate_full_text_copies"

HUMAN_STATUS_CSV = PROCESSED / "human_core_A_pdf_retrieval_status_prisma_v2.csv"
SUPPLEMENTARY_XLSX = PROCESSED / "human_core_A_supplementary_core_candidates_prisma_v2.xlsx"
LOCAL_SHEET = "local_present_not_in_104"
EXTERNAL_SHEET = "external_absent_consider"

MASTER_CSV = PROCESSED / "full_text_corpus_master_prisma_v2.csv"
QUEUE_CSV = PROCESSED / "full_text_markdown_conversion_queue_prisma_v2.csv"
NOT_RETRIEVED_CSV = PROCESSED / "reports_not_retrieved_prisma_v2.csv"
LANGUAGE_EXCLUSIONS_CSV = PROCESSED / "language_exclusions_prisma_v2.csv"
DUPLICATES_CSV = LOGS / "full_text_duplicate_resolution_log_prisma_v2.csv"
MOVE_MANIFEST_CSV = LOGS / "full_text_file_move_manifest_prisma_v2.csv"
COUNTS_CSV = TABLES / "prisma_report_retrieval_counts_prisma_v2.csv"
VALIDATION_MD = LOGS / "full_text_corpus_consolidation_validation_prisma_v2.md"

EXPECTED_BASELINE_PDFS = 101
EXPECTED_MASTER_RECORDS = 140
EXPECTED_LANGUAGE_EXCLUSIONS = 16
EXPECTED_REPORTS_NOT_RETRIEVED = 20
EXPECTED_MARKDOWN_QUEUE = 92

DUPLICATE_COPY_MAP = {
    "BPRVDFV2000798": ("DUP001_SPIESS_CONICAL_1990", "BPRVDFV2000479"),
    "BPRVDFV2001047": ("DUP002_RAIN_IMPACT_2022", "BPRVDFV2000641"),
    "SUPP010072": ("DUP003_SIGNAL_SETTINGS_PART_I_1975", "BPRVDFV2001096"),
}
DUPLICATE_CANONICAL_MAP = {
    canonical: (group_id, copy_id)
    for copy_id, (group_id, canonical) in DUPLICATE_COPY_MAP.items()
}

EXTERNAL_SOURCE_NAMES = {
    "EXTBPR0001": "Traffic Assignment Manual for Application with a Large, High Speed Computer.pdf",
    "EXTBPR0002": "The effect on equilibrium trip assignment of different link congestion functions",
    "EXTBPR0003": "Travel Time Functions for Transport Planning Purposes: Davidson's Function, Its Time-Dependent Form and an Alternative Travel Time Function.pdf",
    "EXTBPR0004": "Delay:Volume Relations for Travel Forecasting Based upon the 1985 Highway Capacity Manual.pdf",
    "EXTBPR0006": "A probabilistic-dynamic model of generalized impedance for exploring traffic flow evolution under full-closure expressway expansion",
    "EXTBPR0007": "Modeling instantaneous queuing effects in the traffic assignment problem with consideration of demand fluctuations in the modeling period.pdf",
}


@dataclass(frozen=True)
class PdfInfo:
    sha256: str
    bytes: int
    pages: int


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "nat"} else " ".join(text.split())


def now_london() -> str:
    return datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pdf_info(path: Path) -> PdfInfo:
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Expected PDF not found: {path}")
    raw = path.read_bytes()
    if not raw.startswith(b"%PDF-"):
        raise ValueError(f"Expected a PDF but file signature differs: {path}")
    pages = len(PdfReader(str(path), strict=False).pages)
    if pages < 1:
        raise ValueError(f"PDF has no pages: {path}")
    return PdfInfo(hashlib.sha256(raw).hexdigest(), len(raw), pages)


def slugify(value: str, limit: int = 82) -> str:
    normalised = unicodedata.normalize("NFKD", clean(value)).encode("ascii", "ignore").decode()
    normalised = re.sub(r"[^A-Za-z0-9]+", "_", normalised.lower()).strip("_")
    return (normalised or "untitled")[:limit].rstrip("_")


def first_existing(paths: list[Path]) -> Path | None:
    return next((path for path in paths if path.exists() and path.is_file()), None)


def move_preserving_pdf(
    *,
    candidates: list[Path],
    destination: Path,
    corpus_record_id: str,
    review_record_id: str,
    source_route: str,
    action: str,
    reason: str,
    operations: list[dict[str, str | int]],
) -> tuple[Path, PdfInfo]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    source = first_existing(candidates)
    if destination.exists():
        destination_info = pdf_info(destination)
        if source is not None and source.resolve() != destination.resolve():
            source_info = pdf_info(source)
            if source_info.sha256 != destination_info.sha256:
                raise FileExistsError(f"Target exists and differs from source: {destination}")
            raise FileExistsError(f"Target and source both exist; refusing to duplicate silently: {source}")
        status = "already_at_destination"
        source_path = str(destination)
        info = destination_info
    else:
        if source is None:
            raise FileNotFoundError(
                "No source PDF found for "
                + review_record_id
                + ": "
                + "; ".join(str(path) for path in candidates)
            )
        info = pdf_info(source)
        source_path = str(source)
        shutil.move(str(source), str(destination))
        status = "moved_preserving_document"
    operations.append(
        {
            "operation_id": f"MOVE{len(operations) + 1:04d}",
            "corpus_record_id": corpus_record_id,
            "review_record_id": review_record_id,
            "source_route": source_route,
            "action": action,
            "operation_status": status,
            "original_path": source_path,
            "new_path": str(destination),
            "pdf_sha256": info.sha256,
            "pdf_bytes": info.bytes,
            "pdf_pages": info.pages,
            "reason": reason,
            "document_preserved": "yes",
            "executed_at": now_london(),
        }
    )
    return destination, info


def external_added_record() -> dict[str, str]:
    path = PDF_DIR / "external" / EXTERNAL_SOURCE_NAMES["EXTBPR0007"]
    if not path.exists():
        destinations = list(FOR_MARKDOWN_DIR.glob("BPRVDF_SUPP_EXT_EXTBPR0007_*.pdf"))
        if len(destinations) == 1:
            path = destinations[0]
    metadata = PdfReader(str(path), strict=False).metadata or {}
    doi = clean(metadata.get("/doi", ""))
    title = clean(metadata.get("/Title", "")) or path.stem
    return {
        "candidate_group": "user_supplied_external_supplementary_pdf",
        "title": title,
        "authors": "Yuxin Shi; William H.K. Lam; Hao Fu; H.W. Ho; Mei Lam Tam; Wei Ma",
        "year": "2025",
        "venue": "Transportation Research Part B",
        "document_type": "journal_article",
        "doi": doi,
        "external_metadata_source": "local PDF metadata and first-page bibliographic text",
        "external_source_url": f"https://doi.org/{doi}" if doi else "",
        "local_absence_check_status": "user_supplied_external_pdf_added_after_supplementary_workbook",
        "method_family": "instantaneous_queue_link_performance",
        "reason_for_consideration": "User-supplied external full text for full-text eligibility assessment.",
        "recommended_priority": "P0_user_supplied_external_retrieve",
        "metadata_verification_status": "extracted_from_user_supplied_pdf_metadata_and_first_page",
        "checked_at": now_london(),
        "commnet": "yes",
    }


def base_record(
    *,
    corpus_record_id: str,
    review_record_id: str,
    source_route: str,
    title: str,
    authors: str,
    year: str,
    venue: str,
    doi: str,
    comment: str,
    role: str,
) -> dict[str, str]:
    return {
        "corpus_record_id": corpus_record_id,
        "review_record_id": review_record_id,
        "source_route": source_route,
        "title": clean(title),
        "authors": clean(authors),
        "year": clean(year),
        "venue": clean(venue),
        "doi": clean(doi),
        "human_selection_comment": clean(comment),
        "provisional_role": role,
        "language_status": "",
        "report_retrieval_status": "",
        "original_pdf_path": "",
        "stored_pdf_path": "",
        "canonical_pdf_path": "",
        "pdf_sha256": "",
        "pdf_bytes": "",
        "pdf_pages": "",
        "duplicate_group_id": "",
        "duplicate_disposition": "not_a_confirmed_duplicate",
        "markdown_conversion_eligible": "no",
        "expected_markdown_filename": "",
        "expected_markdown_path": "",
        "full_text_decision": "",
        "full_text_notes": "",
    }


def add_pdf_fields(row: dict[str, str], path: Path, info: PdfInfo) -> None:
    row["stored_pdf_path"] = str(path)
    row["pdf_sha256"] = info.sha256
    row["pdf_bytes"] = str(info.bytes)
    row["pdf_pages"] = str(info.pages)


def enable_markdown(row: dict[str, str], path: Path) -> None:
    row["canonical_pdf_path"] = str(path)
    row["markdown_conversion_eligible"] = "yes"
    row["expected_markdown_filename"] = path.with_suffix(".md").name
    row["expected_markdown_path"] = str(MARKDOWN_DIR / path.with_suffix(".md").name)


def physical_pdf_files() -> list[Path]:
    paths: list[Path] = []
    for path in PDF_DIR.rglob("*"):
        if path.is_file() and path.name != ".DS_Store":
            try:
                pdf_info(path)
            except (ValueError, FileNotFoundError):
                continue
            paths.append(path)
    return sorted(paths)


def prepare_original_rows(
    status: pd.DataFrame, operations: list[dict[str, str | int]]
) -> tuple[list[dict[str, str]], dict[str, Path]]:
    rows: list[dict[str, str]] = []
    active_destination_by_record: dict[str, Path] = {}
    expected_by_record = {
        clean(row["primary_review_record_id"]): clean(row["expected_pdf_filename"])
        for _, row in status.iterrows()
    }
    for record_id, filename in expected_by_record.items():
        active_destination_by_record[record_id] = FOR_MARKDOWN_DIR / filename

    for _, source in status.iterrows():
        record_id = clean(source["primary_review_record_id"])
        study_id = clean(source["study_id"])
        availability = clean(source["pdf_file_available"]).lower()
        row = base_record(
            corpus_record_id=f"CORE104_{study_id}",
            review_record_id=record_id,
            source_route="human_core_A_104",
            title=source.get("title_en", ""),
            authors=source.get("authors", ""),
            year=source.get("year", ""),
            venue=source.get("venue", ""),
            doi=source.get("doi", ""),
            comment=source.get("human_quick_decision", ""),
            role="primary_core_A_candidate",
        )
        expected = PDF_DIR / clean(source["expected_pdf_filename"])
        row["original_pdf_path"] = str(expected) if availability.startswith("yes") else ""

        if "non english" in availability:
            row["language_status"] = "non_english_excluded"
            if availability.startswith("yes"):
                destination = ARCHIVE_NON_ENGLISH_DIR / expected.name
                moved, info = move_preserving_pdf(
                    candidates=[expected, destination],
                    destination=destination,
                    corpus_record_id=row["corpus_record_id"],
                    review_record_id=record_id,
                    source_route=row["source_route"],
                    action="archive_excluded_non_english",
                    reason="Human-marked non-English report; outside English-language synthesis scope.",
                    operations=operations,
                )
                add_pdf_fields(row, moved, info)
                row["report_retrieval_status"] = "excluded_language_report_retrieved_archived"
            else:
                row["report_retrieval_status"] = "excluded_language_before_report_retrieval"
            rows.append(row)
            continue

        row["language_status"] = "english_scope"
        if availability == "no":
            row["report_retrieval_status"] = "report_sought_not_retrieved"
            rows.append(row)
            continue
        if availability != "yes":
            raise ValueError(f"Unrecognised pdf_file_available value for {record_id}: {availability}")

        if record_id in DUPLICATE_COPY_MAP:
            group_id, canonical_id = DUPLICATE_COPY_MAP[record_id]
            destination = ARCHIVE_DUPLICATES_DIR / expected.name
            moved, info = move_preserving_pdf(
                candidates=[expected, destination],
                destination=destination,
                corpus_record_id=row["corpus_record_id"],
                review_record_id=record_id,
                source_route=row["source_route"],
                action="archive_confirmed_duplicate_copy",
                reason=f"Confirmed duplicate report copy; canonical bibliographic record is {canonical_id}.",
                operations=operations,
            )
            add_pdf_fields(row, moved, info)
            row["report_retrieval_status"] = "report_retrieved_duplicate_archived"
            row["duplicate_group_id"] = group_id
            row["duplicate_disposition"] = f"duplicate_copy_archived_canonical_record:{canonical_id}"
            row["canonical_pdf_path"] = str(active_destination_by_record[canonical_id])
        else:
            destination = active_destination_by_record[record_id]
            moved, info = move_preserving_pdf(
                candidates=[expected, destination],
                destination=destination,
                corpus_record_id=row["corpus_record_id"],
                review_record_id=record_id,
                source_route=row["source_route"],
                action="move_to_markdown_queue",
                reason="Retrieved English Core A report retained for full-text eligibility assessment.",
                operations=operations,
            )
            add_pdf_fields(row, moved, info)
            enable_markdown(row, moved)
            row["report_retrieval_status"] = "report_retrieved_markdown_queue"
            if record_id in DUPLICATE_CANONICAL_MAP:
                group_id, duplicate_id = DUPLICATE_CANONICAL_MAP[record_id]
                row["duplicate_group_id"] = group_id
                row["duplicate_disposition"] = f"canonical_copy_retained_duplicate_record:{duplicate_id}"
        rows.append(row)
    return rows, active_destination_by_record


def prepare_local_rows(
    local: pd.DataFrame, operations: list[dict[str, str | int]]
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for number, (_, source) in enumerate(local.iterrows(), start=1):
        record_id = clean(source["review_record_id"])
        comment = clean(source.get("comment", "")).lower()
        is_context = clean(source.get("title", "")).lower() == "link capacity functions: a review"
        role = (
            "contextual_background_candidate"
            if is_context
            else "supplementary_method_candidate_pending_full_text"
        )
        if comment in {"out of scope", "just calibration"}:
            role = "not_retained_after_supplementary_human_review"
        row = base_record(
            corpus_record_id=f"SUPP_LOCAL_{number:03d}",
            review_record_id=record_id,
            source_route="local_supplementary_recovery",
            title=source.get("title", ""),
            authors=source.get("authors", ""),
            year=source.get("year", ""),
            venue=source.get("venue", ""),
            doi=source.get("doi", ""),
            comment=source.get("comment", ""),
            role=role,
        )
        row["language_status"] = "non_english_excluded" if comment == "non english" else "english_scope"
        if comment == "yes":
            source_candidates = [PDF_DIR / "Notin104" / record_id, PDF_DIR / "Notin104" / f"{record_id}.pdf"]
            filename = (
                f"BPRVDF_SUPP_LOCAL_{record_id}_{clean(source.get('year', ''))}_"
                f"{slugify(clean(source.get('title', '')))}.pdf"
            )
            destination = FOR_MARKDOWN_DIR / filename
            row["original_pdf_path"] = str(first_existing(source_candidates) or source_candidates[0])
            moved, info = move_preserving_pdf(
                candidates=source_candidates + [destination],
                destination=destination,
                corpus_record_id=row["corpus_record_id"],
                review_record_id=record_id,
                source_route=row["source_route"],
                action="standardise_and_move_to_markdown_queue",
                reason="Human-selected local supplementary PDF retained for full-text eligibility assessment.",
                operations=operations,
            )
            add_pdf_fields(row, moved, info)
            enable_markdown(row, moved)
            row["report_retrieval_status"] = "report_retrieved_markdown_queue"
        elif comment == "no pdf":
            row["report_retrieval_status"] = "report_sought_not_retrieved"
        elif comment == "non english":
            row["report_retrieval_status"] = "excluded_language_before_report_retrieval"
        elif comment in {"out of scope", "just calibration"}:
            row["report_retrieval_status"] = "not_selected_for_full_text_after_supplementary_human_review"
        else:
            raise ValueError(f"Unexpected local supplementary comment for {record_id}: {comment!r}")
        rows.append(row)
    return rows


def prepare_external_rows(
    external: pd.DataFrame, operations: list[dict[str, str | int]]
) -> list[dict[str, str]]:
    sources = external.copy()
    sources = pd.concat([sources, pd.DataFrame([external_added_record()])], ignore_index=True)
    rows: list[dict[str, str]] = []
    for number, (_, source) in enumerate(sources.iterrows(), start=1):
        external_id = f"EXTBPR{number:04d}"
        comment = clean(source.get("commnet", source.get("comment", ""))).lower()
        document_type = clean(source.get("document_type", "")).lower()
        role = (
            "contextual_background_candidate"
            if document_type in {"government_manual", "technical_report"}
            else "supplementary_method_candidate_pending_full_text"
        )
        row = base_record(
            corpus_record_id=f"SUPP_EXT_{external_id}",
            review_record_id=external_id,
            source_route="external_supplementary_recovery",
            title=source.get("title", ""),
            authors=source.get("authors", ""),
            year=source.get("year", ""),
            venue=source.get("venue", ""),
            doi=source.get("doi", ""),
            comment=source.get("commnet", source.get("comment", "")),
            role=role,
        )
        row["language_status"] = "english_scope"
        row["external_provenance"] = clean(source.get("external_metadata_source", ""))
        row["external_metadata_status"] = clean(source.get("metadata_verification_status", ""))
        if comment == "no pdf":
            row["report_retrieval_status"] = "report_sought_not_retrieved"
        elif comment == "yes":
            source_name = EXTERNAL_SOURCE_NAMES.get(external_id)
            if not source_name:
                raise ValueError(f"Missing physical PDF mapping for {external_id}")
            source_path = PDF_DIR / "external" / source_name
            destination = FOR_MARKDOWN_DIR / (
                f"BPRVDF_SUPP_EXT_{external_id}_{clean(source.get('year', ''))}_"
                f"{slugify(clean(source.get('title', '')))}.pdf"
            )
            row["original_pdf_path"] = str(source_path)
            moved, info = move_preserving_pdf(
                candidates=[source_path, destination],
                destination=destination,
                corpus_record_id=row["corpus_record_id"],
                review_record_id=external_id,
                source_route=row["source_route"],
                action="standardise_and_move_to_markdown_queue",
                reason="Human-selected external supplementary PDF retained with separate provenance.",
                operations=operations,
            )
            add_pdf_fields(row, moved, info)
            enable_markdown(row, moved)
            row["report_retrieval_status"] = "report_retrieved_markdown_queue"
        else:
            raise ValueError(f"Unexpected external supplementary comment for {external_id}: {comment!r}")
        rows.append(row)
    return rows


def duplicate_resolution_rows(master: pd.DataFrame) -> pd.DataFrame:
    evidence = {
        "DUP001_SPIESS_CONICAL_1990": (
            "BPRVDFV2000479",
            "BPRVDFV2000798",
            "normalised_full_text_equal",
            "Normalized extracted full text is identical; canonical record has DOI metadata.",
        ),
        "DUP002_RAIN_IMPACT_2022": (
            "BPRVDFV2000641",
            "BPRVDFV2001047",
            "sha256_exact_match",
            "PDF hashes are identical; canonical record has DOI and broader database provenance.",
        ),
        "DUP003_SIGNAL_SETTINGS_PART_I_1975": (
            "BPRVDFV2001096",
            "SUPP010072",
            "human_confirmed_same_report",
            "Title, authors, venue and year refer to the same Part I article; human confirmed merge.",
        ),
    }
    rows: list[dict[str, str]] = []
    by_id = master.set_index("review_record_id")
    for group_id, (canonical, duplicate, basis, reason) in evidence.items():
        rows.append(
            {
                "duplicate_group_id": group_id,
                "canonical_review_record_id": canonical,
                "duplicate_review_record_id": duplicate,
                "canonical_pdf_path": by_id.at[canonical, "canonical_pdf_path"],
                "archived_duplicate_pdf_path": by_id.at[duplicate, "stored_pdf_path"],
                "canonical_pdf_sha256": by_id.at[canonical, "pdf_sha256"],
                "duplicate_pdf_sha256": by_id.at[duplicate, "pdf_sha256"],
                "resolution_basis": basis,
                "resolution_reason": reason,
                "resolution_status": "confirmed_duplicate_copy_archived_not_deleted",
            }
        )
    return pd.DataFrame(rows)


def write_validation(
    *,
    before_pdf_count: int,
    after_pdf_count: int,
    source_sha_before: dict[str, str],
    source_sha_after: dict[str, str],
    master: pd.DataFrame,
    queue: pd.DataFrame,
    operations: pd.DataFrame,
    duplicates: pd.DataFrame,
) -> None:
    language_count = int(master["language_status"].eq("non_english_excluded").sum())
    not_retrieved_count = int(master["report_retrieval_status"].eq("report_sought_not_retrieved").sum())
    archived_language_pdf_count = int(
        master["report_retrieval_status"].eq("excluded_language_report_retrieved_archived").sum()
    )
    before_duplicate = len(queue) + len(duplicates)
    checks = [
        ("Human source checksums unchanged", source_sha_before == source_sha_after),
        ("Physical PDF baseline count is 101", before_pdf_count == EXPECTED_BASELINE_PDFS),
        ("Physical PDF count preserved after moves", after_pdf_count == before_pdf_count),
        ("Master records total 140", len(master) == EXPECTED_MASTER_RECORDS),
        ("Language exclusions total 16", language_count == EXPECTED_LANGUAGE_EXCLUSIONS),
        ("Retrieved language-excluded PDFs archived total 6", archived_language_pdf_count == 6),
        ("Reports sought but not retrieved total 20", not_retrieved_count == EXPECTED_REPORTS_NOT_RETRIEVED),
        ("External supplementary records total 7", int(master["source_route"].eq("external_supplementary_recovery").sum()) == 7),
        ("English available PDFs before duplicate resolution total 95", before_duplicate == 95),
        ("Duplicate resolution groups total 3", len(duplicates) == 3),
        ("Markdown conversion queue total 92", len(queue) == EXPECTED_MARKDOWN_QUEUE),
        ("All physical PDFs recorded in move manifest", len(operations) == before_pdf_count),
        ("All queued canonical PDFs exist", queue["canonical_pdf_path"].map(lambda p: Path(p).exists()).all()),
        ("All queued PDFs have .pdf extension", queue["canonical_pdf_path"].str.lower().str.endswith(".pdf").all()),
        ("Full-text decision fields remain blank", master["full_text_decision"].eq("").all() and master["full_text_notes"].eq("").all()),
    ]
    failures = [label for label, passed in checks if not passed]
    lines = [
        "# PRISMA v2 Full-Text Corpus Consolidation Validation",
        "",
        f"- Generated at: `{now_london()}`",
        "- Status: `" + ("PASS" if not failures else "FAIL") + "`",
        "- This is report-retrieval/Markdown-queue preparation only; no final included count was generated.",
        "",
        "## Source Integrity",
        "",
        "| Source file | SHA-256 before | SHA-256 after | Result |",
        "| --- | --- | --- | --- |",
    ]
    for path in [HUMAN_STATUS_CSV, SUPPLEMENTARY_XLSX]:
        key = str(path)
        passed = source_sha_before[key] == source_sha_after[key]
        lines.append(
            f"| `{path.name}` | `{source_sha_before[key]}` | `{source_sha_after[key]}` | "
            f"{'PASS' if passed else 'FAIL'} |"
        )
    lines.extend(["", "## Checks", "", "| Check | Result |", "| --- | --- |"])
    lines.extend(f"| {label} | {'PASS' if passed else 'FAIL'} |" for label, passed in checks)
    lines.extend(
        [
            "",
            "## Report-Stage Totals",
            "",
            f"- Physical PDFs preserved: `{after_pdf_count}`",
            f"- Language exclusions: `{language_count}` records; `{archived_language_pdf_count}` retrieved PDFs archived.",
            f"- Reports sought but not retrieved: `{not_retrieved_count}`.",
            f"- Confirmed duplicate PDF copies archived: `{len(duplicates)}`.",
            f"- Canonical PDFs ready for Markdown conversion/full-text eligibility: `{len(queue)}`.",
        ]
    )
    if failures:
        raise RuntimeError("Validation failed before writing final validation log: " + "; ".join(failures))
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def consolidate() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    MARKDOWN_DIR.mkdir(parents=True, exist_ok=True)
    FOR_MARKDOWN_DIR.mkdir(parents=True, exist_ok=True)
    ARCHIVE_NON_ENGLISH_DIR.mkdir(parents=True, exist_ok=True)
    ARCHIVE_DUPLICATES_DIR.mkdir(parents=True, exist_ok=True)

    source_sha_before = {
        str(HUMAN_STATUS_CSV): file_sha256(HUMAN_STATUS_CSV),
        str(SUPPLEMENTARY_XLSX): file_sha256(SUPPLEMENTARY_XLSX),
    }
    before_pdf_count = len(physical_pdf_files())
    if before_pdf_count != EXPECTED_BASELINE_PDFS:
        raise ValueError(f"Physical PDF baseline differs from approved plan: {before_pdf_count}")
    existing_manifest = (
        pd.read_csv(MOVE_MANIFEST_CSV, dtype=str).fillna("")
        if MOVE_MANIFEST_CSV.exists()
        else None
    )

    status = pd.read_csv(HUMAN_STATUS_CSV, dtype=str).fillna("").map(clean)
    local = pd.read_excel(SUPPLEMENTARY_XLSX, sheet_name=LOCAL_SHEET, dtype=str).fillna("").map(clean)
    external = pd.read_excel(SUPPLEMENTARY_XLSX, sheet_name=EXTERNAL_SHEET, dtype=str).fillna("").map(clean)
    if len(status) != 104 or len(local) != 29 or len(external) != 6:
        raise ValueError("Input table dimensions differ from the approved consolidation plan")

    operations: list[dict[str, str | int]] = []
    original_rows, _ = prepare_original_rows(status, operations)
    local_rows = prepare_local_rows(local, operations)
    external_rows = prepare_external_rows(external, operations)
    master = pd.DataFrame(original_rows + local_rows + external_rows).fillna("")
    if master["corpus_record_id"].duplicated().any():
        raise ValueError("Master corpus contains duplicate corpus_record_id")

    queue = master[master["markdown_conversion_eligible"].eq("yes")].copy()
    queue.insert(0, "markdown_queue_order", range(1, len(queue) + 1))
    queue = queue[
        [
            "markdown_queue_order",
            "corpus_record_id",
            "review_record_id",
            "source_route",
            "provisional_role",
            "title",
            "authors",
            "year",
            "venue",
            "doi",
            "canonical_pdf_path",
            "expected_markdown_filename",
            "expected_markdown_path",
            "duplicate_group_id",
            "duplicate_disposition",
            "full_text_decision",
            "full_text_notes",
        ]
    ]
    not_retrieved = master[master["report_retrieval_status"].eq("report_sought_not_retrieved")].copy()
    language = master[master["language_status"].eq("non_english_excluded")].copy()
    duplicates = duplicate_resolution_rows(master)
    current_operations = pd.DataFrame(operations)
    if existing_manifest is not None:
        if not current_operations["operation_status"].eq("already_at_destination").all():
            raise RuntimeError(
                "A prior move manifest exists but new PDF moves were required; "
                "stop before overwriting the original provenance record."
            )
        operation_frame = existing_manifest
    else:
        operation_frame = current_operations
    after_pdf_count = len(physical_pdf_files())
    source_sha_after = {
        str(HUMAN_STATUS_CSV): file_sha256(HUMAN_STATUS_CSV),
        str(SUPPLEMENTARY_XLSX): file_sha256(SUPPLEMENTARY_XLSX),
    }

    counts = pd.DataFrame(
        [
            ("physical_pdf_files_preserved", after_pdf_count, "document_files_preserved_after_move"),
            ("original_human_core_A_queue_records", len(status), "report_stage_scope"),
            ("original_core_A_reports_retrieved", 80, "human_recorded_and_file_verified"),
            ("local_supplementary_selected_reports_retrieved", 15, "human_selected_and_file_verified"),
            ("external_supplementary_reports_retrieved", 6, "separate_supplementary_provenance"),
            ("language_exclusions_records", len(language), "excluded_from_english_scope"),
            ("language_exclusion_reports_retrieved_archived", int(language["stored_pdf_path"].ne("").sum()), "archived_not_deleted"),
            ("reports_sought_not_retrieved", len(not_retrieved), "not_content_exclusion"),
            ("usable_english_pdf_files_before_duplicate_resolution", len(queue) + len(duplicates), "reports_available_for_assessment"),
            ("confirmed_duplicate_report_copies_archived", len(duplicates), "archived_not_deleted"),
            ("markdown_full_text_eligibility_queue_reports", len(queue), "not_final_included_count"),
        ],
        columns=["stage", "records_or_files", "interpretation"],
    )

    master.to_csv(MASTER_CSV, index=False)
    queue.to_csv(QUEUE_CSV, index=False)
    not_retrieved.to_csv(NOT_RETRIEVED_CSV, index=False)
    language.to_csv(LANGUAGE_EXCLUSIONS_CSV, index=False)
    duplicates.to_csv(DUPLICATES_CSV, index=False)
    if existing_manifest is None:
        operation_frame.to_csv(MOVE_MANIFEST_CSV, index=False)
    counts.to_csv(COUNTS_CSV, index=False)
    write_validation(
        before_pdf_count=before_pdf_count,
        after_pdf_count=after_pdf_count,
        source_sha_before=source_sha_before,
        source_sha_after=source_sha_after,
        master=master,
        queue=queue,
        operations=operation_frame,
        duplicates=duplicates,
    )
    print(f"full_text_corpus_master_records={len(master)}")
    print(f"language_exclusions_records={len(language)}")
    print(f"reports_not_retrieved_records={len(not_retrieved)}")
    print(f"duplicate_groups={len(duplicates)}")
    print(f"markdown_conversion_queue_records={len(queue)}")
    print(f"pdf_move_manifest_operations={len(operation_frame)}")


if __name__ == "__main__":
    consolidate()
