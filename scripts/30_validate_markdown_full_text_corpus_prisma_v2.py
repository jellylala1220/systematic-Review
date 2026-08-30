#!/usr/bin/env python3
"""Validate converted Markdown reports against the PRISMA v2 full-text queue.

This script checks conversion completeness and text/assets quality only. It
does not classify papers or create final inclusion counts.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED = PROJECT_ROOT / "data" / "processed" / "prisma_v2"
MARKDOWN_DIR = PROJECT_ROOT / "data" / "full_text" / "markdowns" / "prisma_v2"
LOG_DIR = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"

QUEUE_CSV = PROCESSED / "full_text_markdown_conversion_queue_prisma_v2.csv"
MASTER_CSV = PROCESSED / "full_text_corpus_master_prisma_v2.csv"
QUALITY_AUDIT_CSV = LOG_DIR / "markdown_file_quality_audit_prisma_v2.csv"
VALIDATION_MD = LOG_DIR / "markdown_corpus_validation_prisma_v2.md"
ELIGIBILITY_WORKLIST_CSV = PROCESSED / "full_text_eligibility_from_markdown_worklist_prisma_v2.csv"

IMAGE_PATTERN = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
WORD_PATTERN = re.compile(r"\b[\w'-]+\b", re.UNICODE)
ALPHA_PATTERN = re.compile(r"[A-Za-z]")


def markdown_escape(value: object) -> str:
    text = "" if pd.isna(value) else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def examine_markdown(row: pd.Series, pdf_pages: float | int | None) -> dict[str, object]:
    md_path = Path(str(row["expected_markdown_path"]))
    pdf_path = Path(str(row["canonical_pdf_path"]))
    result: dict[str, object] = {
        "markdown_queue_order": row["markdown_queue_order"],
        "corpus_record_id": row["corpus_record_id"],
        "review_record_id": row["review_record_id"],
        "source_route": row["source_route"],
        "provisional_role": row["provisional_role"],
        "title": row["title"],
        "canonical_pdf_path": str(pdf_path),
        "canonical_pdf_exists": pdf_path.exists(),
        "expected_markdown_path": str(md_path),
        "markdown_exists": md_path.exists(),
        "markdown_bytes": 0,
        "text_chars": 0,
        "word_count": 0,
        "line_count": 0,
        "heading_count": 0,
        "image_reference_count": 0,
        "broken_image_reference_count": 0,
        "broken_image_references": "",
        "pdf_pages": "" if pd.isna(pdf_pages) else int(pdf_pages),
        "chars_per_pdf_page": "",
        "content_signals": "",
        "quality_flag": "",
        "markdown_validation_status": "",
    }
    flags: list[str] = []
    severe = False

    if not pdf_path.exists():
        flags.append("missing_canonical_pdf")
        severe = True

    if not md_path.exists():
        flags.append("missing_markdown")
        result["quality_flag"] = ";".join(flags)
        result["markdown_validation_status"] = "failed_missing_or_broken_input"
        return result

    text = md_path.read_text(encoding="utf-8", errors="replace")
    non_space = re.sub(r"\s+", "", text)
    alpha_chars = len(ALPHA_PATTERN.findall(text))
    words = WORD_PATTERN.findall(text)
    image_refs = IMAGE_PATTERN.findall(text)
    broken_refs: list[str] = []
    for raw_ref in image_refs:
        target = raw_ref.strip().split(maxsplit=1)[0].strip("<>")
        if target.startswith(("http://", "https://", "data:")):
            continue
        target_path = (md_path.parent / target).resolve()
        if not target_path.exists():
            broken_refs.append(target)

    pages = int(pdf_pages) if pd.notna(pdf_pages) and float(pdf_pages) > 0 else None
    chars_per_page = round(len(non_space) / pages, 1) if pages else ""
    lower = text.lower()
    signals: list[str] = []
    for label, terms in (
        ("abstract", ("abstract",)),
        ("references", ("references", "bibliography")),
        ("bpr", ("bpr", "bureau of public roads")),
        ("vdf", ("volume-delay", "volume delay", "vdf")),
        ("link_performance", ("link performance", "road impedance")),
        ("assignment", ("traffic assignment",)),
    ):
        if any(term in lower for term in terms):
            signals.append(label)

    result.update(
        {
            "markdown_bytes": md_path.stat().st_size,
            "text_chars": len(non_space),
            "word_count": len(words),
            "line_count": len(text.splitlines()),
            "heading_count": sum(1 for line in text.splitlines() if line.lstrip().startswith("#")),
            "image_reference_count": len(image_refs),
            "broken_image_reference_count": len(broken_refs),
            "broken_image_references": ";".join(broken_refs),
            "chars_per_pdf_page": chars_per_page,
            "content_signals": ";".join(signals),
        }
    )

    if not non_space or alpha_chars < 50:
        flags.append("empty_or_non_text_markdown")
        severe = True
    elif len(non_space) < 1000:
        flags.append("very_short_text_under_1000_chars")
    if pages and len(non_space) / pages < 200:
        flags.append("low_text_density_under_200_chars_per_page")
    if broken_refs:
        flags.append("broken_image_reference")
        severe = True

    if severe:
        status = "failed_missing_or_broken_input"
    elif flags:
        status = "quality_review_required"
    else:
        status = "ready_for_full_text_assessment"
    result["quality_flag"] = ";".join(flags)
    result["markdown_validation_status"] = status
    return result


def main() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    queue = pd.read_csv(QUEUE_CSV, dtype=str, keep_default_na=False)
    master = pd.read_csv(MASTER_CSV, dtype=str, keep_default_na=False)
    if len(queue) != 92:
        raise ValueError(f"Expected the locked 92-report Markdown queue, found {len(queue)} rows.")
    if not queue["corpus_record_id"].is_unique:
        raise ValueError("Queue corpus_record_id must be unique.")

    page_lookup = master.set_index("corpus_record_id")["pdf_pages"].to_dict()
    audit_rows = [
        examine_markdown(row, pd.to_numeric(page_lookup.get(row["corpus_record_id"], ""), errors="coerce"))
        for _, row in queue.iterrows()
    ]
    audit = pd.DataFrame(audit_rows)
    audit.to_csv(QUALITY_AUDIT_CSV, index=False, encoding="utf-8-sig")

    expected_md = {Path(path).resolve() for path in queue["expected_markdown_path"]}
    actual_md = {path.resolve() for path in MARKDOWN_DIR.glob("*.md")}
    missing_md = sorted(expected_md - actual_md)
    unexpected_md = sorted(actual_md - expected_md)
    image_assets = sorted(
        path for path in MARKDOWN_DIR.iterdir() if path.suffix.lower() in {".jpeg", ".jpg", ".png"}
    )
    severe = audit[audit["markdown_validation_status"] == "failed_missing_or_broken_input"]
    quality_review = audit[audit["markdown_validation_status"] == "quality_review_required"]
    ready = audit[audit["markdown_validation_status"] == "ready_for_full_text_assessment"]
    total_image_refs = int(audit["image_reference_count"].sum())
    broken_image_refs = int(audit["broken_image_reference_count"].sum())

    worklist = queue.merge(
        audit[
            [
                "corpus_record_id",
                "canonical_pdf_exists",
                "markdown_exists",
                "markdown_bytes",
                "text_chars",
                "word_count",
                "line_count",
                "heading_count",
                "image_reference_count",
                "broken_image_reference_count",
                "pdf_pages",
                "chars_per_pdf_page",
                "content_signals",
                "quality_flag",
                "markdown_validation_status",
            ]
        ],
        on="corpus_record_id",
        how="left",
        validate="one_to_one",
    )
    worklist["eligibility_status"] = "pending_full_text_assessment_from_markdown"
    worklist["full_text_eligibility_decision"] = ""
    worklist["full_text_exclusion_reason"] = ""
    worklist["method_contribution_confirmed"] = ""
    worklist["function_form_or_equation_evidence"] = ""
    worklist["data_road_environment_evidence"] = ""
    worklist["full_text_reviewer_notes"] = ""
    worklist.to_csv(ELIGIBILITY_WORKLIST_CSV, index=False, encoding="utf-8-sig")

    status = "FAIL" if len(severe) or missing_md or unexpected_md else (
        "PASS_WITH_QUALITY_FLAGS" if len(quality_review) else "PASS"
    )
    now = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    lines = [
        "# PRISMA v2 Markdown Corpus Validation",
        "",
        f"- Generated at: `{now}`",
        f"- Status: `{status}`",
        "- Scope: conversion completeness and readability checks only; no full-text eligibility decision or final included count was generated.",
        "",
        "## Queue Alignment",
        "",
        "| Check | Result |",
        "| --- | ---: |",
        f"| Locked Markdown/full-text queue records | {len(queue)} |",
        f"| Canonical PDFs present | {int(audit['canonical_pdf_exists'].sum())} |",
        f"| Expected Markdown files present | {int(audit['markdown_exists'].sum())} |",
        f"| Markdown files in conversion directory | {len(actual_md)} |",
        f"| Missing expected Markdown files | {len(missing_md)} |",
        f"| Unexpected Markdown files | {len(unexpected_md)} |",
        f"| Image assets in conversion directory | {len(image_assets)} |",
        f"| Image references parsed from Markdown | {total_image_refs} |",
        f"| Broken local image references | {broken_image_refs} |",
        "",
        "## Readability Audit",
        "",
        "| Status | Records |",
        "| --- | ---: |",
        f"| Ready for full-text assessment | {len(ready)} |",
        f"| Quality review required before assessment | {len(quality_review)} |",
        f"| Failed missing/broken input check | {len(severe)} |",
        "",
    ]
    if len(quality_review):
        lines.extend(
            [
                "## Quality Review Flags",
                "",
                "| Record | Title | Flag |",
                "| --- | --- | --- |",
            ]
        )
        for _, row in quality_review.iterrows():
            lines.append(
                f"| `{markdown_escape(row['corpus_record_id'])}` | "
                f"{markdown_escape(row['title'])} | `{markdown_escape(row['quality_flag'])}` |"
            )
        lines.append("")
    if len(severe):
        lines.extend(
            [
                "## Blocking Input Problems",
                "",
                "| Record | Flag |",
                "| --- | --- |",
            ]
        )
        for _, row in severe.iterrows():
            lines.append(
                f"| `{markdown_escape(row['corpus_record_id'])}` | "
                f"`{markdown_escape(row['quality_flag'])}` |"
            )
        lines.append("")
    if missing_md or unexpected_md:
        lines.extend(["## File Mismatch", ""])
        for path in missing_md:
            lines.append(f"- Missing: `{path}`")
        for path in unexpected_md:
            lines.append(f"- Unexpected: `{path}`")
        lines.append("")
    lines.extend(
        [
            "## Next Controlled Stage",
            "",
            "- Use the generated eligibility worklist to read each Markdown report and decide full-text eligibility.",
            "- A paper may enter the primary method-evolution synthesis only after its methodological contribution is confirmed from full text.",
            "- Methods and workflow prose can be drafted now; final synthesis results and PRISMA included counts remain pending full-text eligibility.",
            "",
            "## Outputs",
            "",
            f"- Quality audit CSV: `{QUALITY_AUDIT_CSV}`",
            f"- Full-text eligibility worklist CSV: `{ELIGIBILITY_WORKLIST_CSV}`",
        ]
    )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"status={status}")
    print(f"queue_records={len(queue)}")
    print(f"markdown_present={int(audit['markdown_exists'].sum())}")
    print(f"unexpected_markdown={len(unexpected_md)}")
    print(f"image_assets={len(image_assets)}")
    print(f"broken_image_references={broken_image_refs}")
    print(f"ready={len(ready)}")
    print(f"quality_review_required={len(quality_review)}")
    print(f"failed={len(severe)}")
    print(f"validation_report={VALIDATION_MD}")
    print(f"eligibility_worklist={ELIGIBILITY_WORKLIST_CSV}")


if __name__ == "__main__":
    main()
