#!/usr/bin/env python3
"""Audit the post-confirmation manuscript against confirmed PRISMA evidence."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
MANUSCRIPT = ROOT / "outputs" / "drafts" / "transport_reviews" / "bpr_vdf_systematic_review_manuscript_v04_maturity_architecture_revision.md"
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"
FIGURES = ROOT / "outputs" / "figures" / "prisma_v2"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
AUDIT = LOGS / "manuscript_v04_maturity_architecture_final_audit_prisma_v2.md"


def words(text: str) -> int:
    return len(re.findall(r"\b[\w'-]+\b", text))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> None:
    text = MANUSCRIPT.read_text(encoding="utf-8")
    main_text = text.split("## Declaration of AI-Assisted Tools")[0]
    submission_text_excluding_references = text.split("## References Cited in the Manuscript")[0]
    abstract = main_text.split("## Abstract", 1)[1].split("## 1. Introduction", 1)[0]
    narrative = main_text.split("## 1. Introduction", 1)[1]
    main_words = words(main_text)
    submission_words = words(submission_text_excluding_references)
    abstract_words = words(abstract)
    require(7200 <= main_words <= 8000, f"Main-text word count out of target: {main_words}")
    require(submission_words <= 8000, f"Submission text excluding references exceeds maximum: {submission_words}")
    require(200 <= abstract_words <= 250, f"Abstract word count out of target: {abstract_words}")

    final_counts = pd.read_csv(
        TABLES / "prisma_full_text_final_counts_after_lead_confirmation_prisma_v2.csv",
        keep_default_na=False,
    ).set_index("final_full_text_evidence_layer")["unique_study_identities"].to_dict()
    expected = {
        "include_core_A_original_method": 56,
        "include_core_B_method_evidence": 81,
        "structured_secondary": 11,
        "contextual_background": 19,
        "exclude_application_only": 31,
        "exclude_out_of_scope": 24,
        "excluded_language": 15,
    }
    require(final_counts == expected, "Final evidence-layer counts differ from confirmed basis.")
    require(sum(final_counts.values()) == 237, "Full-text evidence layers do not sum to 237.")

    family = pd.read_csv(
        TABLES / "table2_structural_taxonomy_lead_confirmed_prisma_v2.csv",
        keep_default_na=False,
    )
    require(int(family["confirmed_core_A_studies"].sum()) == 56, "Structural families do not sum to Core A total.")
    require(len(family) == 7, "Structural family table must contain seven confirmed families.")

    required_artifacts = [
        TABLES / "figure1_prisma_flow_counts_lead_confirmed_prisma_v2.csv",
        TABLES / "table1_adapted_picos_and_evidence_layers_prisma_v2.csv",
        TABLES / "table2_structural_taxonomy_lead_confirmed_prisma_v2.csv",
        TABLES / "table3_evidence_maturity_matrix_v04_ai_assisted_pending_confirmation_prisma_v2.csv",
        TABLES / "tableS2_environment_data_factor_metric_matrix_lead_confirmed_prisma_v2.csv",
        TABLES / "tableS1_confirmed_core_A_study_inventory_prisma_v2.csv",
        TABLES / "tableS1_confirmed_core_A_study_inventory_prisma_v2.xlsx",
        FIGURES / "figure1_prisma_flow_final_lead_confirmed_prisma_v2.svg",
        FIGURES / "figure2_core_A_structural_evolution_timeline_prisma_v2.svg",
        FIGURES / "figure3_next_generation_bpr_vdf_framework_prisma_v2.svg",
        LOGS / "manuscript_claim_evidence_ledger_v04_maturity_architecture_prisma_v2.md",
        LOGS / "manuscript_stage_gate_status_postconfirmation_prisma_v2.md",
        LOGS / "manuscript_section_revision_log_v04_maturity_architecture.md",
    ]
    require(all(path.exists() for path in required_artifacts), "A required manuscript output is missing.")
    table1 = pd.read_csv(TABLES / "table1_adapted_picos_and_evidence_layers_prisma_v2.csv", keep_default_na=False)
    table1_values = dict(zip(table1["element"], table1["operational_definition"]))
    require("n=56" in table1_values.get("PRISMA primary synthesis", ""), "Table 1 is not synchronised to final Core A count.")
    require("241 full-text reports" in table1_values.get("PRISMA report assessment", ""), "Table 1 is not synchronised to report-assessment flow.")
    table_s1 = pd.read_csv(TABLES / "tableS1_confirmed_core_A_study_inventory_prisma_v2.csv", keep_default_na=False)
    require(len(table_s1) == 56, "Supplementary Table S1 does not list all confirmed Core A studies.")
    require(table_s1["review_record_id"].is_unique, "Supplementary Table S1 contains duplicate Core A identities.")
    require(
        set(table_s1["lead_reviewer_evidence_layer"]) == {"include_core_A_original_method"},
        "Supplementary Table S1 contains an evidence layer outside confirmed Core A.",
    )
    maturity = pd.read_csv(TABLES / "table3_evidence_maturity_matrix_v04_ai_assisted_pending_confirmation_prisma_v2.csv", keep_default_na=False)
    require(len(maturity) == 8 and int(maturity.iloc[:-1]["n_core_A"].sum()) == 56, "Evidence maturity matrix is not synchronised to the seven Core A families.")
    require(maturity.iloc[-1]["structural_family"] == "All Core A studies" and int(maturity.iloc[-1]["n_core_A"]) == 56, "Evidence maturity summary total is missing.")
    require(set(maturity["confirmation_status"]) == {"pending_lead_reviewer_maturity_confirmation"}, "Unexpected maturity-coding confirmation state.")
    require("quality" not in " ".join(maturity.columns).lower(), "Evidence maturity must not be represented as journal quality scoring.")

    require("21 May 2026" in text, "Confirmed search date is absent from manuscript.")
    require("56" in text and "Core A" in text, "Primary Core A count is absent.")
    require(
        not re.search(r"(?:final|included).{0,20}\b92\b|\b92\b.{0,20}(?:final|included)", text, re.I),
        "The local Markdown subset may have been misreported as a final included count.",
    )
    require("AI-assisted tools" in text and "lead reviewer" in text, "AI transparency statement is missing.")
    require("subject to final lead-reviewer confirmation" in text, "Pending maturity-coding boundary is absent from the manuscript.")
    american_in_prose = re.findall(r"\b(?:modeling|behavior|organized|normalization|centered)\b", narrative, re.I)
    require(not american_in_prose, f"British English audit found prose variants: {american_in_prose}")
    figure3 = (FIGURES / "figure3_next_generation_bpr_vdf_framework_prisma_v2.svg").read_text(encoding="utf-8")
    require("Capacity/VOC changes:" in figure3 and "32 Core A studies" in figure3, "Figure 3 tag count is not synchronised to final table.")
    figure1 = (FIGURES / "figure1_prisma_flow_final_lead_confirmed_prisma_v2.svg").read_text(encoding="utf-8")
    require("Title/abstract screening: n = 1,149" in figure1 and "Records excluded before retrieval" not in figure1, "Figure 1 does not position record screening exclusions correctly.")
    figure2 = (FIGURES / "figure2_core_A_structural_evolution_timeline_prisma_v2.svg").read_text(encoding="utf-8")
    require(all(label in figure2 for label in [
        "BPR power modifications", "Alternative static analytic VDF", "Flow-speed-density / FD-derived",
        "Capacity / queue / oversaturation", "Stochastic / reliability / uncertainty",
        "Dynamic / time-dependent", "Data-driven / hybrid impedance",
    ]), "Figure 2 does not display all seven structural families.")

    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    AUDIT.write_text(
        "# Manuscript v04 Maturity and Architecture Revision Final Audit\n\n"
        f"- Generated: `{timestamp}`\n"
        "- Audit status: `PASS_WITH_PENDING_MATURITY_CONFIRMATION`; manuscript structure, PRISMA counts and word limit pass, while newly introduced maturity coding still requires lead-reviewer sign-off before submission.\n"
        f"- Main text word count including abstract and excluding declarations/references: `{main_words}` (target 7,200-7,800; maximum 8,000).\n"
        f"- Full submission text excluding references, including declarations/materials note: `{submission_words}` (maximum 8,000).\n"
        f"- Abstract word count: `{abstract_words}` (target 200-250).\n"
        "- Final full-text evidence layers sum to `237` unique study identities.\n"
        "- Primary Core A synthesis count is `56`; seven structural-family counts sum to `56`.\n"
        "- Supporting evidence remains separate: Core B `81`, structured secondary `11`, contextual background `19`.\n"
        "- The `92` local Markdown records are described only as an extraction-support subset, not final included studies.\n"
        "- Confirmed main-database search date `21 May 2026` is reported in the manuscript and search appendix.\n"
        "- British English prose scan passed; American spellings retained only where part of source titles, if present.\n"
        "- Three final SVG figures, including the layered next-generation VDF architecture, and the required manuscript tables, stage record, revision log and claim-evidence ledger are present.\n"
        "- Table 3 reports function-specific evidence maturity rather than journal-rank quality; its study-level coding is prepared in Supplementary Table S3 and remains pending lead-reviewer confirmation. The environment-data comparison is retained as Supplementary Table S2.\n"
        "- Supplementary Table S1 contains all `56` confirmed Core A study identities for reader-facing traceability.\n"
        "- Final visual review should use rendered previews from the SVG files before journal submission layout.\n",
        encoding="utf-8",
    )
    print(f"PASS manuscript_words={main_words} abstract_words={abstract_words} core_A=56 unique_studies=237")
    print(f"audit={AUDIT}")


if __name__ == "__main__":
    main()
