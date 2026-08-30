#!/usr/bin/env python3
"""Retrieve and archive human-screened Core A PDFs without changing screening data.

The input workbook is treated as read-only. This script maintains a separate
retrieval status CSV and validation log for the 104 Core A full-text records.
It can download explicit open-access PDF URLs returned by Unpaywall, import a
PDF obtained through an authenticated library browser session, or reuse a
manually confirmed duplicate full text under each queue item's expected name.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import pandas as pd
from pypdf import PdfReader

try:
    import requests
except ModuleNotFoundError:
    requests = None  # type: ignore[assignment]


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED = PROJECT_ROOT / "data" / "processed" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"
PDF_DIR = PROJECT_ROOT / "data" / "full_text" / "pdfs"

INPUT_XLSX = PROCESSED / "human_core_A_full_text_download_queue_prisma_v2.xlsx"
INPUT_SHEET = "human_core_A_download_queue"
STATUS_CSV = PROCESSED / "human_core_A_pdf_retrieval_status_prisma_v2.csv"
VALIDATION_MD = LOGS / "human_core_A_pdf_retrieval_validation_prisma_v2.md"

UNPAYWALL_ENDPOINT = "https://api.unpaywall.org/v2"
OPENALEX_ENDPOINT = "https://api.openalex.org/works/https://doi.org"
DEFAULT_MAX_PDF_BYTES = 100 * 1024 * 1024

COMPLETE_STATUSES = {
    "downloaded_oa",
    "imported_authenticated",
    "reused_confirmed_duplicate",
}
ALLOWED_STATUSES = COMPLETE_STATUSES | {
    "pending_authenticated_download",
    "pending_no_doi_lookup",
    "failed_validation",
}
TRACKING_COLUMNS = [
    "retrieval_status",
    "retrieval_source_url",
    "retrieval_method",
    "pdf_sha256",
    "pdf_bytes",
    "pdf_pages",
    "retrieved_at",
    "retrieval_error",
    "manual_lookup_query",
    "reuse_source_study_id",
    "duplicate_reuse_confirmed",
]
REQUIRED_COLUMNS = {
    "study_id",
    "primary_review_record_id",
    "doi",
    "expected_pdf_filename",
    "expected_pdf_path",
    "near_duplicate_group_candidate_id",
}


class RetrievalError(RuntimeError):
    """Base error for retrieval operations."""


class InputValidationError(RetrievalError):
    """Input queue data is not suitable for retrieval."""


class PdfValidationError(RetrievalError):
    """A supplied or downloaded file is not a usable PDF."""


class FileConflictError(RetrievalError):
    """An existing target PDF differs from a proposed replacement."""


@dataclass(frozen=True)
class RetrievalPaths:
    input_xlsx: Path = INPUT_XLSX
    input_sheet: str = INPUT_SHEET
    status_csv: Path = STATUS_CSV
    validation_md: Path = VALIDATION_MD
    pdf_dir: Path = PDF_DIR
    expected_rows: int | None = 104


@dataclass(frozen=True)
class PdfInfo:
    sha256: str
    bytes: int
    pages: int


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def now_london() -> str:
    return datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")


def sanitise_url(value: str) -> str:
    """Remove query/fragment data, including tokens or session information."""
    value = clean(value)
    if not value:
        return ""
    parts = urlsplit(value)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def manual_lookup_query(row: pd.Series) -> str:
    title = clean(row.get("title_en", "")) or clean(row.get("title", ""))
    year = clean(row.get("year", ""))
    venue = clean(row.get("venue", ""))
    values = [f'"{title}"' if title else "", year, venue]
    return " ".join(value for value in values if value)


def expected_target(row: pd.Series, paths: RetrievalPaths) -> Path:
    filename = clean(row.get("expected_pdf_filename", ""))
    raw_path = clean(row.get("expected_pdf_path", ""))
    if not filename or not raw_path:
        raise InputValidationError("Expected PDF filename/path is blank")
    target = Path(raw_path).expanduser().resolve()
    root = paths.pdf_dir.resolve()
    if target.parent != root or target.name != filename:
        raise InputValidationError(
            f"Expected PDF target is outside the configured folder or mismatched: {target}"
        )
    return target


def load_queue(paths: RetrievalPaths = RetrievalPaths()) -> pd.DataFrame:
    if not paths.input_xlsx.exists():
        raise InputValidationError(f"Input workbook does not exist: {paths.input_xlsx}")
    try:
        queue = pd.read_excel(paths.input_xlsx, sheet_name=paths.input_sheet, dtype=str).fillna("")
    except ValueError as exc:
        raise InputValidationError(f"Missing input sheet {paths.input_sheet!r}") from exc
    missing = sorted(REQUIRED_COLUMNS - set(queue.columns))
    if missing:
        raise InputValidationError("Input queue is missing columns: " + ", ".join(missing))
    if paths.expected_rows is not None and len(queue) != paths.expected_rows:
        raise InputValidationError(
            f"Input queue has {len(queue)} rows; expected {paths.expected_rows}"
        )
    for field in ["study_id", "primary_review_record_id", "expected_pdf_filename"]:
        values = queue[field].map(clean)
        if values.eq("").any():
            raise InputValidationError(f"Input queue contains blank {field}")
        if values.duplicated().any():
            raise InputValidationError(f"Input queue contains duplicate {field}")
    for _, row in queue.iterrows():
        expected_target(row, paths)
    return queue


def load_status(queue: pd.DataFrame, paths: RetrievalPaths = RetrievalPaths()) -> pd.DataFrame:
    status = queue.copy()
    for column in TRACKING_COLUMNS:
        status[column] = ""
    if not paths.status_csv.exists():
        return status
    existing = pd.read_csv(paths.status_csv, dtype=str).fillna("")
    if "study_id" not in existing.columns or existing["study_id"].map(clean).duplicated().any():
        raise InputValidationError("Existing status CSV has invalid or duplicate study_id values")
    prior = existing.set_index("study_id")
    for index, row in status.iterrows():
        study_id = clean(row["study_id"])
        if study_id not in prior.index:
            continue
        for column in TRACKING_COLUMNS:
            if column in prior.columns:
                status.at[index, column] = clean(prior.at[study_id, column])
    return status


def find_row_index(status: pd.DataFrame, study_id: str) -> int:
    matches = status.index[status["study_id"].map(clean).eq(clean(study_id))].tolist()
    if len(matches) != 1:
        raise InputValidationError(f"Unknown or non-unique study_id: {study_id}")
    return int(matches[0])


def validate_pdf(path: Path) -> PdfInfo:
    if not path.exists() or not path.is_file():
        raise PdfValidationError(f"PDF file does not exist: {path}")
    size = path.stat().st_size
    if size == 0:
        raise PdfValidationError(f"PDF file is empty: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        header = handle.read(1024)
        if not header.startswith(b"%PDF-"):
            lowered = header.lower()
            if b"<html" in lowered or b"<!doctype html" in lowered:
                raise PdfValidationError("File is an HTML page rather than a PDF")
            raise PdfValidationError("File does not start with a PDF header")
        digest.update(header)
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    try:
        pages = len(PdfReader(str(path), strict=False).pages)
    except Exception as exc:
        raise PdfValidationError(f"PDF parser rejected file: {exc}") from exc
    if pages < 1:
        raise PdfValidationError("PDF has no pages")
    return PdfInfo(sha256=digest.hexdigest(), bytes=size, pages=pages)


def put_pdf(source: Path, target: Path) -> PdfInfo:
    """Validate source and copy it into place without silently overwriting."""
    source_info = validate_pdf(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target_info = validate_pdf(target)
        if target_info.sha256 != source_info.sha256:
            raise FileConflictError(f"Target already exists with different content: {target}")
        return target_info
    with tempfile.NamedTemporaryFile(
        prefix=f".{target.stem}.", suffix=".part", dir=target.parent, delete=False
    ) as handle:
        temporary = Path(handle.name)
    try:
        shutil.copyfile(source, temporary)
        staged_info = validate_pdf(temporary)
        if staged_info.sha256 != source_info.sha256:
            raise PdfValidationError("Staged PDF checksum differs from source")
        temporary.replace(target)
        return staged_info
    finally:
        temporary.unlink(missing_ok=True)


def set_pdf_complete(
    status: pd.DataFrame,
    index: int,
    retrieval_status: str,
    method: str,
    source_url: str,
    info: PdfInfo,
    *,
    reuse_source_study_id: str = "",
) -> None:
    if retrieval_status not in COMPLETE_STATUSES:
        raise RetrievalError(f"Invalid complete status: {retrieval_status}")
    values = {
        "retrieval_status": retrieval_status,
        "retrieval_source_url": sanitise_url(source_url),
        "retrieval_method": method,
        "pdf_sha256": info.sha256,
        "pdf_bytes": str(info.bytes),
        "pdf_pages": str(info.pages),
        "retrieved_at": now_london(),
        "retrieval_error": "",
        "reuse_source_study_id": reuse_source_study_id,
        "duplicate_reuse_confirmed": "yes" if reuse_source_study_id else "",
    }
    for field, value in values.items():
        status.at[index, field] = value


def set_pending(
    status: pd.DataFrame, index: int, retrieval_status: str, method: str = "", error: str = ""
) -> None:
    if retrieval_status not in {"pending_authenticated_download", "pending_no_doi_lookup"}:
        raise RetrievalError(f"Invalid pending status: {retrieval_status}")
    status.at[index, "retrieval_status"] = retrieval_status
    status.at[index, "retrieval_method"] = method
    status.at[index, "retrieval_error"] = error
    for field in [
        "retrieval_source_url",
        "pdf_sha256",
        "pdf_bytes",
        "pdf_pages",
        "retrieved_at",
        "reuse_source_study_id",
        "duplicate_reuse_confirmed",
    ]:
        status.at[index, field] = ""


def set_failed(status: pd.DataFrame, index: int, method: str, error: Exception | str) -> None:
    status.at[index, "retrieval_status"] = "failed_validation"
    status.at[index, "retrieval_method"] = method
    status.at[index, "retrieval_error"] = clean(str(error))
    for field in ["pdf_sha256", "pdf_bytes", "pdf_pages", "retrieved_at"]:
        status.at[index, field] = ""


def initialise_manual_queries(status: pd.DataFrame) -> None:
    for index, row in status.iterrows():
        status.at[index, "manual_lookup_query"] = manual_lookup_query(row)


def refresh_from_disk(status: pd.DataFrame, paths: RetrievalPaths = RetrievalPaths()) -> pd.DataFrame:
    """Reconcile stored status with actual expected PDF paths."""
    initialise_manual_queries(status)
    for index, row in status.iterrows():
        target = expected_target(row, paths)
        recorded = clean(row.get("retrieval_status", ""))
        if target.exists():
            try:
                info = validate_pdf(target)
            except PdfValidationError as exc:
                set_failed(status, index, "report_existing_target_validation", exc)
                continue
            if recorded in COMPLETE_STATUSES:
                status.at[index, "pdf_sha256"] = info.sha256
                status.at[index, "pdf_bytes"] = str(info.bytes)
                status.at[index, "pdf_pages"] = str(info.pages)
                status.at[index, "retrieval_error"] = ""
            else:
                set_pdf_complete(
                    status,
                    index,
                    "imported_authenticated",
                    "existing_expected_path_validated",
                    "",
                    info,
                )
            continue
        if recorded in COMPLETE_STATUSES:
            set_failed(status, index, "report_missing_recorded_pdf", "Previously recorded PDF is missing")
        elif recorded == "failed_validation":
            continue
        elif clean(row.get("doi", "")):
            if recorded != "pending_authenticated_download":
                set_pending(status, index, "pending_authenticated_download")
        else:
            if recorded != "pending_no_doi_lookup":
                set_pending(status, index, "pending_no_doi_lookup")
    return status


def write_outputs(status: pd.DataFrame, paths: RetrievalPaths = RetrievalPaths()) -> None:
    paths.status_csv.parent.mkdir(parents=True, exist_ok=True)
    paths.validation_md.parent.mkdir(parents=True, exist_ok=True)
    status.to_csv(paths.status_csv, index=False)
    counts = status["retrieval_status"].value_counts().to_dict()
    invalid = sorted(set(status["retrieval_status"].map(clean)) - ALLOWED_STATUSES)
    valid_pdf_count = int(status["retrieval_status"].isin(COMPLETE_STATUSES).sum())
    errors: list[str] = []
    if invalid:
        errors.append("Unexpected retrieval statuses: " + ", ".join(invalid))
    if status["study_id"].map(clean).duplicated().any():
        errors.append("Status output contains duplicate study_id")
    if status["expected_pdf_filename"].map(clean).duplicated().any():
        errors.append("Status output contains duplicate expected_pdf_filename")
    if paths.expected_rows is not None and len(status) != paths.expected_rows:
        errors.append(f"Status rows {len(status)} != {paths.expected_rows}")
    lines = [
        "# Human Core A PDF Retrieval Validation",
        "",
        f"- Input queue rows: {len(status)}",
        f"- Valid PDFs currently archived: {valid_pdf_count}",
        f"- Target PDF directory: `{paths.pdf_dir.relative_to(PROJECT_ROOT) if paths.pdf_dir.is_relative_to(PROJECT_ROOT) else paths.pdf_dir}`",
        f"- Status CSV: `{paths.status_csv.relative_to(PROJECT_ROOT) if paths.status_csv.is_relative_to(PROJECT_ROOT) else paths.status_csv}`",
        "- Source screening queue overwritten: no",
        "- Screening decisions or final inclusion statuses changed: no",
        "",
        "## Retrieval Status",
        "",
    ]
    for value in sorted(ALLOWED_STATUSES):
        lines.append(f"- {value}: {int(counts.get(value, 0))}")
    lines.extend(
        [
            "",
            "## Manual Retrieval Guidance",
            "",
            "- Rows with `pending_authenticated_download` require an authorised library/browser download if no open PDF is obtained.",
            "- Rows with `pending_no_doi_lookup` include a title/year/venue query in `manual_lookup_query`; do not auto-match by title.",
            "- Import downloaded files with `import-pdf`; confirm duplicate reuse explicitly before running `reuse-duplicate`.",
            "",
        ]
    )
    if errors:
        lines.append("## FAIL")
        lines.extend(f"- {error}" for error in errors)
    elif valid_pdf_count == len(status):
        lines.extend(["## PASS", "- All expected Core A PDFs are present and parse successfully."])
    else:
        lines.extend(
            [
                "## IN PROGRESS",
                f"- {len(status) - valid_pdf_count} expected PDF file(s) remain pending or require correction.",
            ]
        )
    paths.validation_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        raise InputValidationError("; ".join(errors))


def report(paths: RetrievalPaths = RetrievalPaths()) -> pd.DataFrame:
    queue = load_queue(paths)
    status = refresh_from_disk(load_status(queue, paths), paths)
    write_outputs(status, paths)
    return status


def choose_open_pdf_url(payload: dict[str, Any]) -> str:
    locations: list[dict[str, Any]] = []
    best = payload.get("best_oa_location")
    if isinstance(best, dict):
        locations.append(best)
    for item in payload.get("oa_locations") or []:
        if isinstance(item, dict) and item not in locations:
            locations.append(item)
    for location in locations:
        pdf_url = clean(location.get("url_for_pdf", ""))
        if pdf_url.startswith(("https://", "http://")):
            return pdf_url
    return ""


def choose_openalex_pdf_url(payload: dict[str, Any]) -> str:
    locations: list[dict[str, Any]] = []
    best = payload.get("best_oa_location")
    if isinstance(best, dict):
        locations.append(best)
    for item in payload.get("locations") or []:
        if isinstance(item, dict) and item not in locations:
            locations.append(item)
    for location in locations:
        pdf_url = clean(location.get("pdf_url", ""))
        if pdf_url.startswith(("https://", "http://")):
            return pdf_url
    return ""


def download_open_pdf(
    session: Any,
    source_url: str,
    target: Path,
    timeout: float,
    max_bytes: int,
) -> tuple[PdfInfo, str]:
    target.parent.mkdir(parents=True, exist_ok=True)
    response = session.get(source_url, timeout=timeout, stream=True, allow_redirects=True)
    response.raise_for_status()
    with tempfile.NamedTemporaryFile(
        prefix=f".{target.stem}.", suffix=".download", dir=target.parent, delete=False
    ) as handle:
        temporary = Path(handle.name)
        bytes_written = 0
        try:
            for chunk in response.iter_content(chunk_size=1024 * 128):
                if not chunk:
                    continue
                bytes_written += len(chunk)
                if bytes_written > max_bytes:
                    raise PdfValidationError(f"Downloaded PDF exceeds size limit of {max_bytes} bytes")
                handle.write(chunk)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
    try:
        info = put_pdf(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return info, getattr(response, "url", source_url)


def auto_oa(
    paths: RetrievalPaths = RetrievalPaths(),
    *,
    email: str,
    delay: float = 0.2,
    timeout: float = 30.0,
    max_bytes: int = DEFAULT_MAX_PDF_BYTES,
    session: Any | None = None,
) -> pd.DataFrame:
    if "@" not in clean(email):
        raise RetrievalError("Set UNPAYWALL_EMAIL to a valid contact email before running auto-oa")
    status = report(paths)
    if session is None and requests is None:
        raise RetrievalError("Install project requirements before running auto-oa: pip install -r requirements.txt")
    client = session or requests.Session()
    client.headers.update({"User-Agent": f"BPRVDF-full-text-retrieval/1.0 (mailto:{email})"})
    for index, row in status.iterrows():
        target = expected_target(row, paths)
        if target.exists():
            continue
        doi = clean(row.get("doi", ""))
        if not doi:
            set_pending(status, index, "pending_no_doi_lookup")
            write_outputs(status, paths)
            continue
        api_url = f"{UNPAYWALL_ENDPOINT}/{quote(doi, safe='')}"
        try:
            response = client.get(api_url, params={"email": email}, timeout=timeout)
            if response.status_code == 404:
                set_pending(status, index, "pending_authenticated_download", "unpaywall_no_record")
            else:
                response.raise_for_status()
                pdf_url = choose_open_pdf_url(response.json())
                if not pdf_url:
                    set_pending(status, index, "pending_authenticated_download", "unpaywall_no_open_pdf")
                else:
                    info, resolved_url = download_open_pdf(client, pdf_url, target, timeout, max_bytes)
                    set_pdf_complete(
                        status,
                        index,
                        "downloaded_oa",
                        "unpaywall_open_pdf",
                        resolved_url,
                        info,
                    )
        except PdfValidationError as exc:
            set_failed(status, index, "unpaywall_open_pdf_validation", exc)
        except ValueError as exc:
            set_pending(
                status,
                index,
                "pending_authenticated_download",
                "unpaywall_request_failed",
                str(exc),
            )
        except Exception as exc:
            if requests is None or not isinstance(exc, requests.RequestException):
                raise
            set_pending(
                status,
                index,
                "pending_authenticated_download",
                "unpaywall_request_failed",
                str(exc),
            )
        write_outputs(status, paths)
        if delay > 0:
            time.sleep(delay)
    return report(paths)


def auto_openalex(
    paths: RetrievalPaths = RetrievalPaths(),
    *,
    delay: float = 0.2,
    timeout: float = 30.0,
    max_bytes: int = DEFAULT_MAX_PDF_BYTES,
    session: Any | None = None,
) -> pd.DataFrame:
    if session is None and requests is None:
        raise RetrievalError(
            "Install project requirements before running auto-openalex: pip install -r requirements.txt"
        )
    status = report(paths)
    client = session or requests.Session()
    client.headers.update({"User-Agent": "BPRVDF-full-text-retrieval/1.0"})
    for index, row in status.iterrows():
        target = expected_target(row, paths)
        if target.exists():
            continue
        doi = clean(row.get("doi", ""))
        if not doi:
            continue
        api_url = f"{OPENALEX_ENDPOINT}/{quote(doi, safe='/():')}"
        try:
            response = client.get(api_url, timeout=timeout)
            if response.status_code == 404:
                continue
            response.raise_for_status()
            pdf_url = choose_openalex_pdf_url(response.json())
            if not pdf_url:
                continue
            info, resolved_url = download_open_pdf(client, pdf_url, target, timeout, max_bytes)
            set_pdf_complete(
                status,
                index,
                "downloaded_oa",
                "openalex_open_pdf",
                resolved_url,
                info,
            )
        except PdfValidationError as exc:
            set_failed(status, index, "openalex_open_pdf_validation", exc)
        except ValueError as exc:
            if clean(row.get("retrieval_status", "")) != "failed_validation":
                set_pending(
                    status,
                    index,
                    "pending_authenticated_download",
                    "openalex_request_failed",
                    str(exc),
                )
        except Exception as exc:
            if requests is None or not isinstance(exc, requests.RequestException):
                raise
            if clean(row.get("retrieval_status", "")) != "failed_validation":
                set_pending(
                    status,
                    index,
                    "pending_authenticated_download",
                    "openalex_request_failed",
                    str(exc),
                )
        write_outputs(status, paths)
        if delay > 0:
            time.sleep(delay)
    return report(paths)


def fetch_open_url(
    study_id: str,
    source_url: str,
    paths: RetrievalPaths = RetrievalPaths(),
    *,
    timeout: float = 30.0,
    max_bytes: int = DEFAULT_MAX_PDF_BYTES,
    session: Any | None = None,
) -> pd.DataFrame:
    if session is None and requests is None:
        raise RetrievalError(
            "Install project requirements before running fetch-open-url: pip install -r requirements.txt"
        )
    status = report(paths)
    index = find_row_index(status, study_id)
    target = expected_target(status.loc[index], paths)
    client = session or requests.Session()
    client.headers.update({"User-Agent": "BPRVDF-full-text-retrieval/1.0"})
    try:
        info, resolved_url = download_open_pdf(client, source_url, target, timeout, max_bytes)
    except RetrievalError as exc:
        if not target.exists():
            set_failed(status, index, "verified_public_pdf_url_validation", exc)
            status.at[index, "retrieval_source_url"] = sanitise_url(source_url)
            write_outputs(status, paths)
        raise
    set_pdf_complete(
        status,
        index,
        "downloaded_oa",
        "verified_public_pdf_url",
        resolved_url,
        info,
    )
    write_outputs(status, paths)
    return status


def import_pdf(
    study_id: str,
    source: Path,
    source_url: str,
    paths: RetrievalPaths = RetrievalPaths(),
) -> pd.DataFrame:
    status = report(paths)
    index = find_row_index(status, study_id)
    target = expected_target(status.loc[index], paths)
    try:
        info = put_pdf(source.expanduser().resolve(), target)
    except RetrievalError as exc:
        if not target.exists():
            set_failed(status, index, "authenticated_browser_import_validation", exc)
            write_outputs(status, paths)
        raise
    set_pdf_complete(
        status,
        index,
        "imported_authenticated",
        "authenticated_browser_import",
        source_url,
        info,
    )
    write_outputs(status, paths)
    return status


def reuse_duplicate(
    source_study_id: str,
    target_study_id: str,
    confirmed_same_full_text: bool,
    paths: RetrievalPaths = RetrievalPaths(),
) -> pd.DataFrame:
    if not confirmed_same_full_text:
        raise RetrievalError("Duplicate reuse requires --confirmed-same-full-text")
    status = report(paths)
    source_index = find_row_index(status, source_study_id)
    target_index = find_row_index(status, target_study_id)
    if source_index == target_index:
        raise RetrievalError("Source and target study_id must be different")
    source_group = clean(status.at[source_index, "near_duplicate_group_candidate_id"])
    target_group = clean(status.at[target_index, "near_duplicate_group_candidate_id"])
    if not source_group or source_group != target_group:
        raise RetrievalError("Source and target are not members of the same flagged duplicate group")
    source_target = expected_target(status.loc[source_index], paths)
    target_target = expected_target(status.loc[target_index], paths)
    try:
        info = put_pdf(source_target, target_target)
    except RetrievalError as exc:
        if not target_target.exists():
            set_failed(status, target_index, "confirmed_duplicate_reuse_validation", exc)
            write_outputs(status, paths)
        raise
    set_pdf_complete(
        status,
        target_index,
        "reused_confirmed_duplicate",
        f"confirmed_duplicate_reuse_from:{source_study_id}",
        clean(status.at[source_index, "retrieval_source_url"]),
        info,
        reuse_source_study_id=source_study_id,
    )
    write_outputs(status, paths)
    return status


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    auto = commands.add_parser("auto-oa", help="Download PDF links explicitly returned by Unpaywall.")
    auto.add_argument("--delay", type=float, default=0.2, help="Delay in seconds after each DOI lookup.")
    auto.add_argument("--timeout", type=float, default=30.0, help="HTTP request timeout in seconds.")
    auto.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_PDF_BYTES, help="Maximum PDF download size.")
    openalex = commands.add_parser(
        "auto-openalex", help="Download public PDF links explicitly returned by OpenAlex."
    )
    openalex.add_argument("--delay", type=float, default=0.2, help="Delay in seconds after each DOI lookup.")
    openalex.add_argument("--timeout", type=float, default=30.0, help="HTTP request timeout in seconds.")
    openalex.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_PDF_BYTES, help="Maximum PDF download size.")
    public = commands.add_parser(
        "fetch-open-url", help="Validate and archive a verified public PDF URL for one study."
    )
    public.add_argument("--study-id", required=True)
    public.add_argument("--url", required=True)
    public.add_argument("--timeout", type=float, default=30.0, help="HTTP request timeout in seconds.")
    public.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_PDF_BYTES, help="Maximum PDF download size.")
    imported = commands.add_parser("import-pdf", help="Validate and archive a manually downloaded PDF.")
    imported.add_argument("--study-id", required=True)
    imported.add_argument("--source", required=True, type=Path)
    imported.add_argument("--source-url", required=True)
    duplicate = commands.add_parser("reuse-duplicate", help="Reuse a manually confirmed duplicate PDF.")
    duplicate.add_argument("--source-study-id", required=True)
    duplicate.add_argument("--target-study-id", required=True)
    duplicate.add_argument("--confirmed-same-full-text", action="store_true")
    commands.add_parser("report", help="Validate expected paths and regenerate the retrieval status report.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.command == "report":
        status = report()
    elif args.command == "auto-oa":
        status = auto_oa(
            email=os.environ.get("UNPAYWALL_EMAIL", ""),
            delay=args.delay,
            timeout=args.timeout,
            max_bytes=args.max_bytes,
        )
    elif args.command == "auto-openalex":
        status = auto_openalex(
            delay=args.delay,
            timeout=args.timeout,
            max_bytes=args.max_bytes,
        )
    elif args.command == "fetch-open-url":
        status = fetch_open_url(
            args.study_id,
            args.url,
            timeout=args.timeout,
            max_bytes=args.max_bytes,
        )
    elif args.command == "import-pdf":
        status = import_pdf(args.study_id, args.source, args.source_url)
    else:
        status = reuse_duplicate(
            args.source_study_id,
            args.target_study_id,
            args.confirmed_same_full_text,
        )
    complete = int(status["retrieval_status"].isin(COMPLETE_STATUSES).sum())
    print(f"Valid archived PDFs: {complete}/{len(status)}")
    print(f"Status CSV: {STATUS_CSV}")
    print(f"Validation log: {VALIDATION_MD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
