#!/usr/bin/env python3
"""Assemble V06 manuscript Markdown and supplementary material.

V04 is retained as the content parent. The script applies limited prose
revisions, embeds the six agreed main items in place, and appends only derived
supplementary material. Source drafts are never overwritten.
"""

from __future__ import annotations

import csv
import re
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"
V06 = ROOT / "outputs" / "revisions" / "v06_submission_candidate"
ASSETS = V06 / "assets"
VTABLES = V06 / "tables"

V04 = ROOT / "outputs" / "drafts" / "transport_reviews" / "bpr_vdf_systematic_review_manuscript_v04_maturity_architecture_revision.md"
SEARCH_APPENDIX = ROOT / "outputs" / "drafts" / "transport_reviews" / "supplementary_search_strategies_prisma_v2.md"
CHECKLIST = ROOT / "outputs" / "drafts" / "transport_reviews" / "prisma_2020_reporting_checklist_working.md"
FIGURE_SOURCE = ROOT / "outputs" / "revisions" / "v04_audit_2026-05-27" / "docx" / "assets"
MATURITY_FINAL = TABLES / "table3_evidence_maturity_matrix_final_prisma_v2.csv"
BIB_FINAL = V06 / "core_A_complete_bibliography_v06.csv"

MAIN_MD = V06 / "bpr_vdf_systematic_review_manuscript_v06.md"
SUPP_MD = V06 / "supplementary_material_v06.md"
PACK_MD = V06 / "bpr_vdf_systematic_review_v06_complete_review_pack.md"
DECISION_LOG = V06 / "v04_v05_to_v06_decision_log.md"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, str]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def cell(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).replace("|", "\\|").replace("\n", " ")).strip()


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(cell(item) for item in row) + " |" for row in rows)
    return "\n".join(lines)


def insert_before(text: str, anchor: str, insertion: str) -> str:
    if anchor not in text:
        raise ValueError(f"Missing insertion anchor: {anchor}")
    return text.replace(anchor, insertion.rstrip() + "\n\n" + anchor, 1)


def copy_figure_assets() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    mappings = {
        "figure1_prisma_flow.png": "figure1_prisma_flow.png",
        "figure2_structural_evolution.png": "figure2_structural_evolution.png",
        "figure3_next_gen_framework.png": "figure3_next_generation_framework.png",
    }
    for source, target in mappings.items():
        destination = ASSETS / target
        if not destination.exists():
            shutil.copy2(FIGURE_SOURCE / source, destination)


def build_main_tables() -> dict[str, str]:
    VTABLES.mkdir(parents=True, exist_ok=True)
    table1_rows = read_csv(TABLES / "table1_adapted_picos_and_evidence_layers_prisma_v2.csv")
    table1 = markdown_table(
        ["Element", "Operational definition"],
        [[row["element"], row["operational_definition"]] for row in table1_rows],
    )
    (VTABLES / "table1_picos_and_evidence_layers_v06.md").write_text(table1 + "\n", encoding="utf-8")

    taxonomy = read_csv(TABLES / "table2_structural_taxonomy_lead_confirmed_prisma_v2.csv")
    compact_rows = []
    compact_csv = []
    for row in taxonomy:
        compact_rows.append(
            [
                row["display_label"],
                row["confirmed_core_A_studies"],
                row["what_changes_relative_to_baseline_bpr"],
                row["typical_evidence"],
                row["main_limitation"],
                row["implication_for_next_generation_vdf"],
            ]
        )
        compact_csv.append(
            {
                "Family": row["display_label"],
                "n": row["confirmed_core_A_studies"],
                "Structural change": row["what_changes_relative_to_baseline_bpr"],
                "Evidence basis": row["typical_evidence"],
                "Main limitation": row["main_limitation"],
                "Next-generation implication": row["implication_for_next_generation_vdf"],
            }
        )
    table2_fields = ["Family", "n", "Structural change", "Evidence basis", "Main limitation", "Next-generation implication"]
    write_csv(VTABLES / "table2_structural_taxonomy_compact_v06.csv", compact_csv, table2_fields)
    table2 = markdown_table(table2_fields, compact_rows)
    (VTABLES / "table2_structural_taxonomy_compact_v06.md").write_text(table2 + "\n", encoding="utf-8")

    maturity = read_csv(MATURITY_FINAL)
    table3_rows = [
        [
            row["structural_family"],
            row["n_core_A"],
            row["formulated_n"],
            row["calibrated_n"],
            row["validated_n"],
            row["cross_setting_transfer_n"],
            row["assignment_or_convergence_test_n"],
            row["uncertainty_representation_n"],
        ]
        for row in maturity
    ]
    table3_headers = [
        "Family",
        "n",
        "Formulated",
        "Calibrated",
        "Validated",
        "Transfer-tested",
        "Assignment/deployment-tested",
        "Uncertainty represented",
    ]
    table3 = markdown_table(table3_headers, table3_rows)
    (VTABLES / "table3_evidence_maturity_final_v06.md").write_text(table3 + "\n", encoding="utf-8")
    return {"table1": table1, "table2": table2, "table3": table3}


def revise_main_text(tables: dict[str, str]) -> str:
    text = V04.read_text(encoding="utf-8")
    replacements = {
        "Table 3 reports study counts at each level by family; Supplementary Table S3 retains the study-level coding, subject to final lead-reviewer confirmation before submission.":
            "Table 3 reports study counts at each level by family. Supplementary Table S3 preserves the study-level coding, which was prepared through AI-assisted extraction and approved by the lead reviewer for final synthesis.",
        "These counts describe extracted reporting and remain subject to final lead-reviewer confirmation in Supplementary Table S3 before submission.":
            "These counts describe the approved study-level extraction; they do not imply that evidence not recorded in extraction was absent from the original reports.",
        "Cui et al. (2026) further indicate integration of disruption and time evolution, while transfer across events and networks remains an open requirement.":
            "Cui et al. (2026) point towards integration of disruption with time evolution; within the confirmed Core A evidence, transfer across events and networks remains an open requirement.",
        "The structural classification also reveals why publication counts alone are a poor account of development. Some changes are direct model lineages.":
            "Beyond family-level evolution, the corpus reveals how related studies develop shared lines of modelling change. Some changes are direct model lineages.",
        "The maturity comparison shows that evidence is thinnest where such mechanisms must be transferred between conditions or tested in network use.":
            "Within this corpus, the maturity comparison shows that evidence is thinnest where such mechanisms must be transferred between conditions or tested in network use.",
        "The study-level maturity coding remains subject to final lead-reviewer confirmation before submission.":
            "The study-level maturity coding was approved by the lead reviewer for final synthesis.",
        "Supplementary Table S3 provides the study-level basis and reviewer-confirmation fields for the evidence-maturity appraisal.":
            "Supplementary Table S3 provides the approved study-level basis and evidence anchors for the evidence-maturity appraisal.",
    }
    for old, new in replacements.items():
        if old not in text:
            raise ValueError(f"Expected prose replacement not found: {old[:70]}")
        text = text.replace(old, new, 1)
    old_programme = (
        "An empirical benchmarking programme can operationalise that sequence. Its first stage should compare "
        "transparent kernels under matched data and clearly separated undersaturated, near-capacity and oversaturated "
        "observations. The second should add only context terms justified by the intended deployment setting, such as "
        "HGV share, interruption or weather, and test their parameters on held-out links or periods. The third should "
        "add state or uncertainty representation where the decision problem makes it material, reporting both fit and "
        "the effect on assigned link costs or routes. A fourth stage should embed credible candidate functions in "
        "realistic network assignments and test convergence, scenario ordering and computational demand. This programme "
        "would reveal whether complexity corrects an operationally significant weakness or simply captures one "
        "calibration sample more closely."
    )
    new_programme = (
        "An empirical benchmarking programme can operationalise that sequence. First, transparent kernels should be "
        "compared under matched data with undersaturated, near-capacity and oversaturated observations separated. "
        "Second, context terms justified by the deployment setting, such as HGV share, interruption or weather, "
        "should be tested on held-out links or periods. Third, state or uncertainty representation should be added "
        "only where it affects the decision problem, with both fit and assigned route or link-cost effects reported. "
        "Fourth, credible candidate functions should be embedded in realistic network assignments and tested for "
        "convergence, scenario ordering and computational demand. This sequence distinguishes a useful correction "
        "to assignment costs from a closer fit to one calibration sample."
    )
    if old_programme not in text:
        raise ValueError("Expected benchmarking paragraph not found.")
    text = text.replace(old_programme, new_programme, 1)

    text = re.sub(r"\n## Figure Captions\n.*?(?=\n## Declaration of AI-Assisted Tools)", "\n", text, flags=re.S)
    table1 = (
        f"{tables['table1']}\n\n"
        "*Table 1. Modelling-adapted PICOS eligibility criteria and PRISMA review process for the BPR/VDF model-development synthesis.*"
    )
    fig1 = (
        "![](assets/figure1_prisma_flow.png){width=15cm}\n\n"
        "*Figure 1. PRISMA flow for the BPR/VDF model-development review. Core A studies form the primary "
        "model-origin synthesis. Core B, secondary and contextual studies are retained as supporting evidence "
        "and are not counted as new model origins.*"
    )
    fig2 = (
        "![](assets/figure2_structural_evolution.png){width=15cm}\n\n"
        "*Figure 2. Structural evolution of the 56 Core A BPR/VDF model-development studies by family and period. "
        "The figure shows model-development lineages rather than implementation prevalence or comparative superiority.*"
    )
    table2 = (
        f"{tables['table2']}\n\n"
        "*Table 2. Structural families of the 56 Core A model-development studies. The table identifies the change "
        "relative to baseline BPR, typical evidence, principal limitation and implication for next-generation VDF design.*"
    )
    table3 = (
        f"{tables['table3']}\n\n"
        "*Table 3. Evidence maturity of Core A structural families. Counts record reporting identified in the approved "
        "study-level extraction: formulated function, calibrated behaviour, independent or out-of-sample validation, "
        "cross-setting transfer testing, assignment/deployment testing and explicit uncertainty representation. "
        "Non-identification in extraction is not interpreted as confirmed absence from the source report.*"
    )
    fig3 = (
        "![](assets/figure3_next_generation_framework.png){width=15cm}\n\n"
        "*Figure 3. From curve replacement to layered impedance design: a review-derived architecture for "
        "next-generation assignment-compatible VDFs. The framework identifies design requirements emerging from "
        "the synthesis; it is not a proposed or validated new equation.*"
    )
    text = insert_before(text, "### 2.2 Information sources, search strategy and identification", table1)
    text = insert_before(text, "### 2.4 Language, duplicate handling and final evidence layers", fig1)
    text = insert_before(text, "### 3.2 From a transferable analytic curve to context-specific BPR structures", fig2)
    text = insert_before(text, "## 4. Comparative Evidence Across Environment, Data and Evaluation", table2)
    text = insert_before(text, "### 4.4 What has changed in the status of BPR/VDF modelling", table3)
    text = insert_before(text, "The first additional component is a **traffic-state layer**.", fig3)
    return text


def build_supplement() -> str:
    bibliography = read_csv(BIB_FINAL)
    s1 = markdown_table(
        ["Study ID", "Verified citation", "Route", "Structural family", "DOI verification status"],
        [
            [
                row["review_record_id"],
                row["verified_citation_for_supplement"],
                row["identification_route"],
                row["primary_structural_family"],
                row["bibliographic_verification_status"],
            ]
            for row in bibliography
        ],
    )
    s2_source = read_csv(TABLES / "tableS2_environment_data_factor_metric_matrix_lead_confirmed_prisma_v2.csv")
    s2a = markdown_table(
        ["Family", "n", "Road environment/regime", "Data application", "Modified factors"],
        [
            [row["structural_family"], row["n_core_A"], row["road_environment_or_regime"], row["data_application"], row["modified_factors"]]
            for row in s2_source
        ],
    )
    s2b = markdown_table(
        ["Family", "Calibration/estimation", "Evaluation/transferability"],
        [
            [row["structural_family"], row["calibration_or_estimation"], row["evaluation_and_transferability"]]
            for row in s2_source
        ],
    )
    maturity = read_csv(ROOT / "data" / "extracted" / "prisma_v2" / "core_A_evidence_maturity_lead_approved_final_prisma_v2.csv")
    s3 = markdown_table(
        ["Study ID", "Structural family", "Calibrated", "Validated", "Transfer-tested", "Assignment/deployment-tested", "Uncertainty", "Evidence anchor"],
        [
            [
                row["review_record_id"],
                row["primary_structural_family"],
                "yes" if "reported" in row["calibrated_empirical_or_high_fidelity_simulation"] else "not identified",
                "yes" if "reported" in row["validated_independent_or_out_of_sample"] else "not identified",
                "yes" if "reported" in row["cross_setting_transfer_test"] else "not identified",
                "yes" if "reported" in row["network_assignment_or_convergence_test"] else "not identified",
                "yes" if "reported" in row["uncertainty_representation_or_quantification"] else "not identified",
                row["full_text_evidence_location"],
            ]
            for row in maturity
        ],
    )
    appendix_s1 = SEARCH_APPENDIX.read_text(encoding="utf-8").replace(
        "# Supplementary Appendix S1. Search Strategies and Source Manifest",
        "## Appendix S1. Search Strategies and Source Manifest",
        1,
    )
    checklist = CHECKLIST.read_text(encoding="utf-8")
    checklist = checklist.replace("Manuscript v04 maturity/architecture revision", "Manuscript V06 submission candidate")
    checklist = checklist.replace(
        "Prepared; maturity coding pending lead-reviewer sign-off before submission",
        "Complete: study-level maturity coding approved for final synthesis on 27 May 2026",
    )
    checklist = checklist.replace(
        "`core_A_reference_completion_audit_v04_pending_bibliographic_confirmation_prisma_v2.xlsx` | Prepared; final bibliographic confirmation pending lead reviewer",
        "`core_A_complete_bibliography_v06.xlsx` | Complete for confirmed Core A bibliography; unresolved DOI fields reported transparently",
    )
    checklist = checklist.replace("# PRISMA 2020 Reporting Checklist - Post-Confirmation Working Audit", "## PRISMA 2020 Checklist - V06 Reporting Audit")
    return (
        "# Supplementary Materials\n\n"
        "These supplementary materials accompany the V06 manuscript candidate. They preserve provenance, "
        "classification and evidence-maturity reporting without enlarging the primary model-origin count.\n\n"
        f"{appendix_s1}\n\n"
        "## Table S1. Complete Verified Core A Bibliography and Classification\n\n"
        f"{s1}\n\n"
        "## Table S2. Road Environment, Data, Factor, Calibration and Evaluation Comparison\n\n"
        "### Table S2a. Environment, data and modified factors\n\n"
        f"{s2a}\n\n"
        "### Table S2b. Calibration and evaluation evidence\n\n"
        f"{s2b}\n\n"
        "## Table S3. Study-Level Final Evidence-Maturity Coding\n\n"
        "Coding was prepared through AI-assisted extraction and approved by the lead reviewer for final synthesis "
        "on 27 May 2026. `not identified` means not recorded in the extracted evidence fields; it is not a claim "
        "that the original report contains no such evidence.\n\n"
        f"{s3}\n\n"
        "## Appendix S2. Evidence-Layer Interpretation and Audit Boundary\n\n"
        "The primary model-evolution synthesis comprises 56 Core A study identities that propose a new or "
        "substantively modified assignment-compatible BPR/VDF/link performance/road impedance function. "
        "Core B method evidence (n = 81), structured secondary evidence (n = 11) and contextual background "
        "(n = 19) were retained to support interpretation, comparison and historical positioning; they are not "
        "counted as model origins. Application-only (n = 31), out-of-scope (n = 24) and non-English (n = 15) "
        "identities were excluded from the synthesis.\n\n"
        "Supplementary recovery remained a distinct identification route. Four duplicate report copies were "
        "resolved before study-identity classification. Online full-text assessment by the lead reviewer and "
        "locally archived full-text materials were both eligible evidence-access routes; local file possession "
        "was not an eligibility criterion.\n\n"
        "AI-assisted tools supported metadata organisation, extraction preparation, consistency checks and "
        "drafting. The lead reviewer confirmed full-text evidence layers, structural-family assignments and "
        "the approved study-level maturity coding used for final synthesis.\n\n"
        f"{checklist}\n"
    )


def main() -> None:
    V06.mkdir(parents=True, exist_ok=True)
    copy_figure_assets()
    tables = build_main_tables()
    manuscript = revise_main_text(tables)
    MAIN_MD.write_text(manuscript, encoding="utf-8")
    supplementary = build_supplement()
    SUPP_MD.write_text(supplementary, encoding="utf-8")
    PACK_MD.write_text(
        manuscript + "\n\n\\newpage\n\n" + supplementary,
        encoding="utf-8",
    )
    DECISION_LOG.write_text(
        "# V04/V05 to V06 Editorial Decision Log\n\n"
        "## Base Version\n\n"
        "- V06 uses V04 as its content parent because V04 presents the central argument, PRISMA boundary and "
        "maturity logic without the symbol-based Table 3 embedded in the formatted V05 assembly.\n"
        "- V04 and V05 remain unchanged. V06 is a new submission-candidate derivative.\n\n"
        "## V05 Edits Retained Selectively\n\n"
        "- Scope-limiting language such as `within the confirmed Core A evidence` is retained where a claim could "
        "otherwise imply universal transfer.\n"
        "- The transition from structural families to related model lineages is sharpened.\n"
        "- The benchmarking pathway is stated as a short ordered testing sequence.\n\n"
        "## V05 Edits Not Carried Forward\n\n"
        "- Repeated section-opening statements that each section addresses an RQ were not retained because headings "
        "and transitions already establish the analytical function.\n"
        "- Process-oriented terminology such as `authorised use` was avoided in the manuscript prose.\n"
        "- The embedded qualitative-symbol Table 3 was replaced by the lead-reviewer-approved numeric maturity table.\n\n"
        "## V06 Evidence and Presentation Decisions\n\n"
        "- Core A model-origin synthesis remains fixed at `n = 56`; supporting evidence layers remain separate.\n"
        "- Table 3 uses confirmed numeric extraction counts and discloses the AI-assisted extraction/lead-reviewer approval boundary.\n"
        "- Figures 1-3 and Tables 1-3 are placed in the manuscript at the relevant analytical locations; supplementary "
        "appendices and Tables S1-S3 are supplied separately for auditability.\n",
        encoding="utf-8",
    )
    print(f"created={MAIN_MD}")
    print(f"created={SUPP_MD}")
    print(f"created={PACK_MD}")
    print(f"created={DECISION_LOG}")


if __name__ == "__main__":
    main()
