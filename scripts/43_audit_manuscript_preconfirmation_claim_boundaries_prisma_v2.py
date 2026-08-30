#!/usr/bin/env python3
"""Audit the preconfirmation manuscript against current PRISMA claim limits."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DRAFT = ROOT / "outputs" / "drafts" / "transport_reviews" / "bpr_vdf_systematic_review_manuscript_v02_preconfirmation.md"
COUNTS = ROOT / "outputs" / "tables" / "prisma_v2" / "prisma_manuscript_stage_counts_prisma_v2.csv"
MASTER = ROOT / "data" / "extracted" / "prisma_v2" / "lead_reviewer_final_evidence_confirmation_master_prisma_v2.csv"
APPENDIX = ROOT / "outputs" / "drafts" / "transport_reviews" / "supplementary_search_strategies_prisma_v2.md"
APPRAISAL = ROOT / "outputs" / "tables" / "prisma_v2" / "tableS_model_development_evidence_appraisal_framework_prisma_v2.csv"
OUTPUT = ROOT / "outputs" / "logs" / "prisma_v2" / "manuscript_v02_preconfirmation_claim_boundary_audit.md"


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\w'-]+\b", text))


def section_words(text: str) -> dict[str, int]:
    matches = list(re.finditer(r"^## (.+)$", text, flags=re.MULTILINE))
    result = {}
    for position, match in enumerate(matches):
        end = matches[position + 1].start() if position + 1 < len(matches) else len(text)
        result[match.group(1)] = word_count(text[match.end() : end])
    return result


def main() -> None:
    draft = DRAFT.read_text(encoding="utf-8")
    counts = pd.read_csv(COUNTS, keep_default_na=False)
    master = pd.read_csv(MASTER, keep_default_na=False)
    appraisal = pd.read_csv(APPRAISAL, keep_default_na=False)
    values = {row.stage: str(row.records_or_studies) for row in counts.itertuples(index=False)}
    checks = []

    def check(name: str, passed: bool, evidence: str) -> None:
        checks.append((name, "PASS" if passed else "FAIL", evidence))

    check("Draft exists", DRAFT.exists(), DRAFT.name)
    check("Search appendix exists", APPENDIX.exists(), APPENDIX.name)
    check("Model evidence appraisal framework exists", len(appraisal) == 10, f"domains={len(appraisal)}")
    check("Identification count reported", "2,367" in draft, values["records_identified_main_databases"])
    check("Deduplication count reported", "1,005" in draft, values["duplicates_removed_main_database_search"])
    check("Screened-record count reported", "1,362" in draft, values["unique_main_database_records_screened"])
    check("Full-text migrated count reported", "226" in draft, values["lead_reviewer_reported_full_text_assessments_migrated"])
    check("Local Markdown subset explicitly qualified", "extraction subset" in draft and "92" in draft, "92 must not be final included studies")
    check("AI assistance boundary reported", "AI-supported tools" in draft and "not recorded as human reviewer decisions" in draft, "AI disclosure wording")
    check("Confirmation gate stated", "100 required decisions" in draft and "Final PRISMA inclusion figures" in draft, f"tasks={len(master)}")
    forbidden_patterns = [
        r"final included (?:studies|study|number)\s*(?:is|are|=|:)\s*92",
        r"92\s+(?:final included|included Core A|Core A included)",
        r"92\s+studies\s+were\s+included",
        r"final Core A included (?:studies|number)\s*(?:is|are|=|:)\s*\d+",
    ]
    forbidden_hits = [
        pattern for pattern in forbidden_patterns if re.search(pattern, draft, flags=re.IGNORECASE)
    ]
    check("No premature final Core A/included count", not forbidden_hits, f"hits={forbidden_hits or 'none'}")
    sections = section_words(draft)
    check("Introduction drafted in planned range", 850 <= sections.get("1. Introduction", 0) <= 1100, f"words={sections.get('1. Introduction', 0)}")
    check("Methods drafted without exceeding full-paper budget", sections.get("2. PRISMA Review Design and Methods", 0) <= 2100, f"words={sections.get('2. PRISMA Review Design and Methods', 0)}; refinement target=1250-1400")

    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    rows = "\n".join(f"| {name} | {status} | {evidence} |" for name, status, evidence in checks)
    failures = sum(status == "FAIL" for _, status, _ in checks)
    OUTPUT.write_text(
        "# Manuscript v02 Preconfirmation Claim-Boundary Audit\n\n"
        f"- Generated: `{timestamp}`\n"
        f"- Total manuscript words including placeholders and draft references: `{word_count(draft)}`.\n"
        f"- Failed controls: `{failures}`.\n"
        "- This is a preconfirmation audit: it does not establish final eligibility or final findings.\n\n"
        "## Checks\n\n"
        "| Control | Status | Evidence |\n"
        "| --- | --- | --- |\n"
        f"{rows}\n\n"
        "## Section Word Counts\n\n"
        + "\n".join(f"- `{name}`: `{count}`" for name, count in sections.items())
        + "\n\n"
        "## Remaining Gate\n\n"
        f"`{sum(master['lead_reviewer_final_evidence_layer'].str.strip() == '')}` of `{len(master)}` "
        "confirmation-master records still lack a final evidence layer. Results, timeline, "
        "future-direction findings and the final included number remain blocked until these "
        "records and overlap flags are confirmed by the lead reviewer.\n",
        encoding="utf-8",
    )
    print(f"audit={OUTPUT};failures={failures};words={word_count(draft)}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
