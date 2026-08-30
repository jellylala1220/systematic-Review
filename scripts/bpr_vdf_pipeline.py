#!/usr/bin/env python3
"""Pipeline utilities for the BPR/VDF systematic review workspace.

The pipeline is deliberately metadata-first. It creates a reproducible candidate
universe, advisory screening worklists, and preliminary synthesis artefacts
without pretending that automated labels are final human screening decisions.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd
import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config" / "source_files.yaml"
RAW_EXPORTS = PROJECT_ROOT / "data" / "raw_exports"
RAW_FILTERED = PROJECT_ROOT / "data" / "raw_filtered"
PROCESSED = PROJECT_ROOT / "data" / "processed"
EXTRACTED = PROJECT_ROOT / "data" / "extracted"
TABLES = PROJECT_ROOT / "outputs" / "tables"
FIGURES = PROJECT_ROOT / "outputs" / "figures"
LOGS = PROJECT_ROOT / "outputs" / "logs"
DRAFTS = PROJECT_ROOT / "outputs" / "drafts"


TERM_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("volume_delay_function", re.compile(r"\bvolume[- ]delay function(s)?\b", re.I)),
    ("bpr_function", re.compile(r"\bBPR[- ]?function(s)?\b", re.I)),
    ("standalone_bpr", re.compile(r"\bBPR\b", re.I)),
    ("bureau_of_public_roads", re.compile(r"\bBureau of Public Roads\b", re.I)),
    ("link_performance_function", re.compile(r"\blink performance function(s)?\b", re.I)),
    ("brp_typo_flag", re.compile(r"\bBRP\b", re.I)),
]


NOISY_SEARCH_FIELDS = re.compile(
    r"cited reference|references|address|affiliation|funding|email|orcid|researcher|"
    r"correspondence|terms of use|author\(s\) id|authors with affiliations",
    re.I,
)


@dataclass(frozen=True)
class ExportSpec:
    database: str
    filename: str
    path: Path


def ensure_dirs() -> None:
    for path in [RAW_FILTERED, PROCESSED, EXTRACTED, TABLES, FIGURES, LOGS, DRAFTS]:
        path.mkdir(parents=True, exist_ok=True)


def load_export_specs(config_path: Path = CONFIG_PATH) -> list[ExportSpec]:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    raw_dir = PROJECT_ROOT / config.get("raw_exports_dir", "data/raw_exports")
    specs: list[ExportSpec] = []
    for database, filenames in config["databases"].items():
        for filename in filenames:
            specs.append(ExportSpec(database=database, filename=filename, path=raw_dir / filename))
    return specs


def read_export(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in {".xlsx", ".xls"}:
        return pd.read_excel(path, dtype=str)
    try:
        return pd.read_csv(path, dtype=str, encoding="utf-8-sig", encoding_errors="replace")
    except TypeError:
        return pd.read_csv(path, dtype=str, encoding="utf-8-sig")


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return re.sub(r"\s+", " ", text)


def first_value(row: pd.Series, fields: Iterable[str]) -> str:
    for field in fields:
        if field in row.index:
            value = clean(row.get(field))
            if value:
                return value
    return ""


def join_values(row: pd.Series, fields: Iterable[str], sep: str = "; ") -> str:
    values = [clean(row.get(field)) for field in fields if field in row.index]
    return sep.join(v for v in values if v)


def parse_year(text: str) -> str:
    match = re.search(r"(19|20)\d{2}", clean(text))
    return match.group(0) if match else ""


def extract_doi(*values: str) -> str:
    joined = " ".join(clean(v) for v in values)
    if not joined:
        return ""
    joined = joined.replace("https://doi.org/", "doi:").replace("http://dx.doi.org/", "doi:")
    match = re.search(r"10\.\d{4,9}/[^\s\"<>;,]+", joined, flags=re.I)
    if not match:
        return ""
    return match.group(0).rstrip(".").lower()


def normalise_title(title: str) -> str:
    text = unicodedata.normalize("NFKD", clean(title)).encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def stable_hash(text: str, length: int = 12) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:length]


def searchable_metadata_blob(row: pd.Series) -> str:
    chunks: list[str] = []
    for field in row.index:
        if NOISY_SEARCH_FIELDS.search(str(field)):
            continue
        value = clean(row.get(field))
        if value:
            chunks.append(value)
    return " ".join(chunks)


def detect_terms(text: str) -> list[str]:
    return [name for name, pattern in TERM_PATTERNS if pattern.search(text or "")]


def normalise_record(row: pd.Series, spec: ExportSpec, source_row_number: int) -> dict[str, str]:
    database = spec.database
    if database == "Scopus":
        title = first_value(row, ["Title"])
        abstract = first_value(row, ["Abstract"])
        authors = first_value(row, ["Authors"])
        year = parse_year(first_value(row, ["Year"]))
        venue = first_value(row, ["Source title", "Abbreviated Source Title"])
        keywords = join_values(row, ["Author Keywords", "Index Keywords"])
        doi = extract_doi(first_value(row, ["DOI"]), first_value(row, ["Link"]))
        source_uid = first_value(row, ["EID"])
        document_type = first_value(row, ["Document Type"])
    elif database == "Web of Science":
        title = first_value(row, ["Article Title"])
        abstract = first_value(row, ["Abstract"])
        authors = first_value(row, ["Authors", "Author Full Names"])
        year = parse_year(first_value(row, ["Publication Year", "Publication Date"]))
        venue = first_value(row, ["Source Title", "Book Series Title"])
        keywords = join_values(row, ["Author Keywords", "Keywords Plus", "WoS Categories", "Research Areas"])
        doi = extract_doi(first_value(row, ["DOI"]), first_value(row, ["DOI Link"]), first_value(row, ["Book DOI"]))
        source_uid = first_value(row, ["UT (Unique WOS ID)", "Web of Science Record"])
        document_type = first_value(row, ["Document Type", "Publication Type"])
    elif database == "TRID":
        title = first_value(row, ["Title", "ForeignTitle"])
        abstract = first_value(row, ["Abstract"])
        author_fields = [f"Author{i}" for i in range(1, 11)]
        authors = join_values(row, author_fields)
        year = parse_year(first_value(row, ["Publication date", "Created date"]))
        venue = first_value(row, ["Serial", "Conference", "Source agency"])
        keywords = join_values(row, ["Index terms", "Subject areas"])
        doi = extract_doi(first_value(row, ["Record URL1"]), first_value(row, ["Record URL2"]), first_value(row, ["Record URL3"]))
        source_uid = first_value(row, ["RecordID", "Accession number"])
        document_type = first_value(row, ["Record type", "Media type"])
    elif database == "IEEE Xplore":
        title = first_value(row, ["Document Title"])
        abstract = first_value(row, ["Abstract"])
        authors = first_value(row, ["Authors"])
        year = parse_year(first_value(row, ["Publication Year", "Issue Date", "Online Date"]))
        venue = first_value(row, ["Publication Title"])
        keywords = join_values(row, ["Author Keywords", "IEEE Terms", "Mesh_Terms"])
        doi = extract_doi(first_value(row, ["DOI"]), first_value(row, ["PDF Link"]))
        source_uid = first_value(row, ["Document Identifier"])
        document_type = first_value(row, ["License", "Publisher"])
    else:
        title = first_value(row, ["Title", "Article Title", "Document Title"])
        abstract = first_value(row, ["Abstract"])
        authors = first_value(row, ["Authors"])
        year = parse_year(searchable_metadata_blob(row))
        venue = first_value(row, ["Source title", "Source Title", "Publication Title", "Serial"])
        keywords = ""
        doi = extract_doi(searchable_metadata_blob(row))
        source_uid = ""
        document_type = ""

    priority_blob = " ".join([title, abstract, keywords, venue])
    metadata_blob = searchable_metadata_blob(row)
    terms = sorted(set(detect_terms(priority_blob) + detect_terms(metadata_blob)))
    source_row_id = f"{spec.filename}:{source_row_number}"

    return {
        "source_row_id": source_row_id,
        "source_database": database,
        "source_file": spec.filename,
        "source_query_group": query_group_from_filename(spec.filename),
        "source_uid": source_uid,
        "title": title,
        "authors": authors,
        "year": year,
        "venue": venue,
        "doi": doi,
        "document_type": document_type,
        "abstract": abstract,
        "keywords": keywords,
        "term_hits": ";".join(terms),
        "term_hit_count": str(len(terms)),
        "brp_typo_only": str(terms == ["brp_typo_flag"]).lower(),
        "search_text_sha1": stable_hash(priority_blob + metadata_blob, 16),
    }


def query_group_from_filename(filename: str) -> str:
    lower = filename.lower()
    if "q1" in lower:
        return "Q1_general"
    if "q2" in lower:
        return "Q2_route_link_eta"
    if "q3" in lower:
        return "Q3_reliability_uncertainty"
    if "q4" in lower:
        return "Q4_planning_vdf"
    return "unknown"


def build_manifest_and_filter() -> None:
    ensure_dirs()
    specs = load_export_specs()
    manifest_rows: list[dict[str, str]] = []
    hit_rows: list[dict[str, str]] = []

    for spec in specs:
        if not spec.path.exists():
            manifest_rows.append({
                "source_database": spec.database,
                "source_file": spec.filename,
                "status": "missing",
                "total_rows": "0",
                "term_hit_rows": "0",
            })
            continue
        df = read_export(spec.path)
        term_hit_count = 0
        for i, (_, row) in enumerate(df.iterrows(), start=1):
            record = normalise_record(row, spec, i)
            if record["term_hits"]:
                term_hit_count += 1
                record["raw_hit_id"] = f"RAWHIT{len(hit_rows) + 1:06d}"
                hit_rows.append(record)
        manifest_rows.append({
            "source_database": spec.database,
            "source_file": spec.filename,
            "status": "ok",
            "total_rows": str(len(df)),
            "term_hit_rows": str(term_hit_count),
        })

    manifest = pd.DataFrame(manifest_rows)
    hits = pd.DataFrame(hit_rows)
    manifest.to_csv(LOGS / "source_manifest.csv", index=False)
    hits.to_csv(RAW_FILTERED / "bpr_vdf_term_hits.csv", index=False)
    write_manifest_markdown(manifest)
    write_filter_summary(manifest, hits)


def write_manifest_markdown(manifest: pd.DataFrame) -> None:
    lines = ["# Source Manifest", "", "Copied raw exports used for the narrowed BPR/VDF review.", ""]
    lines.append("| database | file | status | total rows | term-hit rows |")
    lines.append("| --- | --- | --- | ---: | ---: |")
    for row in manifest.to_dict("records"):
        lines.append(
            f"| {row['source_database']} | `{row['source_file']}` | {row['status']} | "
            f"{row['total_rows']} | {row['term_hit_rows']} |"
        )
    lines.extend([
        "",
        "Term-hit rows are preliminary metadata hits, not final included studies.",
    ])
    (LOGS / "source_manifest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_filter_summary(manifest: pd.DataFrame, hits: pd.DataFrame) -> None:
    total_rows = int(manifest["total_rows"].astype(int).sum()) if not manifest.empty else 0
    total_hits = len(hits)
    by_db = hits.groupby("source_database").size().reset_index(name="term_hit_rows") if not hits.empty else pd.DataFrame()
    by_term = Counter()
    for value in hits.get("term_hits", []):
        by_term.update(t for t in str(value).split(";") if t)

    lines = [
        "# BPR/VDF Term Filter Summary",
        "",
        f"- Raw rows scanned: {total_rows}",
        f"- Term-hit rows retained: {total_hits}",
        "",
        "## Term-hit rows by database",
        "",
        "| database | term-hit rows |",
        "| --- | ---: |",
    ]
    if by_db.empty:
        lines.append("| none | 0 |")
    else:
        for row in by_db.to_dict("records"):
            lines.append(f"| {row['source_database']} | {row['term_hit_rows']} |")
    lines.extend(["", "## Hit terms", "", "| term | rows |", "| --- | ---: |"])
    for term, count in by_term.most_common():
        lines.append(f"| {term} | {count} |")
    lines.extend([
        "",
        "`brp_typo_flag` is a manual-review flag only and does not support inclusion by itself.",
    ])
    (LOGS / "term_filter_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def dedupe_key(record: dict[str, str]) -> str:
    doi = clean(record.get("doi"))
    if doi:
        return "doi:" + doi.lower()
    title_norm = normalise_title(record.get("title", ""))
    year = clean(record.get("year"))
    if title_norm:
        return "title_year:" + title_norm + "|" + year
    return "source:" + clean(record.get("source_row_id", ""))


def merge_group(records: list[dict[str, str]], idx: int) -> dict[str, str]:
    best = max(records, key=lambda r: (len(clean(r.get("abstract"))), len(clean(r.get("title")))))
    databases = sorted({clean(r.get("source_database")) for r in records if clean(r.get("source_database"))})
    files = sorted({clean(r.get("source_file")) for r in records if clean(r.get("source_file"))})
    query_groups = sorted({clean(r.get("source_query_group")) for r in records if clean(r.get("source_query_group"))})
    terms = sorted({term for r in records for term in clean(r.get("term_hits")).split(";") if term})
    dois = sorted({clean(r.get("doi")) for r in records if clean(r.get("doi"))})
    source_ids = sorted({clean(r.get("source_row_id")) for r in records if clean(r.get("source_row_id"))})
    title_norm = normalise_title(best.get("title", ""))
    return {
        "review_record_id": f"BPRVDF{idx:06d}",
        "dedupe_key": dedupe_key(best),
        "title_norm": title_norm,
        "title": clean(best.get("title")),
        "authors": clean(best.get("authors")),
        "year": clean(best.get("year")),
        "venue": clean(best.get("venue")),
        "doi": dois[0] if dois else "",
        "document_type": clean(best.get("document_type")),
        "abstract": clean(best.get("abstract")),
        "keywords": clean(best.get("keywords")),
        "source_databases": ";".join(databases),
        "source_files": ";".join(files),
        "source_query_groups": ";".join(query_groups),
        "source_row_ids": ";".join(source_ids),
        "term_hits": ";".join(terms),
        "term_hit_count": str(len(terms)),
        "duplicate_source_rows": str(len(records)),
        "brp_typo_only": str(terms == ["brp_typo_flag"]).lower(),
    }


def deduplicate_hits() -> None:
    hits_path = RAW_FILTERED / "bpr_vdf_term_hits.csv"
    hits = pd.read_csv(hits_path, dtype=str).fillna("")
    groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    for record in hits.to_dict("records"):
        groups[dedupe_key(record)].append(record)

    merged_rows: list[dict[str, str]] = []
    cluster_rows: list[dict[str, str]] = []
    for idx, (_, records) in enumerate(sorted(groups.items()), start=1):
        merged = merge_group(records, idx)
        merged_rows.append(merged)
        for record in records:
            cluster_rows.append({
                "review_record_id": merged["review_record_id"],
                "dedupe_key": merged["dedupe_key"],
                "source_row_id": record.get("source_row_id", ""),
                "source_database": record.get("source_database", ""),
                "source_file": record.get("source_file", ""),
                "title": record.get("title", ""),
                "doi": record.get("doi", ""),
            })

    pd.DataFrame(merged_rows).to_csv(PROCESSED / "bpr_vdf_deduplicated_records.csv", index=False)
    pd.DataFrame(cluster_rows).to_csv(PROCESSED / "duplicate_clusters.csv", index=False)


CORE_A_PATTERNS = re.compile(
    r"\b(propos\w*|develop\w*|deriv\w*|deduct\w*|formulat\w*|new|novel|conical|function form|"
    r"traffic delay function)\b",
    re.I,
)
CORE_B_PATTERNS = re.compile(
    r"\b(calibrat\w*|recalibrat\w*|validat\w*|estimat\w*|fitt\w*|fit|"
    r"adjust\w*|compar\w*|evaluat\w*|parameter\w*|transferab\w*|sensitivity|"
    r"local conditions|field evaluation)\b",
    re.I,
)
CONTEXTUAL_PATTERNS = re.compile(r"\b(review|survey|history|overview|bibliometric)\b", re.I)
MANUAL_CONTEXT_PATTERNS = re.compile(r"\b(manual|handbook|guideline)\b", re.I)
NONROAD_PUBLIC_TRANSPORT_PATTERNS = re.compile(
    r"\b(transit|public transport|public transportation|bus|rail|metro|passenger waiting|scheduled services|airport)\b",
    re.I,
)
ROAD_METHOD_PATTERNS = re.compile(
    r"\b(road|highway|freeway|motorway|expressway|arterial|street|traffic flow|"
    r"link performance function|BPR function|volume[- ]delay function|travel time function|VDF)\b",
    re.I,
)
APPLICATION_ONLY_PATTERNS = re.compile(
    r"\b(route choice|network design|electric vehicle|ev charging|emission|accessibility|"
    r"pricing|toll|resilience|evacuation|location problem|bus|transit|rail|aviation|"
    r"maritime|pedestrian|parking|shared mobility|lockdown|covid)\b",
    re.I,
)
GENERIC_PREDICTION_PATTERNS = re.compile(
    r"\b(eta prediction|arrival time|short[- ]term travel time prediction|deep learning|"
    r"graph neural network|lstm|gru|transformer|machine learning)\b",
    re.I,
)


def text_for_screening(record: dict[str, str]) -> str:
    return " ".join([
        clean(record.get("title")),
        clean(record.get("abstract")),
        clean(record.get("keywords")),
        clean(record.get("venue")),
        clean(record.get("document_type")),
        clean(record.get("term_hits")),
    ])


def suggest_screening(record: dict[str, str]) -> dict[str, str]:
    text = text_for_screening(record)
    term_hits = clean(record.get("term_hits"))
    title_doc = " ".join([clean(record.get("title")), clean(record.get("document_type"))])

    if record.get("brp_typo_only") == "true":
        return {
            "suggested_screening_label": "manual_review_candidate",
            "core_tier": "",
            "suggested_reason": "BRP typo-only hit; requires manual verification before BPR interpretation.",
        }

    if CONTEXTUAL_PATTERNS.search(title_doc):
        return {
            "suggested_screening_label": "contextual_background_candidate",
            "core_tier": "contextual",
            "suggested_reason": "Review, survey, manual, guideline, or historical/background signal.",
        }

    if NONROAD_PUBLIC_TRANSPORT_PATTERNS.search(text) and not ROAD_METHOD_PATTERNS.search(text):
        return {
            "suggested_screening_label": "exclude_application_or_out_of_scope_candidate",
            "core_tier": "",
            "suggested_reason": "Non-road or public-transport context without a clear road BPR/VDF/link performance function contribution.",
        }

    has_function_signal = any(
        term in term_hits
        for term in [
            "volume_delay_function",
            "bpr_function",
            "standalone_bpr",
            "bureau_of_public_roads",
            "link_performance_function",
        ]
    )
    has_method_language = bool(CORE_A_PATTERNS.search(text))
    has_calibration_language = bool(CORE_B_PATTERNS.search(text))

    if APPLICATION_ONLY_PATTERNS.search(text) and not has_calibration_language and not re.search(
        r"modified BPR|modify.*volume[- ]delay|develop.*volume[- ]delay|link performance function",
        text,
        re.I,
    ):
        return {
            "suggested_screening_label": "exclude_application_or_out_of_scope_candidate",
            "core_tier": "",
            "suggested_reason": "Likely application-only or non-core transport context without clear function-method contribution.",
        }

    if has_function_signal and has_method_language:
        return {
            "suggested_screening_label": "core_A_original_method_candidate",
            "core_tier": "core_A",
            "suggested_reason": "Function-related term plus new/developed/derived/formulated method signal.",
        }

    if has_function_signal and has_calibration_language:
        return {
            "suggested_screening_label": "core_B_methodological_calibration_validation_candidate",
            "core_tier": "core_B",
            "suggested_reason": "Function-related term plus calibration, estimation, validation, comparison, or parameter signal.",
        }

    if GENERIC_PREDICTION_PATTERNS.search(text) and "link_performance_function" not in term_hits and "volume_delay_function" not in term_hits:
        return {
            "suggested_screening_label": "exclude_generic_prediction_candidate",
            "core_tier": "",
            "suggested_reason": "Generic prediction or ML signal without clear BPR/VDF/link performance function method contribution.",
        }

    if has_function_signal:
        return {
            "suggested_screening_label": "manual_review_candidate",
            "core_tier": "",
            "suggested_reason": "BPR/VDF/link performance term present but method contribution is unclear in metadata.",
        }

    return {
        "suggested_screening_label": "exclude_term_noise_candidate",
        "core_tier": "",
        "suggested_reason": "No usable BPR/VDF/link performance function signal after normalisation.",
    }


def prepare_screening_worklist() -> None:
    records = pd.read_csv(PROCESSED / "bpr_vdf_deduplicated_records.csv", dtype=str).fillna("")
    rows: list[dict[str, str]] = []
    for record in records.to_dict("records"):
        suggestion = suggest_screening(record)
        rows.append({
            **record,
            **suggestion,
            "human_decision": "",
            "human_reason": "",
            "reviewer_notes": "",
            "decision_authority": "human_decision_required",
        })
    worklist = pd.DataFrame(rows)
    worklist.to_csv(PROCESSED / "screening_worklist.csv", index=False)
    worklist[worklist["suggested_screening_label"].str.startswith("core_", na=False)].to_csv(
        PROCESSED / "suggested_core_records.csv", index=False
    )
    worklist[worklist["suggested_screening_label"].eq("contextual_background_candidate")].to_csv(
        PROCESSED / "suggested_contextual_records.csv", index=False
    )
    worklist[worklist["suggested_screening_label"].str.startswith("exclude_", na=False)].to_csv(
        PROCESSED / "suggested_excluded_records.csv", index=False
    )


def classify_function_family(text: str) -> str:
    checks = [
        ("conical_vdf", r"\bconical\b"),
        ("hcm_capacity_based_vdf", r"\bHCM\b|highway capacity manual|capacity[- ]based|capacity function"),
        ("stochastic_capacity_reliability_function", r"stochastic|reliability|variability|uncertainty|probabilistic"),
        ("signal_intersection_delay_function", r"signal|intersection|interrupted flow|arterial"),
        ("hybrid_ml_vdf", r"machine learning|neural|data[- ]driven|artificial intelligence|hybrid|deep learning"),
        ("speed_flow_function", r"speed[- ]flow|speed flow|fundamental diagram|greenshields"),
        ("modified_bpr", r"modified BPR|improvement.*BPR|adjust.*BPR|recalibrat|calibrat"),
        ("original_bpr_or_bpr_based", r"\bBPR\b|Bureau of Public Roads"),
        ("link_performance_function", r"link performance function"),
    ]
    for label, pattern in checks:
        if re.search(pattern, text, re.I):
            return label
    return "unclear_vdf_related"


def classify_method_contribution(text: str) -> str:
    checks = [
        ("new_function_form", r"\b(new|novel|propos|develop|derive|deduct|formulat|conical)\b"),
        ("modified_parameters", r"modified|parameter|alpha|beta|capacity|coefficient"),
        ("calibration_reestimation", r"calibrat|recalibrat|estimate|estimation|fitting?|regression"),
        ("validation_or_comparison", r"validat|comparison|compare|evaluation|benchmark"),
        ("environment_specific_adaptation", r"heavy truck|truck|heterogeneous|signal|intersection|arterial|weather|rain|snow|cav|autonomous|hov"),
        ("transferability_assessment", r"transferab|local condition|city|region|country|external validation"),
    ]
    for label, pattern in checks:
        if re.search(pattern, text, re.I):
            return label
    return "application_only_or_unclear"


def classify_road_environment(text: str) -> str:
    checks = [
        ("signalised_network", r"signal|intersection|interrupted flow"),
        ("urban_arterial", r"urban arterial|arterial"),
        ("freeway_motorway", r"freeway|motorway|expressway"),
        ("highway_corridor", r"highway|corridor"),
        ("urban_network", r"urban road network|urban network|city"),
        ("mixed_road_network", r"mixed traffic|mixed network|road network"),
    ]
    for label, pattern in checks:
        if re.search(pattern, text, re.I):
            return label
    return "road_environment_unspecified"


def classify_data_source(text: str) -> str:
    checks = [
        ("loop_detector", r"loop detector|detector"),
        ("floating_car_gps_probe", r"gps|probe|floating car|floating vehicle"),
        ("bluetooth_wifi_reid", r"bluetooth|wifi|wi-fi|automatic vehicle identification|anpr|license plate"),
        ("simulation_synthetic", r"simulation|microsimulation|synthetic|simulator"),
        ("connected_vehicle", r"connected vehicle|cav|autonomous vehicle"),
        ("survey_or_aggregate", r"survey|aggregate|travel demand model|planning model"),
        ("data_driven_multisource", r"multi[- ]source|data[- ]driven|fusion"),
        ("field_counts_or_speed", r"count|volume|speed|flow|traffic data"),
    ]
    for label, pattern in checks:
        if re.search(pattern, text, re.I):
            return label
    return "data_source_unspecified"


def extract_factor_signals(text: str) -> str:
    factors = []
    checks = [
        ("volume_capacity_ratio", r"volume.?capacity|v/c|volume-to-capacity"),
        ("capacity", r"\bcapacity\b"),
        ("traffic_flow_volume", r"\bflow\b|traffic volume|vehicle count"),
        ("speed", r"\bspeed\b"),
        ("heavy_vehicles", r"truck|heavy vehicle|car-truck"),
        ("signal_control", r"signal|intersection|green|cycle"),
        ("weather", r"weather|rain|snow|ice"),
        ("road_geometry", r"gradient|inclination|lane|road geometry|curb parking"),
        ("cav_or_connected_vehicle", r"connected vehicle|autonomous vehicle|CAV"),
    ]
    for label, pattern in checks:
        if re.search(pattern, text, re.I):
            factors.append(label)
    return ";".join(factors) if factors else "not_explicit_in_metadata"


def classify_evaluation_focus(text: str) -> str:
    if re.search(r"calibrat|fit|regression|parameter", text, re.I):
        return "function_fit_or_parameter_calibration"
    if re.search(r"validat|evaluation|field evaluation|comparison|compare", text, re.I):
        return "validation_or_function_comparison"
    if re.search(r"assignment|equilibrium|planning model", text, re.I):
        return "assignment_planning_performance"
    return "evaluation_unclear_in_metadata"


def extract_metric_signals(text: str) -> str:
    metrics = []
    for label, pattern in [
        ("rmse", r"\bRMSE\b|root mean"),
        ("mae", r"\bMAE\b|mean absolute error"),
        ("mape", r"\bMAPE\b|percentage error"),
        ("r_squared", r"\bR\^?2\b|r-squared"),
        ("goodness_of_fit", r"goodness[- ]of[- ]fit|fit"),
        ("assignment_error", r"assignment error|flow error|travel time error"),
    ]:
        if re.search(pattern, text, re.I):
            metrics.append(label)
    return ";".join(metrics) if metrics else "not_explicit_in_metadata"


def build_extraction_matrix() -> None:
    worklist = pd.read_csv(PROCESSED / "screening_worklist.csv", dtype=str).fillna("")
    core = worklist[worklist["suggested_screening_label"].str.startswith("core_", na=False)].copy()
    rows: list[dict[str, str]] = []
    for record in core.to_dict("records"):
        text = text_for_screening(record)
        family = classify_function_family(text)
        contribution = classify_method_contribution(text)
        rows.append({
            "review_record_id": record["review_record_id"],
            "title": record["title"],
            "year": record["year"],
            "venue": record["venue"],
            "source_databases": record["source_databases"],
            "suggested_screening_label": record["suggested_screening_label"],
            "core_tier": record["core_tier"],
            "function_family": family,
            "method_contribution": contribution,
            "function_form_signal": record["term_hits"],
            "calibration_logic": "calibration_or_estimation_signal" if re.search(r"calibrat|estimate|fitting?|parameter|regression", text, re.I) else "not_explicit_in_metadata",
            "road_environment": classify_road_environment(text),
            "data_source_type": classify_data_source(text),
            "explanatory_factors": extract_factor_signals(text),
            "evaluation_focus": classify_evaluation_focus(text),
            "evaluation_metrics": extract_metric_signals(text),
            "transferability_signal": "yes_metadata_signal" if re.search(r"transferab|local condition|region|city|country|external validation", text, re.I) else "not_explicit_in_metadata",
            "uncertainty_signal": "yes_metadata_signal" if re.search(r"stochastic|uncertainty|reliability|variability|probabilistic", text, re.I) else "not_explicit_in_metadata",
            "interpretability_signal": "function_interpretable_by_design" if family != "hybrid_ml_vdf" else "hybrid_interpretability_requires_full_text",
            "current_status_signal": current_status_signal(family, contribution),
            "evidence_layer": "metadata_candidate",
            "evidence_confidence": metadata_confidence(record, family, contribution),
            "full_text_status": "not_checked_in_this_pipeline",
        })
    pd.DataFrame(rows).to_csv(EXTRACTED / "method_evolution_matrix_metadata.csv", index=False)


def metadata_confidence(record: dict[str, str], family: str, contribution: str) -> str:
    if record.get("suggested_screening_label") == "core_A_original_method_candidate" and family != "unclear_vdf_related":
        return "metadata_high"
    if contribution in {"calibration_reestimation", "validation_or_comparison", "modified_parameters"}:
        return "metadata_medium"
    return "full_text_required"


def current_status_signal(function_family: str, contribution: str) -> str:
    if function_family in {"original_bpr_or_bpr_based", "modified_bpr"}:
        return "classic_bpr_still_central_or_modified"
    if function_family in {"conical_vdf", "hcm_capacity_based_vdf", "speed_flow_function", "signal_intersection_delay_function"}:
        return "alternative_or_environment_specific_function_family"
    if function_family == "stochastic_capacity_reliability_function":
        return "shift_towards_uncertainty_or_reliability"
    if function_family == "hybrid_ml_vdf":
        return "shift_towards_data_driven_or_hybrid_correction"
    if contribution == "transferability_assessment":
        return "shift_towards_transferability_and_local_recalibration"
    return "status_requires_full_text_verification"


def generate_tables_and_logs() -> None:
    manifest = pd.read_csv(LOGS / "source_manifest.csv", dtype=str).fillna("")
    hits = pd.read_csv(RAW_FILTERED / "bpr_vdf_term_hits.csv", dtype=str).fillna("")
    deduped = pd.read_csv(PROCESSED / "bpr_vdf_deduplicated_records.csv", dtype=str).fillna("")
    worklist = pd.read_csv(PROCESSED / "screening_worklist.csv", dtype=str).fillna("")
    extraction_path = EXTRACTED / "method_evolution_matrix_metadata.csv"
    extraction = pd.read_csv(extraction_path, dtype=str).fillna("") if extraction_path.exists() else pd.DataFrame()

    source_counts = manifest.copy()
    source_counts.to_csv(TABLES / "table1_candidate_source_counts.csv", index=False)

    if not extraction.empty:
        pd.crosstab(extraction["function_family"], extraction["method_contribution"]).to_csv(
            TABLES / "table2_method_family_candidate_map.csv"
        )
        pd.crosstab(extraction["road_environment"], extraction["data_source_type"]).to_csv(
            TABLES / "table3_data_road_environment_candidate_map.csv"
        )
    else:
        pd.DataFrame().to_csv(TABLES / "table2_method_family_candidate_map.csv")
        pd.DataFrame().to_csv(TABLES / "table3_data_road_environment_candidate_map.csv")

    worklist.groupby(["suggested_screening_label", "core_tier"], dropna=False).size().reset_index(
        name="records"
    ).to_csv(TABLES / "table4_screening_reason_counts.csv", index=False)

    prisma_rows = prisma_count_rows(manifest, hits, deduped, worklist)
    pd.DataFrame(prisma_rows).to_csv(TABLES / "table5_prisma_candidate_counts.csv", index=False)
    write_prisma_markdown(prisma_rows)
    write_audit_worklists(worklist)
    write_working_outline()
    generate_figures(prisma_rows, extraction)


def prisma_count_rows(
    manifest: pd.DataFrame,
    hits: pd.DataFrame,
    deduped: pd.DataFrame,
    worklist: pd.DataFrame,
) -> list[dict[str, str]]:
    raw_rows = int(manifest["total_rows"].astype(int).sum()) if not manifest.empty else 0
    hit_rows = len(hits)
    dedup_rows = len(deduped)
    counts = Counter(worklist["suggested_screening_label"])
    return [
        {"stage": "raw_export_rows_scanned", "records": str(raw_rows), "status": "candidate"},
        {"stage": "metadata_term_hit_rows", "records": str(hit_rows), "status": "candidate"},
        {"stage": "duplicate_rows_removed_from_hits", "records": str(max(hit_rows - dedup_rows, 0)), "status": "candidate"},
        {"stage": "deduplicated_candidate_records", "records": str(dedup_rows), "status": "candidate"},
        {"stage": "suggested_core_A_original_method", "records": str(counts.get("core_A_original_method_candidate", 0)), "status": "advisory"},
        {"stage": "suggested_core_B_calibration_validation", "records": str(counts.get("core_B_methodological_calibration_validation_candidate", 0)), "status": "advisory"},
        {"stage": "suggested_contextual_background", "records": str(counts.get("contextual_background_candidate", 0)), "status": "advisory"},
        {"stage": "suggested_exclude_application_or_out_of_scope", "records": str(counts.get("exclude_application_or_out_of_scope_candidate", 0)), "status": "advisory"},
        {"stage": "suggested_exclude_generic_prediction", "records": str(counts.get("exclude_generic_prediction_candidate", 0)), "status": "advisory"},
        {"stage": "manual_review_candidate", "records": str(counts.get("manual_review_candidate", 0)), "status": "advisory"},
    ]


def write_prisma_markdown(rows: list[dict[str, str]]) -> None:
    lines = [
        "# Candidate PRISMA Counts",
        "",
        "These are candidate counts produced from metadata filtering and advisory screening.",
        "They are not final PRISMA inclusion counts until human screening is completed.",
        "",
        "| stage | records | status |",
        "| --- | ---: | --- |",
    ]
    for row in rows:
        lines.append(f"| {row['stage']} | {row['records']} | {row['status']} |")
    lines.append("")
    (LOGS / "prisma_candidate_counts.md").write_text("\n".join(lines), encoding="utf-8")


def write_audit_worklists(worklist: pd.DataFrame) -> None:
    standalone = worklist[
        worklist["term_hits"].str.contains("standalone_bpr", na=False)
        & ~worklist["term_hits"].str.contains("bpr_function|bureau_of_public_roads", na=False)
    ].head(30)
    brp = worklist[worklist["term_hits"].str.contains("brp_typo_flag", na=False)]
    application = worklist[
        worklist["suggested_screening_label"].eq("exclude_application_or_out_of_scope_candidate")
    ].head(30)

    standalone.to_csv(PROCESSED / "audit_standalone_bpr_sample.csv", index=False)
    brp.to_csv(PROCESSED / "audit_brp_typo_records.csv", index=False)
    application.to_csv(PROCESSED / "audit_application_exclusion_sample.csv", index=False)

    lines = [
        "# Audit Worklists Summary",
        "",
        "These files support the planned manual checks before final PRISMA screening decisions.",
        "",
        f"- Standalone `BPR` sample: {len(standalone)} records -> `data/processed/audit_standalone_bpr_sample.csv`",
        f"- `BRP` typo records: {len(brp)} records -> `data/processed/audit_brp_typo_records.csv`",
        f"- Application/out-of-scope exclusion sample: {len(application)} records -> `data/processed/audit_application_exclusion_sample.csv`",
        "",
        "Automated audit sampling does not replace human screening.",
    ]
    (LOGS / "audit_worklists_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_working_outline() -> None:
    outline = """# Working Manuscript Outline

Target: Transport Reviews-style systematic review, under 10,000 words.

## 1. Introduction

Define why BPR/VDF/link performance functions remain central to planning and
traffic assignment, and why a method-evolution review is needed.

## 2. Method

Report four-database source reconstruction, BPR/VDF term filtering,
deduplication, human screening, extraction schema, and PRISMA flow.

## 3. Historical Positioning

Use contextual sources for BPR origins, HCM/manual background, and the move
from assignment impedance functions to calibrated and environment-specific VDFs.

## 4. Method Evolution

Synthesise original BPR, modified BPR, conical VDF, HCM/capacity-based
functions, speed-flow functions, signal/intersection delay functions,
stochastic/reliability-aware functions, and hybrid/data-driven corrections.

## 5. Function Differences

Compare mathematical form, parameter meaning, capacity treatment, congestion
sensitivity, calibration data, road-environment assumptions, and evaluation
metrics.

## 6. Current Status

Assess whether current BPR/VDF research is still classic-BPR centred or shifting
towards local recalibration, environment adaptation, uncertainty, and hybrid
data-driven correction.

## 7. Future Agenda

Identify research needs for transferable, context-adaptive, uncertainty-aware,
and planning-compatible BPR/VDF development.
"""
    (DRAFTS / "bpr_vdf_review_working_outline.md").write_text(outline, encoding="utf-8")


def generate_figures(prisma_rows: list[dict[str, str]], extraction: pd.DataFrame) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:  # pragma: no cover - environment dependent
        (LOGS / "figure_generation_warning.md").write_text(
            f"# Figure Generation Warning\n\nMatplotlib figure generation failed: {exc}\n",
            encoding="utf-8",
        )
        return

    stages = [
        ("Raw rows scanned", int(prisma_rows[0]["records"])),
        ("Term-hit rows", int(prisma_rows[1]["records"])),
        ("Deduplicated candidates", int(prisma_rows[3]["records"])),
        ("Suggested core A", int(prisma_rows[4]["records"])),
        ("Suggested core B", int(prisma_rows[5]["records"])),
        ("Manual review", int(prisma_rows[9]["records"])),
    ]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.axis("off")
    y = 0.9
    for label, count in stages:
        ax.text(
            0.5,
            y,
            f"{label}\n n = {count}",
            ha="center",
            va="center",
            bbox=dict(boxstyle="round,pad=0.35", facecolor="#F4F7FA", edgecolor="#4A5568"),
            fontsize=10,
        )
        if y > 0.15:
            ax.annotate("", xy=(0.5, y - 0.105), xytext=(0.5, y - 0.055), arrowprops=dict(arrowstyle="->", color="#4A5568"))
        y -= 0.16
    fig.tight_layout()
    fig.savefig(FIGURES / "figure1_prisma_candidate_flow.png", dpi=200)
    plt.close(fig)

    if not extraction.empty:
        timeline = extraction.copy()
        timeline["year_num"] = pd.to_numeric(timeline["year"], errors="coerce")
        timeline = timeline.dropna(subset=["year_num"])
        if not timeline.empty:
            counts = timeline.groupby(["year_num", "function_family"]).size().reset_index(name="records")
            pivot = counts.pivot_table(index="year_num", columns="function_family", values="records", fill_value=0)
            fig, ax = plt.subplots(figsize=(11, 5))
            pivot.sort_index().plot(kind="bar", stacked=True, ax=ax, width=0.9)
            ax.set_xlabel("Publication year")
            ax.set_ylabel("Metadata-level core candidates")
            ax.set_title("BPR/VDF Method-Family Candidate Timeline")
            ax.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.0, 1.0))
            ax.tick_params(axis="x", labelsize=7)
            fig.tight_layout()
            fig.savefig(FIGURES / "figure2_method_family_candidate_timeline.png", dpi=200)
            plt.close(fig)


def validate_outputs() -> None:
    expected = [
        RAW_FILTERED / "bpr_vdf_term_hits.csv",
        PROCESSED / "bpr_vdf_deduplicated_records.csv",
        PROCESSED / "duplicate_clusters.csv",
        PROCESSED / "screening_worklist.csv",
        EXTRACTED / "method_evolution_matrix_metadata.csv",
        TABLES / "table1_candidate_source_counts.csv",
        TABLES / "table5_prisma_candidate_counts.csv",
        LOGS / "source_manifest.md",
        LOGS / "prisma_candidate_counts.md",
        LOGS / "audit_worklists_summary.md",
        PROCESSED / "audit_standalone_bpr_sample.csv",
        PROCESSED / "audit_brp_typo_records.csv",
        PROCESSED / "audit_application_exclusion_sample.csv",
    ]
    lines = ["# Pipeline Validation", ""]
    ok = True
    for path in expected:
        exists = path.exists()
        ok = ok and exists
        lines.append(f"- {'PASS' if exists else 'FAIL'} `{path.relative_to(PROJECT_ROOT)}`")

    raw_exports = list(RAW_EXPORTS.iterdir())
    lines.extend([
        "",
        f"- Raw export files copied: {len([p for p in raw_exports if p.is_file()])}",
        f"- Overall status: {'PASS' if ok else 'FAIL'}",
        "",
    ])
    (LOGS / "pipeline_validation.md").write_text("\n".join(lines), encoding="utf-8")
    if not ok:
        raise RuntimeError("Pipeline validation failed; see outputs/logs/pipeline_validation.md")


def copy_eligible_full_texts() -> None:
    """Copy old full-text markdown only after human inclusion decisions exist.

    This function is intentionally conservative. If no `human_decision` values
    are present, it writes an audit note and copies nothing.
    """
    worklist_path = PROCESSED / "screening_worklist.csv"
    if not worklist_path.exists():
        raise FileNotFoundError(worklist_path)
    worklist = pd.read_csv(worklist_path, dtype=str).fillna("")
    included = worklist[worklist["human_decision"].isin(["include_core_A", "include_core_B", "include"])]
    if included.empty:
        (LOGS / "full_text_copy_log.md").write_text(
            "# Full-text Copy Log\n\nNo human-included records found. No full-text markdown copied.\n",
            encoding="utf-8",
        )
        return

    old_markdown_dir = PROJECT_ROOT.parent / "travel_time_review_slr" / "data" / "full_text" / "markdowns"
    target_dir = PROJECT_ROOT / "data" / "full_text" / "markdowns"
    target_dir.mkdir(parents=True, exist_ok=True)
    copied = 0
    # The old markdown names use old DEDUPF IDs, so automatic copying is only
    # possible when a reviewer records that old id in reviewer_notes.
    for _, row in included.iterrows():
        notes = clean(row.get("reviewer_notes"))
        for old_id in re.findall(r"DEDUPF\d{6}", notes):
            src = old_markdown_dir / f"{old_id}.md"
            if src.exists():
                shutil.copy2(src, target_dir / f"{row['review_record_id']}_{old_id}.md")
                copied += 1
    (LOGS / "full_text_copy_log.md").write_text(
        f"# Full-text Copy Log\n\nCopied markdown files: {copied}\n",
        encoding="utf-8",
    )


def run_all() -> None:
    build_manifest_and_filter()
    deduplicate_hits()
    prepare_screening_worklist()
    build_extraction_matrix()
    generate_tables_and_logs()
    validate_outputs()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage",
        nargs="?",
        default="all",
        choices=[
            "all",
            "filter",
            "dedupe",
            "screen",
            "extract",
            "outputs",
            "validate",
            "copy-full-text",
        ],
        help="Pipeline stage to run.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    ensure_dirs()
    if args.stage == "all":
        run_all()
    elif args.stage == "filter":
        build_manifest_and_filter()
    elif args.stage == "dedupe":
        deduplicate_hits()
    elif args.stage == "screen":
        prepare_screening_worklist()
    elif args.stage == "extract":
        build_extraction_matrix()
    elif args.stage == "outputs":
        generate_tables_and_logs()
    elif args.stage == "validate":
        validate_outputs()
    elif args.stage == "copy-full-text":
        copy_eligible_full_texts()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
