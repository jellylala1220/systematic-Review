#!/usr/bin/env python3
"""Build and audit V06 DOCX manuscript and supplementary submission files."""

from __future__ import annotations

import csv
import re
import shutil
import subprocess
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
V06 = ROOT / "outputs" / "revisions" / "v06_submission_candidate"
BUILD = V06 / "build_support"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"
EXTRACTED = ROOT / "data" / "extracted" / "prisma_v2"
REFERENCE_DOC = ROOT.parent / "Doc_Format" / "manuscript_reference.docx"
MAIN_MD = V06 / "bpr_vdf_systematic_review_manuscript_v06.md"
SUPP_MD = V06 / "supplementary_material_v06.md"
MAIN_DOCX = V06 / "bpr_vdf_systematic_review_manuscript_v06.docx"
SUPP_DOCX = V06 / "supplementary_material_v06.docx"
PACK_DOCX = V06 / "bpr_vdf_systematic_review_v06_complete_review_pack.docx"
PACK_BUILD_MD = BUILD / "_build_complete_review_pack_landscape_transition.md"

PANDOC = shutil.which("pandoc") or "/usr/local/bin/pandoc"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
EXPECTED_COUNTS = {
    "Records identified": "2,367",
    "Duplicates removed": "1,005",
    "Records screened": "1,362",
    "full-text reports": "241",
    "study identities": "237",
    "Core A": "56",
    "Core B": "81",
    "structured secondary": "11",
    "contextual background": "19",
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def run(*args: str) -> None:
    subprocess.run(list(args), check=True)


def pandoc_docx(markdown: Path, output: Path, reference: Path) -> None:
    run(
        PANDOC,
        str(markdown),
        "-f",
        "markdown+pipe_tables+yaml_metadata_block+raw_attribute+raw_tex",
        "-t",
        "docx",
        "--reference-doc",
        str(reference),
        "--resource-path",
        f"{V06}:{V06 / 'assets'}",
        "--columns",
        "120",
        "-o",
        str(output),
    )


def make_final_section_landscape(docx: Path) -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        temp = Path(temp_dir)
        with zipfile.ZipFile(docx) as archive:
            archive.extractall(temp)
        document_xml = temp / "word" / "document.xml"
        xml = document_xml.read_text(encoding="utf-8")
        sizes = list(re.finditer(r"<w:pgSz\b[^>]*/>", xml))
        if not sizes:
            raise ValueError("DOCX output does not contain a final page-size element.")
        last = sizes[-1]
        replacement = '<w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
        xml = xml[: last.start()] + replacement + xml[last.end() :]
        document_xml.write_text(xml, encoding="utf-8")
        with zipfile.ZipFile(docx, "w", compression=zipfile.ZIP_DEFLATED) as output:
            for file in temp.rglob("*"):
                if file.is_file():
                    output.write(file, file.relative_to(temp))


def complete_pack_markdown() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    main = MAIN_MD.read_text(encoding="utf-8")
    supplement = SUPP_MD.read_text(encoding="utf-8")
    portrait_transition = """```{=openxml}
<w:p><w:pPr><w:sectPr><w:pgSz w:w="11906" w:h="16838" w:orient="portrait"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr></w:pPr></w:p>
```
"""
    PACK_BUILD_MD.write_text(main + "\n\n" + portrait_transition + "\n\n" + supplement, encoding="utf-8")


def docx_plain_text(docx: Path) -> str:
    result = subprocess.run([PANDOC, str(docx), "-t", "plain"], check=True, capture_output=True, text=True)
    return result.stdout


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\w]+(?:[-\u2019'][\w]+)*\b", text, flags=re.UNICODE))


def docx_structure(docx: Path) -> tuple[int, int, str]:
    with zipfile.ZipFile(docx) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
        media = [name for name in archive.namelist() if name.startswith("word/media/")]
    root = ET.fromstring(xml)
    return len(root.findall(f".//{W}tbl")), len(media), xml


def validate_sources() -> dict[str, int]:
    final_counts = read_csv(TABLES / "prisma_full_text_final_counts_after_lead_confirmation_prisma_v2.csv")
    layer_counts = {
        row["final_full_text_evidence_layer"]: int(row["unique_study_identities"])
        for row in final_counts
    }
    required = {
        "include_core_A_original_method": 56,
        "include_core_B_method_evidence": 81,
        "structured_secondary": 11,
        "contextual_background": 19,
        "exclude_application_only": 31,
        "exclude_out_of_scope": 24,
        "excluded_language": 15,
    }
    if layer_counts != required or sum(layer_counts.values()) != 237:
        raise ValueError(f"Locked PRISMA evidence-layer counts conflict: {layer_counts}")
    maturity = read_csv(TABLES / "table3_evidence_maturity_matrix_final_prisma_v2.csv")
    total = next(row for row in maturity if row["structural_family"] == "All Core A studies")
    if [total[key] for key in ["formulated_n", "calibrated_n", "validated_n", "cross_setting_transfer_n", "assignment_or_convergence_test_n", "uncertainty_representation_n"]] != [
        "56/56", "38/56", "17/56", "2/56", "10/56", "12/56"
    ]:
        raise ValueError("Final maturity totals do not match approved V06 claims.")
    bibliography = read_csv(V06 / "core_A_complete_bibliography_v06.csv")
    if len(bibliography) != 56 or len({row["review_record_id"] for row in bibliography}) != 56:
        raise ValueError("Supplementary Core A bibliography is not 56 unique studies.")
    return required


def audit_references(main_text: str) -> tuple[list[str], list[str]]:
    reference_block = main_text.split("References Cited in the Manuscript", 1)[-1]
    prose = main_text.split("References Cited in the Manuscript", 1)[0]
    reference_surnames = {
        match.group(1)
        for match in re.finditer(r"^([A-Z][A-Za-z' -]+),", reference_block, flags=re.M)
    }
    if "Bureau of Public Roads. (" in reference_block:
        reference_surnames.add("Bureau of Public Roads")
    narrative = re.findall(
        r"\b([A-Z][A-Za-z'-]+)(?:\s+and\s+[A-Z][A-Za-z'-]+)?\s*\(\d{4}\)",
        prose,
    )
    parenthetical = re.findall(r"\b([A-Z][A-Za-z'-]+)(?:\s+et al\.)?,\s*\d{4}", prose)
    cited_surnames = {
        {"Akcelik's": "Akcelik", "Roads": "Bureau of Public Roads"}.get(name, name)
        for name in narrative + parenthetical
        if name not in {"Table", "Figure", "Core"}
    }
    missing = sorted(cited_surnames - reference_surnames)
    return sorted(cited_surnames), missing


def write_logs(main_count: int, supp_count: int, pack_count: int, native_tables: int, media_count: int, missing_refs: list[str]) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "manuscript_v06_final_audit_prisma_v2.md").write_text(
        "# Manuscript V06 Final Audit - PRISMA v2\n\n"
        "## Main Submission Manuscript\n\n"
        f"- DOCX: `{MAIN_DOCX}`\n"
        f"- Visible-word count including Abstract, Tables 1-3, captions, AI declaration and References: **{main_count:,}**.\n"
        f"- Limit: **10,000** words inclusive of Abstract and References; remaining buffer: **{10000 - main_count:,}** words.\n"
        f"- Embedded media objects detected: **{media_count}**; native Word tables detected: **{native_tables}**.\n"
        "- Table 3 is numeric and lead-reviewer-approved; no pending-confirmation or qualitative-symbol version is retained in V06.\n\n"
        "## Locked Synthesis Basis\n\n"
        "- PRISMA identity classification total: **237**.\n"
        "- Primary model-development synthesis: **Core A n = 56**.\n"
        "- Supporting evidence retained separately: Core B n = 81, structured secondary n = 11, contextual n = 19.\n"
        "- Evidence maturity: Formulated 56/56; Calibrated 38/56; Validated 17/56; Cross-setting transfer-tested 2/56; Assignment/deployment-tested 10/56; Uncertainty represented 12/56.\n\n"
        "## Separate Supplementary Files\n\n"
        f"- Supplement visible-word count (reported separately from main limit): **{supp_count:,}**.\n"
        f"- Complete review pack visible-word count (for review only, not submission word-limit assessment): **{pack_count:,}**.\n",
        encoding="utf-8",
    )
    (LOGS / "manuscript_v06_reference_and_supplement_audit_prisma_v2.md").write_text(
        "# Manuscript V06 Reference and Supplement Audit\n\n"
        "- Table S1 contains **56** unique confirmed Core A study identities.\n"
        "- DOI verification retains unresolved statuses transparently; unresolved DOI metadata is not an exclusion criterion.\n"
        f"- Apparent manuscript citation surnames without a parsed reference-list surname match: **{len(missing_refs)}**"
        + (f" (`{'; '.join(missing_refs)}`)." if missing_refs else ".")
        + "\n- Supplementary contents generated: Appendix S1, Tables S1-S3, Appendix S2 and updated PRISMA checklist.\n"
        "- Search boundary remains unchanged: five formal databases searched on 21 May 2026, with supplementary recovery reported separately.\n",
        encoding="utf-8",
    )
    (LOGS / "manuscript_section_revision_log_v06.md").write_text(
        "# Manuscript Section Revision Log - V06\n\n"
        "| Section | V06 action | Reason |\n| --- | --- | --- |\n"
        "| Abstract/Introduction | Retained V04 central thesis | Positions BPR as an interpretable kernel evolving towards context/state/uncertainty-responsive functions. |\n"
        "| Methods | Replaced maturity pending wording; embedded Table 1 and Figure 1 | Reports approved evidence boundary without workflow-heavy detail. |\n"
        "| Section 3 | Embedded Figure 2 and Table 2; sharpened lineage transition | Keeps family-led synthesis and avoids study listing. |\n"
        "| Section 4 | Embedded numeric Table 3; approved maturity wording | Aligns argument with final study-level coding. |\n"
        "| Section 5 | Embedded Figure 3; tightened benchmarking sequence | Expresses next-generation VDF as a review-derived architecture, not a proposed equation. |\n"
        "| Supplement | Added full Core A bibliography, comparison table, maturity coding and PRISMA appendix | Makes the evidence and reporting boundary auditable. |\n",
        encoding="utf-8",
    )
    (LOGS / "manuscript_claim_evidence_ledger_v06_prisma_v2.md").write_text(
        "# Manuscript Claim-Evidence Ledger - V06\n\n"
        "| Manuscript claim | Evidence basis | Manuscript location | Status |\n| --- | --- | --- | --- |\n"
        "| Primary model-evolution corpus contains 56 Core A studies | Lead-confirmed final PRISMA counts and Core A extraction matrix | Abstract; Methods; Sections 3 and 6; Figure 1 | Confirmed |\n"
        "| Seven structural families account for model evolution | Lead-confirmed structural taxonomy | Section 3; Figure 2; Table 2 | Confirmed |\n"
        "| BPR/VDF development moves towards explicit state, context and uncertainty | Core A family synthesis and mechanism summaries | Abstract; Sections 3-5; Figure 3 | Synthesised from confirmed evidence |\n"
        "| Maturity is weaker for transfer and network deployment than formulation/calibration | Lead-approved maturity coding | Sections 4-6; Table 3; Table S3 | Confirmed numeric synthesis |\n"
        "| Architecture is a design agenda, not a new validated equation | Recurrent Core A limitation/future-implication fields | Section 5; Figure 3 | Interpretive boundary retained |\n",
        encoding="utf-8",
    )
    (LOGS / "submission_readiness_register_v06_prisma_v2.md").write_text(
        "# Submission Readiness Register - V06\n\n"
        "- Academic manuscript package: ready subject to visual render review recorded for V06 DOCX outputs.\n"
        "- Core synthesis and PRISMA counts: locked to lead-reviewer-confirmed evidence outputs.\n"
        "- Main word-limit compliance: passed at the generated V06 DOCX count shown in `manuscript_v06_final_audit_prisma_v2.md`.\n"
        "- Administrative completion still required from the author before journal submission: author affiliations, corresponding author details, funding, conflicts of interest, data availability statement and any journal-specific declaration forms.\n",
        encoding="utf-8",
    )


def main() -> None:
    validate_sources()
    pandoc_docx(MAIN_MD, MAIN_DOCX, REFERENCE_DOC)
    pandoc_docx(SUPP_MD, SUPP_DOCX, REFERENCE_DOC)
    complete_pack_markdown()
    pandoc_docx(PACK_BUILD_MD, PACK_DOCX, REFERENCE_DOC)
    make_final_section_landscape(SUPP_DOCX)
    make_final_section_landscape(PACK_DOCX)
    main_text = docx_plain_text(MAIN_DOCX)
    supp_text = docx_plain_text(SUPP_DOCX)
    pack_text = docx_plain_text(PACK_DOCX)
    main_count = word_count(main_text)
    supp_count = word_count(supp_text)
    pack_count = word_count(pack_text)
    if main_count > 10000:
        raise ValueError(f"Main V06 DOCX exceeds word limit: {main_count}")
    native_tables, media_count, main_xml = docx_structure(MAIN_DOCX)
    if native_tables < 3 or media_count < 3:
        raise ValueError(f"Main DOCX lacks embedded outputs: tables={native_tables}, media={media_count}")
    if any(symbol in main_text for symbol in ["✓ common", "◐ partial", "✕ rare", "subject to final lead-reviewer confirmation"]):
        raise ValueError("Main DOCX retains superseded or pending Table 3 language.")
    for token in ["56/56", "38/56", "17/56", "2/56", "10/56", "12/56"]:
        if token not in main_text:
            raise ValueError(f"Main DOCX lacks numeric maturity token: {token}")
    _, missing_refs = audit_references(MAIN_MD.read_text(encoding="utf-8"))
    write_logs(main_count, supp_count, pack_count, native_tables, media_count, missing_refs)
    print(f"created={MAIN_DOCX}")
    print(f"created={SUPP_DOCX}")
    print(f"created={PACK_DOCX}")
    print(f"main_visible_word_count={main_count}")
    print(f"main_word_limit_buffer={10000 - main_count}")
    print(f"native_tables={native_tables}; media_objects={media_count}; unmatched_reference_surnames={len(missing_refs)}")


if __name__ == "__main__":
    main()
