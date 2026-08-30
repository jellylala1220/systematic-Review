#!/usr/bin/env python3
"""PRISMA v2 pipeline for the manual-export BPR/VDF systematic review.

This pipeline treats `data/manual_exports/` as the main database-search source
and writes all new artefacts under `prisma_v2` subdirectories so the older
exploratory 344-record pipeline remains intact.
"""

from __future__ import annotations

import argparse
import csv
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd
import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config" / "source_files_prisma_v2.yaml"
SEED_PATH = PROJECT_ROOT / "config" / "seed_papers.yaml"
MANUAL_EXPORTS = PROJECT_ROOT / "data" / "manual_exports"
PROCESSED = PROJECT_ROOT / "data" / "processed" / "prisma_v2"
EXTRACTED = PROJECT_ROOT / "data" / "extracted" / "prisma_v2"
TABLES = PROJECT_ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"
FIGURES = PROJECT_ROOT / "outputs" / "figures" / "prisma_v2"


def ensure_dirs() -> None:
    for path in [PROCESSED, EXTRACTED, TABLES, LOGS, FIGURES]:
        path.mkdir(parents=True, exist_ok=True)


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return re.sub(r"\s+", " ", text)


def normalise_title(title: str) -> str:
    text = unicodedata.normalize("NFKD", clean(title)).encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_year(*values: str) -> str:
    text = " ".join(clean(v) for v in values)
    match = re.search(r"(19|20)\d{2}", text)
    return match.group(0) if match else ""


def extract_doi(*values: str) -> str:
    text = " ".join(clean(v) for v in values)
    text = text.replace("https://doi.org/", "doi:").replace("http://dx.doi.org/", "doi:")
    match = re.search(r"10\.\d{4,9}/[^\s\"<>;,]+", text, flags=re.I)
    return match.group(0).rstrip(".").lower() if match else ""


def first(row: dict[str, str], fields: Iterable[str]) -> str:
    for field in fields:
        value = clean(row.get(field, ""))
        if value:
            return value
    return ""


def join(row: dict[str, str], fields: Iterable[str]) -> str:
    values = [clean(row.get(field, "")) for field in fields]
    return "; ".join(v for v in values if v)


@dataclass(frozen=True)
class QuerySpec:
    database_raw: str
    database: str
    query_no: str
    query: str
    source_file: str
    path: Path


def load_config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def load_query_specs() -> list[QuerySpec]:
    config = load_config()
    query_path = MANUAL_EXPORTS / config["query_list"]
    query_rows = list(csv.DictReader(query_path.open(encoding="utf-8-sig", errors="replace", newline="")))
    by_key = {(row["Database"], row["Query No."]): row["Query"] for row in query_rows}
    specs: list[QuerySpec] = []
    for database_raw, db_conf in config["databases"].items():
        for query_no in db_conf["query_numbers"]:
            filename = db_conf["file_template"].format(query_no=query_no)
            specs.append(
                QuerySpec(
                    database_raw=database_raw,
                    database=db_conf["canonical_database"],
                    query_no=query_no,
                    query=by_key.get((database_raw, query_no), ""),
                    source_file=filename,
                    path=MANUAL_EXPORTS / filename,
                )
            )
    return specs


def read_csv_robust(path: Path) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    rows: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        for line_no, raw_row in enumerate(reader, start=2):
            warning = ""
            row = list(raw_row)
            if len(row) > len(header):
                warning = f"extra_fields:{len(row) - len(header)}"
                # Keep all content by appending surplus fields to the final column.
                row = row[: len(header) - 1] + [" | ".join(row[len(header) - 1 :])]
            elif len(row) < len(header):
                warning = f"missing_fields:{len(header) - len(row)}"
                row = row + [""] * (len(header) - len(row))
            mapped = {header[i]: row[i] for i in range(len(header))}
            mapped["_source_line_no"] = str(line_no)
            rows.append(mapped)
            if warning:
                warnings.append(
                    {
                        "source_file": path.name,
                        "source_line_no": str(line_no),
                        "warning": warning,
                    }
                )
    return rows, warnings


def read_export(spec: QuerySpec) -> tuple[list[dict[str, str]], list[dict[str, str]], str]:
    if not spec.path.exists():
        return [], [{"source_file": spec.source_file, "source_line_no": "", "warning": "missing_file"}], "missing"
    try:
        if spec.path.suffix.lower() == ".csv":
            rows, warnings = read_csv_robust(spec.path)
            return rows, warnings, "parsed"
        df = pd.read_excel(spec.path, dtype=str)
        rows = []
        for idx, row in df.fillna("").iterrows():
            mapped = {str(k): clean(v) for k, v in row.to_dict().items()}
            mapped["_source_line_no"] = str(idx + 2)
            rows.append(mapped)
        return rows, [], "parsed"
    except Exception as exc:
        return [], [{"source_file": spec.source_file, "source_line_no": "", "warning": f"parse_error:{type(exc).__name__}:{exc}"}], "parse_error"


def normalise_manual_record(row: dict[str, str], spec: QuerySpec, ordinal: int) -> dict[str, str]:
    db = spec.database
    if db == "Scopus":
        title = first(row, ["Title"])
        abstract = first(row, ["Abstract"])
        authors = first(row, ["Authors", "Author full names"])
        year = parse_year(first(row, ["Year"]))
        venue = first(row, ["Source title", "Abbreviated Source Title"])
        doi = extract_doi(first(row, ["DOI"]), first(row, ["Link"]))
        keywords = join(row, ["Author Keywords", "Index Keywords"])
        source_uid = first(row, ["EID"])
        document_type = first(row, ["Document Type"])
    elif db == "Web of Science":
        title = first(row, ["Article Title"])
        abstract = first(row, ["Abstract"])
        authors = first(row, ["Authors", "Author Full Names"])
        year = parse_year(first(row, ["Publication Year"]), first(row, ["Publication Date"]))
        venue = first(row, ["Source Title", "Book Series Title"])
        doi = extract_doi(first(row, ["DOI"]), first(row, ["DOI Link"]), first(row, ["Book DOI"]))
        keywords = join(row, ["Author Keywords", "Keywords Plus", "WoS Categories", "Research Areas"])
        source_uid = first(row, ["UT (Unique WOS ID)", "Web of Science Record"])
        document_type = first(row, ["Document Type", "Publication Type"])
    elif db == "TRID":
        title = first(row, ["Title", "ForeignTitle"])
        abstract = first(row, ["Abstract"])
        authors = join(row, [f"Author{i}" for i in range(1, 11)])
        year = parse_year(first(row, ["Publication date", "Created date"]))
        venue = first(row, ["Serial", "Conference", "Source agency"])
        doi = extract_doi(first(row, ["Record URL1"]), first(row, ["Record URL2"]), first(row, ["Record URL3"]))
        keywords = join(row, ["Index terms", "Subject areas"])
        source_uid = first(row, ["RecordID", "Accession number"])
        document_type = first(row, ["Record type", "Media type"])
    elif db == "IEEE Xplore":
        title = first(row, ["Document Title"])
        abstract = first(row, ["Abstract"])
        authors = first(row, ["Authors"])
        year = parse_year(first(row, ["Publication Year"]), first(row, ["Issue Date"]))
        venue = first(row, ["Publication Title"])
        doi = extract_doi(first(row, ["DOI"]), first(row, ["PDF Link"]))
        keywords = join(row, ["Author Keywords", "IEEE Terms", "Mesh_Terms"])
        source_uid = first(row, ["Document Identifier"])
        document_type = first(row, ["License", "Publisher"])
    else:
        title = first(row, ["Title"])
        abstract = first(row, ["Abstract"])
        authors = first(row, ["Author"])
        year = parse_year(first(row, ["Publication year"]), first(row, ["Issue date"]))
        venue = first(row, ["Source", "Abbreviated source title", "Monograph title", "Volume title"])
        doi = extract_doi(first(row, ["DOI"]))
        keywords = join(row, ["Main heading", "Controlled/Subject terms", "Uncontrolled terms"])
        source_uid = first(row, ["Accession number"])
        document_type = first(row, ["Document type"])

    title_norm = normalise_title(title)
    return {
        "raw_record_id": f"MANUAL{ordinal:06d}",
        "source_type": "main_database_search",
        "database": db,
        "database_raw": spec.database_raw,
        "query_no": spec.query_no,
        "query_string": spec.query,
        "source_file": spec.source_file,
        "source_row_id": f"{spec.source_file}:{row.get('_source_line_no', '')}",
        "source_uid": source_uid,
        "title": title,
        "title_norm": title_norm,
        "authors": authors,
        "year": year,
        "venue": venue,
        "doi": doi,
        "document_type": document_type,
        "abstract": abstract,
        "keywords": keywords,
    }


def build_manual_normalised() -> None:
    ensure_dirs()
    specs = load_query_specs()
    rows: list[dict[str, str]] = []
    warning_rows: list[dict[str, str]] = []
    source_rows: list[dict[str, str]] = []
    query_rows: list[dict[str, str]] = []
    ordinal = 0
    for spec in specs:
        raw_rows, warnings, status = read_export(spec)
        parsed_rows = 0
        for raw_row in raw_rows:
            ordinal += 1
            rows.append(normalise_manual_record(raw_row, spec, ordinal))
            parsed_rows += 1
        for warning in warnings:
            warning_rows.append(
                {
                    "database": spec.database,
                    "query_no": spec.query_no,
                    **warning,
                }
            )
        source_rows.append(
            {
                "database": spec.database,
                "database_raw": spec.database_raw,
                "query_no": spec.query_no,
                "source_file": spec.source_file,
                "status": status,
                "raw_rows": str(len(raw_rows)),
                "parsed_rows": str(parsed_rows),
                "parse_warnings": str(len(warnings)),
                "query_string_present": str(bool(spec.query)).lower(),
            }
        )
        query_rows.append(
            {
                "database": spec.database,
                "database_raw": spec.database_raw,
                "query_no": spec.query_no,
                "source_file": spec.source_file,
                "query_string": spec.query,
            }
        )
    pd.DataFrame(rows).to_csv(PROCESSED / "raw_records_manual_normalised.csv", index=False)
    pd.DataFrame(source_rows).to_csv(LOGS / "source_audit.csv", index=False)
    pd.DataFrame(warning_rows).to_csv(LOGS / "parse_warnings.csv", index=False)
    pd.DataFrame(query_rows).to_csv(LOGS / "query_manifest.csv", index=False)
    write_source_audit_markdown(source_rows, warning_rows)


def write_source_audit_markdown(source_rows: list[dict[str, str]], warning_rows: list[dict[str, str]]) -> None:
    lines = [
        "# PRISMA v2 Source Audit",
        "",
        "| database | query | file | status | raw rows | parsed rows | warnings | query present |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | --- |",
    ]
    for row in source_rows:
        lines.append(
            f"| {row['database']} | {row['query_no']} | `{row['source_file']}` | {row['status']} | "
            f"{row['raw_rows']} | {row['parsed_rows']} | {row['parse_warnings']} | {row['query_string_present']} |"
        )
    lines.extend(
        [
            "",
            f"- Total parsed rows: {sum(int(r['parsed_rows']) for r in source_rows)}",
            f"- Total parse warnings: {len(warning_rows)}",
            "",
            "Parse warnings are retained in `parse_warnings.csv`; they are not silently discarded.",
        ]
    )
    (LOGS / "source_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def dedupe_key(record: dict[str, str]) -> str:
    doi = clean(record.get("doi", "")).lower()
    if doi:
        return "doi:" + doi
    title_norm = clean(record.get("title_norm", ""))
    if title_norm:
        return f"title_year:{title_norm}|{clean(record.get('year', ''))}"
    return "raw:" + clean(record.get("raw_record_id", ""))


def merge_records(records: list[dict[str, str]], idx: int, prefix: str = "BPRVDFV2") -> dict[str, str]:
    best = max(records, key=lambda r: (len(clean(r.get("abstract", ""))), len(clean(r.get("title", "")))))
    return {
        "review_record_id": f"{prefix}{idx:06d}",
        "dedupe_key": dedupe_key(best),
        "source_type": ";".join(sorted({clean(r.get("source_type", "")) for r in records if clean(r.get("source_type", ""))})),
        "database": ";".join(sorted({clean(r.get("database", "")) for r in records if clean(r.get("database", ""))})),
        "query_no": ";".join(sorted({clean(r.get("query_no", "")) for r in records if clean(r.get("query_no", ""))})),
        "source_file": ";".join(sorted({clean(r.get("source_file", "")) for r in records if clean(r.get("source_file", ""))})),
        "source_row_ids": ";".join(sorted({clean(r.get("source_row_id", "")) for r in records if clean(r.get("source_row_id", ""))})),
        "title": clean(best.get("title", "")),
        "title_norm": clean(best.get("title_norm", "")),
        "authors": clean(best.get("authors", "")),
        "year": clean(best.get("year", "")),
        "venue": clean(best.get("venue", "")),
        "doi": clean(best.get("doi", "")),
        "document_type": clean(best.get("document_type", "")),
        "abstract": clean(best.get("abstract", "")),
        "keywords": clean(best.get("keywords", "")),
        "duplicate_source_rows": str(len(records)),
    }


def deduplicate_manual() -> None:
    df = pd.read_csv(PROCESSED / "raw_records_manual_normalised.csv", dtype=str).fillna("")
    groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    for record in df.to_dict("records"):
        groups[dedupe_key(record)].append(record)
    merged_rows: list[dict[str, str]] = []
    cluster_rows: list[dict[str, str]] = []
    for idx, (_, records) in enumerate(sorted(groups.items()), start=1):
        merged = merge_records(records, idx)
        merged_rows.append(merged)
        for record in records:
            cluster_rows.append(
                {
                    "review_record_id": merged["review_record_id"],
                    "dedupe_key": merged["dedupe_key"],
                    "raw_record_id": record["raw_record_id"],
                    "database": record["database"],
                    "query_no": record["query_no"],
                    "source_file": record["source_file"],
                    "source_row_id": record["source_row_id"],
                    "title": record["title"],
                    "doi": record["doi"],
                }
            )
    pd.DataFrame(merged_rows).to_csv(PROCESSED / "deduplicated_records_manual.csv", index=False)
    pd.DataFrame(cluster_rows).to_csv(PROCESSED / "duplicate_clusters_manual.csv", index=False)


def screen_text(record: dict[str, str]) -> str:
    return " ".join(
        [
            clean(record.get("title", "")),
            clean(record.get("abstract", "")),
            clean(record.get("keywords", "")),
            clean(record.get("venue", "")),
            clean(record.get("document_type", "")),
        ]
    )


def has_road_traffic_context(text: str) -> bool:
    return bool(
        re.search(
            r"traffic|road|roadway|highway|freeway|expressway|arterial|vehicle|vehicular|car|truck|HGV|"
            r"traffic flow|capacity|congestion|assignment|transportation network|road network|route choice|"
            r"link travel time|travel time|volume[- ]delay|link performance|road impedance|traffic impedance|"
            r"Bureau of Public Roads|public roads",
            text,
            re.I,
        )
    )


def has_function_signal(text: str) -> bool:
    strong_signal = bool(
        re.search(
            r"\b(Bureau of Public Roads|volume[- ]delay|VDF|link performance function(s)?|"
            r"road impedance function(s)?|traffic impedance function(s)?|link cost function(s)?|"
            r"BPR function|BPR model|BPR curve|BPR formula|BPR parameter(s)?)\b",
            text,
            re.I,
        )
    )
    standalone_bpr = bool(re.search(r"\bBPR\b|B\.P\.R\.", text, re.I))
    return strong_signal or (standalone_bpr and has_road_traffic_context(text))


def bpr_scope_flag(text: str) -> str:
    if re.search(r"\bBRP\b", text, re.I):
        return "brp_possible_typo_requires_manual_check"
    if not re.search(r"\bBPR\b|B\.P\.R\.|Bureau of Public Roads", text, re.I):
        return "not_mentioned"
    if re.search(r"Bureau of Public Roads|BPR function|BPR model|BPR curve|BPR formula|BPR parameter(s)?", text, re.I):
        return "explicit_bpr_function_signal"
    if has_road_traffic_context(text):
        return "standalone_bpr_with_road_traffic_context"
    return "ambiguous_standalone_bpr_not_core_eligible_without_manual_confirmation"


def nonroad_domain_without_road_method(text: str) -> bool:
    if has_road_traffic_context(text):
        return False
    return bool(
        re.search(
            r"transit|public transport|bus|rail|railway|aviation|maritime|AGV|automated guided vehicle|"
            r"airport|airline|aircraft|protein|rhodopsin|bacteria|Escherichia|membrane|gene expression",
            text,
            re.I,
        )
    )


def has_bound_travel_time_function(text: str) -> bool:
    if not re.search(r"\btravel time function(s)?\b", text, re.I):
        return False
    return bool(
        re.search(
            r"traffic assignment|link impedance|road impedance|volume[- ]delay|BPR|VDF|link performance|traffic impedance",
            text,
            re.I,
        )
    )


def travel_time_function_scope_flag(text: str) -> str:
    if not re.search(r"\btravel time function(s)?\b", text, re.I):
        return "not_mentioned"
    if has_bound_travel_time_function(text):
        return "bound_to_assignment_link_impedance_vdf"
    return "unbound_generic_not_core_eligible"


def classify_method_family(text: str) -> str:
    checks = [
        ("conical_akcelik_davidson_alternative_vdf", r"\b(conical|akcelik|akçelik|davidson|spiess|exponential)\b"),
        ("fd_density_based_vdf", r"fundamental diagram|density[- ]based|macroscopic fundamental diagram|MFD"),
        ("hgv_truck_multiclass_adjustment", r"heavy vehicle|HGV|truck|multi[- ]class|vehicle class|car-truck"),
        ("road_class_facility_specific_calibration", r"road class|road type|facility[- ]specific|freeway|expressway|urban road|rural road|roadway segment"),
        ("interrupted_vs_uninterrupted_flow", r"interrupted|uninterrupted|signal|intersection|arterial"),
        ("stochastic_capacity_reliability", r"stochastic capacity|reliability|variability|probabilistic|random capacity"),
        ("parameter_uncertainty", r"parameter uncertainty|uncertainty.*parameter|sensitivity.*parameter"),
        ("dynamic_adaptive_bpr", r"dynamic|adaptive|time[- ]varying|quasi[- ]dynamic"),
        ("road_impedance_link_performance_function", r"road impedance|traffic impedance|link performance|link cost"),
        ("calibrated_bpr", r"calibrat|recalibrat|modified BPR|BPR.*parameter"),
        ("original_static_bpr", r"\bBPR\b|Bureau of Public Roads"),
    ]
    for label, pattern in checks:
        if re.search(pattern, text, re.I):
            return label
    return "method_family_unclear"


def title_or_doc_contextual(record: dict[str, str]) -> bool:
    title_doc = " ".join([clean(record.get("title", "")), clean(record.get("document_type", ""))])
    return bool(re.search(r"\b(review|survey|manual|handbook|guideline|standard|history|overview|bibliometric)\b", title_doc, re.I)) and not bool(
        re.search(r"manual[- ]based|highway capacity manual[- ]based", title_doc, re.I)
    )


def suggest_label(record: dict[str, str]) -> dict[str, str]:
    text = screen_text(record)
    function_signal = has_function_signal(text) or has_bound_travel_time_function(text)
    family = classify_method_family(text)

    if title_or_doc_contextual(record):
        return {
            "suggested_screening_label": "contextual_background",
            "suggested_reason": "Review, manual, standard, survey, or historical/background source.",
            "method_family": family,
        }

    if nonroad_domain_without_road_method(text):
        return {
            "suggested_screening_label": "exclude_out_of_scope",
            "suggested_reason": "Non-road or generic transport mode without BPR/VDF method contribution.",
            "method_family": family,
        }

    if re.search(r"\b(ETA|arrival time|travel time prediction|forecasting|LSTM|GRU|transformer|machine learning|deep learning)\b", text, re.I) and not function_signal:
        return {
            "suggested_screening_label": "exclude_out_of_scope",
            "suggested_reason": "Generic travel time prediction or ML forecasting without BPR/VDF linkage.",
            "method_family": family,
        }

    if re.search(r"\b(emission|electric vehicle|EV charging|pricing|toll|evacuation|network design|route guidance|routing)\b", text, re.I) and not re.search(
        r"calibrat|validat|compar|parameter|modified BPR|volume[- ]delay function|link performance function|road impedance",
        text,
        re.I,
    ):
        return {
            "suggested_screening_label": "exclude_application_only",
            "suggested_reason": "Application context uses network costs without evident BPR/VDF method contribution.",
            "method_family": family,
        }

    if not function_signal:
        return {
            "suggested_screening_label": "exclude_out_of_scope",
            "suggested_reason": "No BPR/VDF/link-performance/road-impedance function signal in metadata.",
            "method_family": family,
        }

    if re.search(
        r"\b(propos\w*|develop\w*|deriv\w*|formulat\w*|modif\w*|improv\w*|revis\w*|extension|new|novel|framework|"
        r"fundamental diagram|conical|akcelik|akçelik|davidson|spiess|stochastic|dynamic|adaptive|signal[- ]aware|"
        r"weather[- ]adjusted|truck[- ]adjusted|oversaturation)\b",
        text,
        re.I,
    ):
        return {
            "suggested_screening_label": "include_core_A_original_method",
            "suggested_reason": "Function signal plus original formulation, modification, or method-structure contribution.",
            "method_family": family,
        }

    has_method_evidence = bool(
        re.search(
            r"calibrat\w*|recalibrat\w*|estimat\w*|validat\w*|compar\w*|transferab\w*|parameter[- ]validity|"
            r"uncertainty|sensitivity|benchmark|multiple functions|field evaluation",
            text,
            re.I,
        )
    )
    one_off_place = bool(
        re.search(r"\b(case study|local|city|urban roads in|corridor in|network in|Delhi|Korea|Iraq|Malaysia|Greek|Sydney)\b", text, re.I)
    )
    has_generalising_signal = bool(
        re.search(r"compar\w*|transferab\w*|uncertainty|sensitivity|parameter[- ]validity|multiple functions|framework|methodology|benchmark", text, re.I)
    )
    if has_method_evidence and has_generalising_signal:
        return {
            "suggested_screening_label": "include_core_B_method_evidence",
            "suggested_reason": "Function signal plus generalisable calibration, validation, comparison, uncertainty, or parameter evidence.",
            "method_family": family,
        }
    if has_method_evidence or one_off_place:
        return {
            "suggested_screening_label": "structured_secondary",
            "suggested_reason": "Local calibration/validation or structured method evidence without clear generalisable method contribution.",
            "method_family": family,
        }

    if re.search(r"\b(assignment|equilibrium|planning|route choice|network model)\b", text, re.I):
        return {
            "suggested_screening_label": "exclude_application_only",
            "suggested_reason": "Likely uses BPR/VDF as an assignment or planning input without evident method contribution.",
            "method_family": family,
        }

    return {
        "suggested_screening_label": "maybe_full_text_required",
        "suggested_reason": "BPR/VDF-related metadata present but contribution cannot be determined from metadata.",
        "method_family": family,
    }


def build_screening_worklist() -> None:
    df = pd.read_csv(PROCESSED / "deduplicated_records_manual.csv", dtype=str).fillna("")
    rows = []
    for record in df.to_dict("records"):
        suggestion = suggest_label(record)
        text = screen_text(record)
        rows.append(
            {
                **record,
                **suggestion,
                "screening_rationale": suggestion["suggested_reason"],
                "travel_time_function_scope_flag": travel_time_function_scope_flag(text),
                "bpr_scope_flag": bpr_scope_flag(text),
                "human_decision": "",
                "human_reason": "",
                "reviewer_notes": "",
                "decision_authority": "human_decision_required",
            }
        )
    worklist = pd.DataFrame(rows)
    worklist.to_csv(PROCESSED / "screening_worklist_manual.csv", index=False)
    ft_labels = {"include_core_A_original_method", "include_core_B_method_evidence", "structured_secondary", "maybe_full_text_required"}
    worklist[worklist["suggested_screening_label"].isin(ft_labels)].to_csv(PROCESSED / "full_text_eligibility_worklist.csv", index=False)
    core_labels = {"include_core_A_original_method", "include_core_B_method_evidence"}
    exclusion_labels = {"exclude_application_only", "exclude_out_of_scope"}
    worklist[worklist["suggested_screening_label"].isin(core_labels)].to_csv(PROCESSED / "core_synthesis_candidate_worklist.csv", index=False)
    worklist[worklist["suggested_screening_label"] == "contextual_background"].to_csv(PROCESSED / "contextual_background_records.csv", index=False)
    worklist[worklist["suggested_screening_label"].isin(exclusion_labels)].to_csv(PROCESSED / "title_abstract_exclusion_candidates.csv", index=False)
    worklist[
        worklist["bpr_scope_flag"].isin(
            [
                "ambiguous_standalone_bpr_not_core_eligible_without_manual_confirmation",
                "brp_possible_typo_requires_manual_check",
            ]
        )
    ].to_csv(LOGS / "bpr_scope_audit.csv", index=False)
    worklist[worklist["travel_time_function_scope_flag"] != "not_mentioned"].to_csv(LOGS / "travel_time_function_boundary_audit.csv", index=False)


def normalise_old_broad_record(row: dict[str, str], source_name: str, idx: int) -> dict[str, str]:
    title = first(row, ["title", "Title"])
    abstract = first(row, ["abstract", "Abstract"])
    authors = first(row, ["authors", "Authors"])
    year = parse_year(first(row, ["year", "Year"]))
    venue = first(row, ["venue", "Source title", "journal"])
    doi = extract_doi(first(row, ["doi", "DOI"]))
    keywords = first(row, ["keywords", "Keywords"])
    return {
        "raw_record_id": f"SUPP{idx:06d}",
        "source_type": "previous_broad_review_recovery",
        "database": first(row, ["source_database", "database", "source_databases"]) or source_name,
        "query_no": "",
        "source_file": source_name,
        "source_row_id": first(row, ["record_id", "review_record_id", "source_row_id"]) or f"{source_name}:{idx}",
        "title": title,
        "title_norm": normalise_title(title),
        "authors": authors,
        "year": year,
        "venue": venue,
        "doi": doi,
        "document_type": first(row, ["document_type", "Document Type"]),
        "abstract": abstract,
        "keywords": keywords,
    }


def build_supplementary_recovery() -> None:
    config = load_config()
    manual = pd.read_csv(PROCESSED / "deduplicated_records_manual.csv", dtype=str).fillna("")
    manual_doi = set(manual["doi"].str.lower()) - {""}
    manual_title = set(manual["title_norm"]) - {""}

    source_paths = config.get("previous_broad_review_sources", {})
    candidates: list[dict[str, str]] = []
    idx = 0
    for source_name, rel_path in source_paths.items():
        path = (PROJECT_ROOT / rel_path).resolve()
        if not path.exists():
            continue
        df = pd.read_csv(path, dtype=str).fillna("")
        for row in df.to_dict("records"):
            idx += 1
            record = normalise_old_broad_record(row, source_name, idx)
            if (record["doi"] and record["doi"].lower() in manual_doi) or (record["title_norm"] and record["title_norm"] in manual_title):
                continue
            suggestion = suggest_label(record)
            if suggestion["suggested_screening_label"] in {
                "include_core_A_original_method",
                "include_core_B_method_evidence",
                "structured_secondary",
                "maybe_full_text_required",
            } and suggestion["method_family"] != "method_family_unclear":
                text = screen_text(record)
                candidates.append(
                    {
                        **record,
                        **suggestion,
                        "screening_rationale": suggestion["suggested_reason"],
                        "travel_time_function_scope_flag": travel_time_function_scope_flag(text),
                        "bpr_scope_flag": bpr_scope_flag(text),
                        "recovery_reason": "absent_from_manual_exports_and_matches_new_eligibility_with_method_family_signal",
                    }
                )
    pd.DataFrame(candidates).to_csv(PROCESSED / "supplementary_recovery_candidates.csv", index=False)


def build_method_extraction_stub() -> None:
    work = pd.read_csv(PROCESSED / "screening_worklist_manual.csv", dtype=str).fillna("")
    supp_path = PROCESSED / "supplementary_recovery_candidates.csv"
    supp = pd.read_csv(supp_path, dtype=str).fillna("") if supp_path.exists() else pd.DataFrame()
    extraction_labels = {"include_core_A_original_method", "include_core_B_method_evidence", "structured_secondary"}
    records = [r for r in work.to_dict("records") if r["suggested_screening_label"] in extraction_labels]
    records.extend(supp.to_dict("records"))
    rows = []
    for record in records:
        text = screen_text(record)
        rows.append(
            {
                "review_record_id": record.get("review_record_id", record.get("raw_record_id", "")),
                "source_type": record.get("source_type", "main_database_search"),
                "title": record.get("title", ""),
                "year": record.get("year", ""),
                "venue": record.get("venue", ""),
                "suggested_screening_label": record.get("suggested_screening_label", ""),
                "method_family": record.get("method_family", classify_method_family(text)),
                "function_signal": "yes" if has_function_signal(text) or has_bound_travel_time_function(text) else "no",
                "travel_time_function_boundary": travel_time_function_scope_flag(text),
                "bpr_scope_flag": bpr_scope_flag(text),
                "evidence_layer": "metadata_candidate",
                "human_decision": record.get("human_decision", ""),
            }
        )
    pd.DataFrame(rows).to_csv(EXTRACTED / "method_evolution_extraction_stub.csv", index=False)


def load_seeds() -> dict:
    return yaml.safe_load(SEED_PATH.read_text(encoding="utf-8"))


def seed_matches(title_norm: str, keywords: list[str]) -> bool:
    return all(normalise_title(keyword) in title_norm for keyword in keywords)


def seed_recall_audit() -> None:
    seeds = load_seeds()["seeds"]
    manual = pd.read_csv(PROCESSED / "deduplicated_records_manual.csv", dtype=str).fillna("")
    supp = pd.read_csv(PROCESSED / "supplementary_recovery_candidates.csv", dtype=str).fillna("")
    rows = []
    for seed in seeds:
        keywords = seed["title_keywords"]
        manual_hits = manual[manual["title_norm"].apply(lambda title: seed_matches(title, keywords))]
        supp_hits = supp[supp["title_norm"].apply(lambda title: seed_matches(title, keywords))] if not supp.empty else pd.DataFrame()
        if len(manual_hits):
            status = "present_in_manual_exports"
            match_ids = ";".join(manual_hits["review_record_id"].astype(str).head(5))
        elif len(supp_hits):
            status = "recoverable_through_supplementary_search"
            match_ids = ";".join(supp_hits["raw_record_id"].astype(str).head(5))
        else:
            status = "missing_due_to_query_limitation"
            match_ids = ""
        rows.append(
            {
                "seed_id": seed["seed_id"],
                "method_family": seed["method_family"],
                "title_keywords": ";".join(keywords),
                "status": status,
                "matched_record_ids": match_ids,
                "notes": seed.get("notes", ""),
            }
        )
    pd.DataFrame(rows).to_csv(LOGS / "seed_recall_audit.csv", index=False)


def method_family_saturation_audit() -> None:
    config = load_seeds()
    expected = config["method_families"]
    extraction = pd.read_csv(EXTRACTED / "method_evolution_extraction_stub.csv", dtype=str).fillna("")
    counts = Counter(extraction["method_family"]) if not extraction.empty else Counter()
    rows = []
    for family in expected:
        count = counts.get(family, 0)
        rows.append(
            {
                "method_family": family,
                "metadata_candidate_records": str(count),
                "status": "covered_in_candidate_set" if count else "not_yet_covered_or_needs_supplementary_check",
            }
        )
    pd.DataFrame(rows).to_csv(LOGS / "method_family_saturation_audit.csv", index=False)


def prisma_counts() -> list[dict[str, str]]:
    source = pd.read_csv(LOGS / "source_audit.csv", dtype=str).fillna("")
    raw = pd.read_csv(PROCESSED / "raw_records_manual_normalised.csv", dtype=str).fillna("")
    dedup = pd.read_csv(PROCESSED / "deduplicated_records_manual.csv", dtype=str).fillna("")
    work = pd.read_csv(PROCESSED / "screening_worklist_manual.csv", dtype=str).fillna("")
    supp = pd.read_csv(PROCESSED / "supplementary_recovery_candidates.csv", dtype=str).fillna("")
    label_counts = Counter(work["suggested_screening_label"])
    return [
        {"stage": "main_database_queries", "records": str(len(source)), "status": "complete"},
        {"stage": "main_database_raw_records_parsed", "records": str(len(raw)), "status": "complete"},
        {"stage": "duplicates_removed_main_database", "records": str(max(len(raw) - len(dedup), 0)), "status": "complete"},
        {"stage": "main_database_deduplicated_records", "records": str(len(dedup)), "status": "complete"},
        {"stage": "supplementary_recovery_candidates", "records": str(len(supp)), "status": "candidate_not_final"},
        {"stage": "screened_records_title_abstract_pending_human", "records": str(len(work)), "status": "advisory"},
        {"stage": "suggested_include_core_A_original_method", "records": str(label_counts.get("include_core_A_original_method", 0)), "status": "advisory"},
        {"stage": "suggested_include_core_B_method_evidence", "records": str(label_counts.get("include_core_B_method_evidence", 0)), "status": "advisory"},
        {"stage": "suggested_structured_secondary", "records": str(label_counts.get("structured_secondary", 0)), "status": "advisory"},
        {"stage": "suggested_contextual_background_non_core", "records": str(label_counts.get("contextual_background", 0)), "status": "advisory"},
        {"stage": "suggested_exclude_application_only", "records": str(label_counts.get("exclude_application_only", 0)), "status": "advisory"},
        {"stage": "suggested_exclude_out_of_scope", "records": str(label_counts.get("exclude_out_of_scope", 0)), "status": "advisory"},
        {"stage": "suggested_maybe_full_text_required", "records": str(label_counts.get("maybe_full_text_required", 0)), "status": "advisory"},
        {"stage": "human_screening_completed", "records": str((work["human_decision"].str.strip() != "").sum()), "status": "not_started" if (work["human_decision"].str.strip() != "").sum() == 0 else "in_progress"},
        {"stage": "final_included_core_records", "records": "0", "status": "not_available_until_human_full_text_screening"},
    ]


def write_outputs() -> None:
    counts = prisma_counts()
    pd.DataFrame(counts).to_csv(TABLES / "prisma_v2_counts.csv", index=False)
    work = pd.read_csv(PROCESSED / "screening_worklist_manual.csv", dtype=str).fillna("")
    pd.DataFrame(Counter(work["suggested_screening_label"]).items(), columns=["suggested_screening_label", "records"]).to_csv(
        TABLES / "screening_label_counts.csv", index=False
    )
    extraction = pd.read_csv(EXTRACTED / "method_evolution_extraction_stub.csv", dtype=str).fillna("")
    if not extraction.empty:
        pd.crosstab(extraction["method_family"], extraction["suggested_screening_label"]).to_csv(TABLES / "method_family_by_screening_label.csv")
    write_prisma_markdown(counts)
    write_prisma_mermaid(counts)
    write_validation_log()


def write_prisma_markdown(counts: list[dict[str, str]]) -> None:
    lines = [
        "# PRISMA v2 Candidate Counts",
        "",
        "Counts are generated from manual exports and advisory metadata screening.",
        "Final included counts require human title/abstract and full-text screening.",
        "",
        "| stage | records | status |",
        "| --- | ---: | --- |",
    ]
    for row in counts:
        lines.append(f"| {row['stage']} | {row['records']} | {row['status']} |")
    lines.append("")
    (LOGS / "prisma_v2_counts.md").write_text("\n".join(lines), encoding="utf-8")


def write_prisma_mermaid(counts: list[dict[str, str]]) -> None:
    lookup = {row["stage"]: row["records"] for row in counts}
    lines = [
        "# PRISMA v2 Flow Diagram Draft",
        "",
        "This is a count-driven draft. Final included counts require human screening and full-text eligibility.",
        "",
        "```mermaid",
        "flowchart TD",
        f'  A["Manual database records parsed<br/>n = {lookup["main_database_raw_records_parsed"]}"]',
        f'  B["Duplicates removed<br/>n = {lookup["duplicates_removed_main_database"]}"]',
        f'  C["Manual-export records after deduplication<br/>n = {lookup["main_database_deduplicated_records"]}"]',
        f'  D["Title/abstract screening worklist<br/>n = {lookup["screened_records_title_abstract_pending_human"]}<br/>human screening pending"]',
        f'  E["Advisory core A original-method candidates<br/>n = {lookup["suggested_include_core_A_original_method"]}"]',
        f'  F["Advisory core B method-evidence candidates<br/>n = {lookup["suggested_include_core_B_method_evidence"]}"]',
        f'  G["Structured secondary candidates<br/>n = {lookup["suggested_structured_secondary"]}"]',
        f'  H["Contextual background, non-core<br/>n = {lookup["suggested_contextual_background_non_core"]}"]',
        f'  I["Advisory title/abstract exclusions<br/>application-only n = {lookup["suggested_exclude_application_only"]}<br/>out-of-scope n = {lookup["suggested_exclude_out_of_scope"]}"]',
        f'  J["Maybe full text required<br/>n = {lookup["suggested_maybe_full_text_required"]}"]',
        f'  K["Previous broad-review supplementary recovery candidates<br/>n = {lookup["supplementary_recovery_candidates"]}<br/>not main database search"]',
        '  L["Final core included records<br/>not available until human full-text screening"]',
        "  A --> B --> C --> D",
        "  D --> E",
        "  D --> F",
        "  D --> G",
        "  D --> H",
        "  D --> I",
        "  D --> J",
        "  K -. seed recall / saturation only .-> J",
        "  E --> L",
        "  F --> L",
        "```",
        "",
    ]
    (FIGURES / "prisma_v2_flow_mermaid.md").write_text("\n".join(lines), encoding="utf-8")


def write_validation_log() -> None:
    expected = [
        PROCESSED / "raw_records_manual_normalised.csv",
        PROCESSED / "deduplicated_records_manual.csv",
        PROCESSED / "duplicate_clusters_manual.csv",
        PROCESSED / "screening_worklist_manual.csv",
        PROCESSED / "full_text_eligibility_worklist.csv",
        PROCESSED / "core_synthesis_candidate_worklist.csv",
        PROCESSED / "contextual_background_records.csv",
        PROCESSED / "title_abstract_exclusion_candidates.csv",
        PROCESSED / "supplementary_recovery_candidates.csv",
        EXTRACTED / "method_evolution_extraction_stub.csv",
        LOGS / "source_audit.csv",
        LOGS / "source_audit.md",
        LOGS / "parse_warnings.csv",
        LOGS / "query_manifest.csv",
        LOGS / "bpr_scope_audit.csv",
        LOGS / "travel_time_function_boundary_audit.csv",
        LOGS / "seed_recall_audit.csv",
        LOGS / "method_family_saturation_audit.csv",
        LOGS / "prisma_v2_counts.md",
        TABLES / "prisma_v2_counts.csv",
        TABLES / "screening_label_counts.csv",
        FIGURES / "prisma_v2_flow_mermaid.md",
    ]
    lines = ["# PRISMA v2 Pipeline Validation", ""]
    ok = True
    for path in expected:
        exists = path.exists()
        ok = ok and exists
        lines.append(f"- {'PASS' if exists else 'FAIL'} `{path.relative_to(PROJECT_ROOT)}`")
    lines.extend(["", f"- Overall status: {'PASS' if ok else 'FAIL'}", ""])
    (LOGS / "pipeline_validation.md").write_text("\n".join(lines), encoding="utf-8")
    if not ok:
        raise RuntimeError("PRISMA v2 validation failed")


def run_all() -> None:
    ensure_dirs()
    build_manual_normalised()
    deduplicate_manual()
    build_screening_worklist()
    build_supplementary_recovery()
    build_method_extraction_stub()
    seed_recall_audit()
    method_family_saturation_audit()
    write_outputs()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage",
        nargs="?",
        default="all",
        choices=[
            "all",
            "normalise",
            "dedupe",
            "screen",
            "supplementary",
            "extract",
            "audits",
            "outputs",
        ],
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    ensure_dirs()
    if args.stage == "all":
        run_all()
    elif args.stage == "normalise":
        build_manual_normalised()
    elif args.stage == "dedupe":
        deduplicate_manual()
    elif args.stage == "screen":
        build_screening_worklist()
    elif args.stage == "supplementary":
        build_supplementary_recovery()
    elif args.stage == "extract":
        build_method_extraction_stub()
    elif args.stage == "audits":
        seed_recall_audit()
        method_family_saturation_audit()
    elif args.stage == "outputs":
        write_outputs()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
