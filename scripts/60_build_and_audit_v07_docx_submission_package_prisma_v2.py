#!/usr/bin/env python3
"""Build and audit V07 Word outputs without changing evidence decisions."""

from __future__ import annotations

import csv
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
V07 = ROOT / "outputs" / "revisions" / "v07_submission_candidate"
BUILD = V07 / "build_support"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"
REFERENCE_DOC = ROOT.parent / "Doc_Format" / "manuscript_reference.docx"
MAIN_MD = V07 / "bpr_vdf_systematic_review_manuscript_v07.md"
SUPP_MD = V07 / "supplementary_material_v07.md"
MAIN_DOCX = V07 / "bpr_vdf_systematic_review_manuscript_v07.docx"
SUPP_DOCX = V07 / "supplementary_material_v07.docx"
PACK_DOCX = V07 / "bpr_vdf_systematic_review_v07_complete_review_pack.docx"
PACK_BUILD_MD = BUILD / "_build_complete_review_pack_landscape_transition.md"
PANDOC = shutil.which("pandoc") or "/usr/local/bin/pandoc"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def run(*args: str) -> None:
    subprocess.run(list(args), check=True)


def pandoc_docx(markdown: Path, output: Path) -> None:
    run(
        PANDOC,
        str(markdown),
        "-f",
        "markdown+pipe_tables+yaml_metadata_block+raw_attribute+raw_tex",
        "-t",
        "docx",
        "--reference-doc",
        str(REFERENCE_DOC),
        "--resource-path",
        f"{V07}:{V07 / 'assets'}",
        "--columns",
        "120",
        "-o",
        str(output),
    )


def build_complete_pack_source() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    section_break = """```{=openxml}
<w:p><w:pPr><w:sectPr><w:pgSz w:w="11906" w:h="16838" w:orient="portrait"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr></w:pPr></w:p>
```
"""
    PACK_BUILD_MD.write_text(
        MAIN_MD.read_text(encoding="utf-8")
        + "\n\n"
        + section_break
        + "\n\n"
        + SUPP_MD.read_text(encoding="utf-8"),
        encoding="utf-8",
    )


def make_final_section_landscape(docx: Path) -> None:
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        with zipfile.ZipFile(docx) as archive:
            archive.extractall(directory)
        document = directory / "word" / "document.xml"
        xml = document.read_text(encoding="utf-8")
        sizes = list(re.finditer(r"<w:pgSz\b[^>]*/>", xml))
        if not sizes:
            raise ValueError(f"No final page size element found in {docx.name}.")
        last = sizes[-1]
        xml = xml[: last.start()] + '<w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>' + xml[last.end() :]
        document.write_text(xml, encoding="utf-8")
        with zipfile.ZipFile(docx, "w", compression=zipfile.ZIP_DEFLATED) as target:
            for file in directory.rglob("*"):
                if file.is_file():
                    target.write(file, file.relative_to(directory))


def docx_plain_text(docx: Path) -> str:
    output = subprocess.run([PANDOC, str(docx), "-t", "plain"], check=True, capture_output=True, text=True)
    return output.stdout


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\w]+(?:[-\u2019'][\w]+)*\b", text, flags=re.UNICODE))


def docx_structure(docx: Path) -> tuple[int, int]:
    with zipfile.ZipFile(docx) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
        media = [name for name in archive.namelist() if name.startswith("word/media/")]
    root = ET.fromstring(xml)
    return len(root.findall(f".//{W}tbl")), len(media)


def validate_locked_sources() -> None:
    rows = read_csv(TABLES / "prisma_full_text_final_counts_after_lead_confirmation_prisma_v2.csv")
    found = {row["final_full_text_evidence_layer"]: int(row["unique_study_identities"]) for row in rows}
    required = {
        "include_core_A_original_method": 56,
        "include_core_B_method_evidence": 81,
        "structured_secondary": 11,
        "contextual_background": 19,
        "exclude_application_only": 31,
        "exclude_out_of_scope": 24,
        "excluded_language": 15,
    }
    if found != required or sum(found.values()) != 237:
        raise ValueError(f"Locked PRISMA evidence-layer counts conflict: {found}")
    maturity = read_csv(TABLES / "table3_evidence_maturity_matrix_final_prisma_v2.csv")
    total = next(row for row in maturity if row["structural_family"] == "All Core A studies")
    values = [
        total["formulated_n"],
        total["calibrated_n"],
        total["validated_n"],
        total["cross_setting_transfer_n"],
        total["assignment_or_convergence_test_n"],
        total["uncertainty_representation_n"],
    ]
    if values != ["56/56", "38/56", "17/56", "2/56", "10/56", "12/56"]:
        raise ValueError(f"Approved maturity totals conflict: {values}")


def audit_references(markdown: str) -> list[str]:
    reference_block = markdown.split("References Cited in the Manuscript", 1)[-1]
    prose = markdown.split("References Cited in the Manuscript", 1)[0]
    references = {
        match.group(1) for match in re.finditer(r"^([A-Z][A-Za-z' -]+),", reference_block, flags=re.M)
    }
    if "Bureau of Public Roads. (" in reference_block:
        references.add("Bureau of Public Roads")
    narratives = re.findall(r"\b([A-Z][A-Za-z'-]+)(?:\s+and\s+[A-Z][A-Za-z'-]+)?\s*\(\d{4}\)", prose)
    parentheses = re.findall(r"\b([A-Z][A-Za-z'-]+)(?:\s+et al\.)?,\s*\d{4}", prose)
    cited = {
        {"Akcelik's": "Akcelik", "Roads": "Bureau of Public Roads"}.get(name, name)
        for name in narratives + parentheses
        if name not in {"Table", "Figure", "Core"}
    }
    return sorted(cited - references)


def write_audit(
    main_words: int,
    main_before_references: int,
    supplement_words: int,
    pack_words: int,
    tables: int,
    figures: int,
    unmatched_references: list[str],
) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "manuscript_v07_final_audit_prisma_v2.md").write_text(
        "# Manuscript V07 Final Audit - PRISMA v2\n\n"
        "## Main Submission Manuscript\n\n"
        f"- DOCX: `{MAIN_DOCX}`\n"
        f"- Visible-word count including Abstract, Tables 1-3, captions, declaration and References: **{main_words:,}**.\n"
        f"- User limit: **10,000** words inclusive of Abstract and References; remaining buffer: **{10000 - main_words:,}** words.\n"
        f"- Visible words before the References heading: **{main_before_references:,}**.\n"
        f"- Embedded figures detected: **{figures}**; native Word tables detected: **{tables}**.\n"
        "- Table 3 remains the numeric, lead-reviewer-approved maturity matrix.\n"
        "- Main-text evidence layers are reader-facing; exact decision codes remain available in the evidence registers and supplementary audit files.\n\n"
        "## Locked Evidence Basis\n\n"
        "- Records identified 2,367; duplicates removed 1,005; records screened 1,362; assessed full-text reports 241.\n"
        "- Duplicate reports resolved 4; unique classified study identities 237; primary Core A synthesis n = 56.\n"
        "- Supporting evidence: Core B n = 81; structured secondary n = 11; contextual background n = 19.\n"
        "- Excluded identities: application-only n = 31; out-of-scope n = 24; language n = 15.\n"
        "- Maturity: Formulated 56/56; Calibrated 38/56; Validated 17/56; transfer-tested 2/56; assignment/deployment-tested 10/56; uncertainty represented 12/56.\n\n"
        "## Separate Supporting File Counts\n\n"
        f"- Supplementary DOCX visible words: **{supplement_words:,}**; excluded from the main-manuscript limit.\n"
        f"- Complete review pack visible words: **{pack_words:,}**; supplied for review only, not used for the main limit.\n",
        encoding="utf-8",
    )
    (LOGS / "manuscript_v07_reference_and_package_audit_prisma_v2.md").write_text(
        "# Manuscript V07 Reference and Package Audit\n\n"
        "- Table S1 continues to contain the verified inventory of **56** Core A studies.\n"
        "- V07 preserves the V06 bibliography and DOI-verification status; no new search or eligibility change was performed.\n"
        f"- Parsed in-text author citations without a reference-list surname match: **{len(unmatched_references)}**"
        + (f" (`{'; '.join(unmatched_references)}`).\n" if unmatched_references else ".\n")
        + "- The supplementary wording now records maturity coding and Core A bibliography checks as completed rather than pending.\n"
        "- Search boundary remains five formal databases searched on 21 May 2026, with supplementary recovery reported separately.\n",
        encoding="utf-8",
    )
    (LOGS / "submission_readiness_register_v07_prisma_v2.md").write_text(
        "# Submission Readiness Register - V07\n\n"
        "- Academic content package: generated from the confirmed evidence basis and passed automated count, embedded-output and citation-structure checks.\n"
        "- DOCX visual page-render inspection: to be recorded separately; this does not affect evidence locking.\n"
        "- Main word-limit compliance: passed at the V07 DOCX visible-word count reported in the final audit.\n"
        "- Author completion remains required before submission: author affiliations, corresponding-author details, funding, competing interests, data availability and journal-specific declaration wording.\n",
        encoding="utf-8",
    )


def main() -> None:
    validate_locked_sources()
    pandoc_docx(MAIN_MD, MAIN_DOCX)
    pandoc_docx(SUPP_MD, SUPP_DOCX)
    build_complete_pack_source()
    pandoc_docx(PACK_BUILD_MD, PACK_DOCX)
    make_final_section_landscape(SUPP_DOCX)
    make_final_section_landscape(PACK_DOCX)
    main_text = docx_plain_text(MAIN_DOCX)
    supplement_text = docx_plain_text(SUPP_DOCX)
    pack_text = docx_plain_text(PACK_DOCX)
    main_words = word_count(main_text)
    before_references = word_count(main_text.split("References Cited in the Manuscript", 1)[0])
    supplement_words = word_count(supplement_text)
    pack_words = word_count(pack_text)
    if main_words > 10000:
        raise ValueError(f"V07 manuscript exceeds the 10,000-word limit: {main_words}")
    if before_references >= 8000:
        raise ValueError(f"V07 main text before References has not reduced below the preferred 8,000-word point: {before_references}")
    native_tables, media = docx_structure(MAIN_DOCX)
    if native_tables < 3 or media < 3:
        raise ValueError(f"V07 DOCX lacks required primary outputs: tables={native_tables}; figures={media}")
    prohibited = [
        "include_core_A_original_method",
        "include_core_B_method_evidence",
        "structured_secondary",
        "contextual_background",
        "exclude_application_only",
        "exclude_out_of_scope",
        "subject to final lead-reviewer confirmation",
        "Confirm the new 56-study",
    ]
    for phrase in prohibited:
        if phrase in main_text:
            raise ValueError(f"V07 main manuscript retains internal/pending phrase: {phrase}")
    for token in ["2,367", "1,005", "1,362", "241", "237", "56/56", "38/56", "17/56", "2/56", "10/56", "12/56"]:
        if token not in main_text:
            raise ValueError(f"V07 main manuscript lacks locked number: {token}")
    missing = audit_references(MAIN_MD.read_text(encoding="utf-8"))
    if missing:
        raise ValueError(f"Unmatched in-text reference surnames in V07: {missing}")
    write_audit(main_words, before_references, supplement_words, pack_words, native_tables, media, missing)
    print(f"created={MAIN_DOCX}")
    print(f"created={SUPP_DOCX}")
    print(f"created={PACK_DOCX}")
    print(f"main_visible_word_count={main_words}")
    print(f"main_pre_references_word_count={before_references}")
    print(f"main_word_limit_buffer={10000 - main_words}")
    print(f"native_tables={native_tables}; figures={media}; unmatched_reference_surnames={len(missing)}")


if __name__ == "__main__":
    main()
