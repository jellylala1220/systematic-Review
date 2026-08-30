#!/usr/bin/env python3
"""Generate submission preparation documents from verified PRISMA artifacts.

The outputs contain search transparency and readiness information only. They
do not assign evidence layers or calculate a final included-study count.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"
DRAFTS = ROOT / "outputs" / "drafts" / "transport_reviews"
EXTRACTED = ROOT / "data" / "extracted" / "prisma_v2"

QUERY_MANIFEST = LOGS / "query_manifest.csv"
SOURCE_AUDIT = LOGS / "source_audit.csv"
COUNTS = TABLES / "prisma_manuscript_stage_counts_prisma_v2.csv"
CONFIRMATION_MASTER = EXTRACTED / "lead_reviewer_final_evidence_confirmation_master_prisma_v2.csv"
OVERLAP_AUDIT = LOGS / "lead_reviewer_high_risk_overlap_and_scope_audit_prisma_v2.csv"

SEARCH_APPENDIX = DRAFTS / "supplementary_search_strategies_prisma_v2.md"
READINESS_AUDIT = LOGS / "manuscript_pre_results_readiness_audit_prisma_v2.md"


def escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", "<br>")


def main() -> None:
    manifest = pd.read_csv(QUERY_MANIFEST, keep_default_na=False)
    source = pd.read_csv(SOURCE_AUDIT, keep_default_na=False)
    counts = pd.read_csv(COUNTS, keep_default_na=False)
    master = pd.read_csv(CONFIRMATION_MASTER, keep_default_na=False)
    risks = pd.read_csv(OVERLAP_AUDIT, keep_default_na=False)
    if len(manifest) != 20 or source["parsed_rows"].sum() != 2367:
        raise ValueError("Search appendix input no longer matches verified PRISMA v2 source totals.")

    totals = (
        source.groupby("database", as_index=False)
        .agg(queries=("query_no", "count"), parsed_rows=("parsed_rows", "sum"), warnings=("parse_warnings", "sum"))
    )
    summary_lines = "\n".join(
        f"| {escape(row.database)} | {row.queries} | {row.parsed_rows} | {row.warnings} |"
        for row in totals.itertuples(index=False)
    )
    strategy_lines = "\n".join(
        f"| {escape(row.database)} | {escape(row.query_no)} | `{escape(row.source_file)}` | "
        f"{escape(row.query_string)} |"
        for row in manifest.itertuples(index=False)
    )
    SEARCH_APPENDIX.write_text(
        "# Supplementary Appendix S1. Search Strategies and Source Manifest\n\n"
        "**Draft submission supplement.** This appendix reports the formal main-database "
        "exports used for PRISMA v2. The lead reviewer must add the confirmed last-search "
        "date before submission; filesystem modification timestamps are not substituted for "
        "a declared search date.\n\n"
        "## Information Sources\n\n"
        "The formal search route comprised Engineering Village/Compendex, TRID, Scopus, "
        "Web of Science and IEEE Xplore. Twenty database-query exports were standardised "
        "with database, query identifier, source file and query-string provenance retained. "
        "Earlier broad travel-time materials were not treated as part of this main search "
        "route and may contribute only through separately recorded supplementary recovery.\n\n"
        "## Source Summary\n\n"
        "| Database | Query exports | Parsed records | Parse warnings retained |\n"
        "| --- | ---: | ---: | ---: |\n"
        f"{summary_lines}\n"
        f"| **Total** | **{len(manifest)}** | **{source['parsed_rows'].sum()}** | **{source['parse_warnings'].sum()}** |\n\n"
        "## Complete Query Manifest\n\n"
        "| Database | Query | Export file | Search string |\n"
        "| --- | --- | --- | --- |\n"
        f"{strategy_lines}\n\n"
        "## Reporting Notes\n\n"
        "The search was intentionally constrained to BPR, volume-delay, link performance "
        "and road impedance function development. A free-standing `travel time function` "
        "term was eligible only when coupled to assignment, BPR/VDF or impedance context. "
        "Records recovered through previous broad-review material or user-supplied external "
        "reports are documented as supplementary provenance and must remain separate in the "
        "PRISMA flow.\n",
        encoding="utf-8",
    )

    stage = {row.stage: str(row.records_or_studies) for row in counts.itertuples(index=False)}
    blank_confirmations = int(
        (master["lead_reviewer_final_evidence_layer"].str.strip() == "").sum()
    )
    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    READINESS_AUDIT.write_text(
        "# Manuscript Pre-Results Readiness Audit - PRISMA v2\n\n"
        f"- Generated: `{timestamp}`\n"
        "- Purpose: distinguish manuscript material that is ready to draft from findings that remain gated by lead-reviewer confirmation.\n"
        "- Scope rule: the locally archived `92` Markdown reports are an extraction subset, not a final included-study corpus.\n\n"
        "## Verified Process Statements Usable In Methods\n\n"
        f"- Main-database records identified: `{stage['records_identified_main_databases']}`.\n"
        f"- Duplicates removed: `{stage['duplicates_removed_main_database_search']}`.\n"
        f"- Unique main-database records screened: `{stage['unique_main_database_records_screened']}`.\n"
        f"- Migrated lead-reviewer reported full-text assessments: `{stage['lead_reviewer_reported_full_text_assessments_migrated']}`.\n"
        f"- Assembled full-text report records before final role confirmation: `{stage['assembled_full_text_report_records']}`.\n"
        f"- Confirmed duplicate report copies retained but not counted independently: `{stage['confirmed_duplicate_report_copies_in_full_text_register']}`.\n"
        f"- Validated local Markdown extraction subset: `{stage['local_markdown_extraction_subset_reports']}`.\n\n"
        "## Findings Still Gated\n\n"
        f"- Lead-reviewer confirmation tasks without final evidence layer: `{blank_confirmations}` of `{len(master)}`.\n"
        f"- High-risk overlap/scope issues requiring a recorded disposition: `{len(risks)}`.\n"
        "- Final Core A included-study count: unavailable until confirmation gate passes.\n"
        "- Structural-family distribution, comparative matrices, timeline and future-development findings: must be generated only from the confirmed Core A extraction matrix.\n\n"
        "## Additional Submission Items To Complete\n\n"
        "- Confirm and report the date of the final database search/export; file timestamps alone are not a PRISMA search date.\n"
        "- State protocol/registration status in the manuscript and supplement.\n"
        "- Complete the final evidence confirmation workbook and run the confirmation gate on the filled workbook.\n"
        "- Generate final Figure 1, Tables 2-3 and the limitations/future-direction synthesis only after gate passage.\n"
        "- Complete author contributions, conflicts, funding, data-availability and AI-use declarations for submission.\n",
        encoding="utf-8",
    )
    print(f"appendix={SEARCH_APPENDIX};queries={len(manifest)};records={source['parsed_rows'].sum()}")
    print(f"readiness_audit={READINESS_AUDIT};pending_confirmations={blank_confirmations}")


if __name__ == "__main__":
    main()
