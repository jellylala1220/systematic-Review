#!/usr/bin/env python3
"""Build a Chinese-assisted manual review table for 226 PRISMA v2 core candidates.

This output is only for fast human reading of titles/abstracts. It does not
change screening, full-text eligibility, or PRISMA counts.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Iterable
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED = PROJECT_ROOT / "data" / "processed" / "prisma_v2"
LOGS = PROJECT_ROOT / "outputs" / "logs" / "prisma_v2"

SOURCE = PROCESSED / "pdf_download_tracker_core_226_prisma_v2.csv"
OUTPUT_CSV = PROCESSED / "manual_review_translation_table_core_226_prisma_v2.csv"
OUTPUT_XLSX = PROCESSED / "manual_review_translation_table_core_226_prisma_v2.xlsx"
VALIDATION_MD = LOGS / "manual_review_translation_table_core_226_validation.md"
TRANSLATION_CACHE = LOGS / "manual_review_translation_cache_core_226.json"

SHEET_NAME = "manual_review_core_226_zh"
TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single"

MAIN_COLUMNS = [
    "review_order",
    "primary_review_record_id",
    "title_en",
    "title_zh",
    "abstract_en",
    "abstract_zh",
    "keywords_en",
    "keywords_zh",
    "year",
    "authors",
    "venue",
    "doi",
    "ai_pre_full_text_decision",
    "full_text_review_priority",
    "download_priority",
    "human_quick_decision",
    "human_notes",
]

TERM_PATTERNS = [
    (r"\bBureau of Public Roads?\b", "TERM_BUREAU_PUBLIC_ROADS"),
    (r"\bBPR functions?\b", "TERM_BPR_FUNCTION"),
    (r"\bBPR curves?\b", "TERM_BPR_CURVE"),
    (r"\bBPR models?\b", "TERM_BPR_MODEL"),
    (r"\bBPR[- ]based\b", "TERM_BPR_BASED"),
    (r"\bvolume[- ]delay functions?\b", "TERM_VDF_FUNCTION"),
    (r"\bvolume[- ]delay relationships?\b", "TERM_VOLUME_DELAY_RELATIONSHIP"),
    (r"\bvolume[- ]delay curves?\b", "TERM_VOLUME_DELAY_CURVE"),
    (r"\bVDFs?\b", "TERM_VDF"),
    (r"\blink performance functions?\b", "TERM_LINK_PERFORMANCE_FUNCTION"),
    (r"\blink cost functions?\b", "TERM_LINK_COST_FUNCTION"),
    (r"\blink travel time functions?\b", "TERM_LINK_TRAVEL_TIME_FUNCTION"),
    (r"\broad impedance functions?\b", "TERM_ROAD_IMPEDANCE_FUNCTION"),
    (r"\btraffic impedance functions?\b", "TERM_TRAFFIC_IMPEDANCE_FUNCTION"),
    (r"\btraffic assignment\b", "TERM_TRAFFIC_ASSIGNMENT"),
    (r"\btransport assignment\b", "TERM_TRANSPORT_ASSIGNMENT"),
    (r"\buser equilibrium\b", "TERM_USER_EQUILIBRIUM"),
    (r"\bsystem optimum\b", "TERM_SYSTEM_OPTIMUM"),
    (r"\bvolume[- ]to[- ]capacity ratios?\b", "TERM_VC_RATIO"),
    (r"\bV/C ratios?\b", "TERM_VC_RATIO"),
    (r"\bfundamental diagrams?\b", "TERM_FUNDAMENTAL_DIAGRAM"),
    (r"\bstochastic capacity\b", "TERM_STOCHASTIC_CAPACITY"),
    (r"\bspeed[- ]flow curves?\b", "TERM_SPEED_FLOW_CURVE"),
    (r"\bspeed[- ]flow relationships?\b", "TERM_SPEED_FLOW_RELATIONSHIP"),
    (r"\btravel time functions?\b", "TERM_TRAVEL_TIME_FUNCTION"),
    (r"\bheavy goods vehicles?\b", "TERM_HGV"),
    (r"\bHGVs?\b", "TERM_HGV"),
    (r"\bheavy trucks?\b", "TERM_HEAVY_TRUCK"),
    (r"\bconnected and autonomous vehicles?\b", "TERM_CAV"),
    (r"\bCAVs?\b", "TERM_CAV"),
]

TERM_RESTORE = {
    "TERM_BUREAU_PUBLIC_ROADS": "美国公路局（Bureau of Public Roads, BPR）",
    "TERM_BPR_FUNCTION": "BPR 函数",
    "TERM_BPR_CURVE": "BPR 曲线",
    "TERM_BPR_MODEL": "BPR 模型",
    "TERM_BPR_BASED": "基于 BPR 的",
    "TERM_VDF_FUNCTION": "交通量-延误函数（VDF）",
    "TERM_VOLUME_DELAY_RELATIONSHIP": "交通量-延误关系",
    "TERM_VOLUME_DELAY_CURVE": "交通量-延误曲线",
    "TERM_VDF": "VDF",
    "TERM_LINK_PERFORMANCE_FUNCTION": "路段性能函数",
    "TERM_LINK_COST_FUNCTION": "路段成本函数",
    "TERM_LINK_TRAVEL_TIME_FUNCTION": "路段行程时间函数",
    "TERM_ROAD_IMPEDANCE_FUNCTION": "道路阻抗函数",
    "TERM_TRAFFIC_IMPEDANCE_FUNCTION": "交通阻抗函数",
    "TERM_TRAFFIC_ASSIGNMENT": "交通分配",
    "TERM_TRANSPORT_ASSIGNMENT": "交通分配",
    "TERM_USER_EQUILIBRIUM": "用户均衡",
    "TERM_SYSTEM_OPTIMUM": "系统最优",
    "TERM_VC_RATIO": "流量-通行能力比（V/C）",
    "TERM_FUNDAMENTAL_DIAGRAM": "基本图",
    "TERM_STOCHASTIC_CAPACITY": "随机通行能力",
    "TERM_SPEED_FLOW_CURVE": "速度-流量曲线",
    "TERM_SPEED_FLOW_RELATIONSHIP": "速度-流量关系",
    "TERM_TRAVEL_TIME_FUNCTION": "行程时间函数",
    "TERM_HGV": "重型货车（HGV）",
    "TERM_HEAVY_TRUCK": "重型货车",
    "TERM_CAV": "网联自动驾驶车辆（CAV）",
}

POSTPROCESS_REPLACEMENTS = [
    ("术语_BPR_功能", "BPR 函数"),
    ("术语 BPR 功能", "BPR 函数"),
    ("术语_VDF_功能", "交通量-延误函数（VDF）"),
    ("术语 VDF 功能", "交通量-延误函数（VDF）"),
    ("术语_交通_分配", "交通分配"),
    ("术语 交通 分配", "交通分配"),
    ("混合整数线性编程", "混合整数线性规划"),
    ("混合整数线性程序", "混合整数线性规划"),
    ("线性编程", "线性规划"),
    ("线性程序", "线性规划"),
    ("整数编程", "整数规划"),
    ("整数程序", "整数规划"),
    ("体积延迟", "交通量-延误"),
    ("音量", "交通量"),
    ("音量延迟功能", "交通量-延误函数（VDF）"),
    ("体积延迟功能", "交通量-延误函数（VDF）"),
    ("体积延迟函数", "交通量-延误函数（VDF）"),
    ("音量延迟函数", "交通量-延误函数（VDF）"),
    ("卷延迟函数", "交通量-延误函数（VDF）"),
    ("链接性能函数", "路段性能函数"),
    ("链路性能函数", "路段性能函数"),
    ("链接成本函数", "路段成本函数"),
    ("链路成本函数", "路段成本函数"),
    ("链接行驶时间", "路段行程时间"),
    ("链路行驶时间", "路段行程时间"),
    ("道路阻抗功能", "道路阻抗函数"),
    ("交通阻抗功能", "交通阻抗函数"),
    ("流量分配", "交通分配"),
    ("交通任务", "交通分配"),
    ("用户平衡", "用户均衡"),
    ("系统最佳", "系统最优"),
    ("基本图表", "基本图"),
    ("校准", "标定"),
    ("容量", "通行能力"),
    ("道路链接", "道路路段"),
    ("网络链接", "网络路段"),
    ("链接", "路段"),
    ("链路", "路段"),
    ("交通延迟", "交通延误"),
    ("延迟函数", "延误函数"),
    ("延迟", "延误"),
    ("周期性排", "周期性车队"),
    ("这些排", "这些车队"),
    ("旅行时间", "行程时间"),
    ("旅行成本", "出行成本"),
    ("行驶时间", "行程时间"),
]


def clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "nat"}:
        return ""
    return " ".join(text.split())


def protect_terms(text: str) -> str:
    protected = text
    for pattern, token in TERM_PATTERNS:
        protected = re.sub(pattern, token, protected, flags=re.IGNORECASE)
    return protected


def restore_terms(text: str) -> str:
    restored = text
    for token, value in TERM_RESTORE.items():
        restored = restored.replace(token, value)
        restored = restored.replace(token.lower(), value)
        restored = restored.replace(token.title(), value)
    for old, new in POSTPROCESS_REPLACEMENTS:
        restored = restored.replace(old, new)
    restored = re.sub(r"\s+", " ", restored).strip()
    restored = restored.replace(" ,", "，").replace(" .", "。").replace(" ;", "；").replace(" :", "：")
    restored = restored.replace(",", "，")
    return restored


def split_text(text: str, limit: int = 3900) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts: list[str] = []
    current: list[str] = []
    current_len = 0
    sentences = re.split(r"(?<=[.!?])\s+", text)
    for sentence in sentences:
        if current and current_len + len(sentence) + 1 > limit:
            parts.append(" ".join(current))
            current = [sentence]
            current_len = len(sentence)
        else:
            current.append(sentence)
            current_len += len(sentence) + 1
    if current:
        parts.append(" ".join(current))
    return parts


def google_translate(text: str, cache: dict[str, str], *, pause_seconds: float = 0.04) -> str:
    original = clean(text)
    if not original:
        return ""
    protected = protect_terms(original)
    if protected in cache:
        return restore_terms(cache[protected])
    translated_parts = []
    for part in split_text(protected):
        params = urlencode({"client": "gtx", "sl": "en", "tl": "zh-CN", "dt": "t", "q": part})
        request = Request(f"{TRANSLATE_URL}?{params}", headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(request, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))
        translated_parts.append("".join(chunk[0] for chunk in data[0] if chunk and chunk[0]))
        time.sleep(pause_seconds)
    translated = restore_terms(" ".join(translated_parts))
    cache[protected] = translated
    return translated


def fallback_translate(text: str) -> str:
    original = clean(text)
    if not original:
        return ""
    return restore_terms(protect_terms(original))


def translate_text(text: str, cache: dict[str, str], errors: list[str], record_id: str, field: str) -> str:
    try:
        return google_translate(text, cache)
    except Exception as exc:  # pragma: no cover - runtime network fallback
        errors.append(f"{record_id}:{field}:{type(exc).__name__}:{exc}")
        return fallback_translate(text)


def parse_bundle_translation(translated: str) -> tuple[str, str, str] | None:
    markers = ["ZXQ_TITLE_BEGIN", "ZXQ_ABSTRACT_BEGIN", "ZXQ_KEYWORDS_BEGIN"]
    if not all(marker in translated for marker in markers):
        return None
    title_part = translated.split("ZXQ_TITLE_BEGIN", 1)[1].split("ZXQ_ABSTRACT_BEGIN", 1)[0]
    abstract_part = translated.split("ZXQ_ABSTRACT_BEGIN", 1)[1].split("ZXQ_KEYWORDS_BEGIN", 1)[0]
    keywords_part = translated.split("ZXQ_KEYWORDS_BEGIN", 1)[1]
    return clean(title_part), clean(abstract_part), clean(keywords_part)


def translate_bundle(
    title: str,
    abstract: str,
    keywords: str,
    cache: dict[str, str],
    errors: list[str],
    record_id: str,
) -> tuple[str, str, str]:
    bundle = "\n".join(
        [
            "ZXQ_TITLE_BEGIN",
            clean(title),
            "ZXQ_ABSTRACT_BEGIN",
            clean(abstract),
            "ZXQ_KEYWORDS_BEGIN",
            clean(keywords),
        ]
    )
    cache_key = "BUNDLE::" + protect_terms(bundle)
    if cache_key in cache:
        parsed = parse_bundle_translation(restore_terms(cache[cache_key]))
        if parsed is not None:
            return parsed
    try:
        translated = google_translate(bundle, cache)
        cache[cache_key] = translated
        parsed = parse_bundle_translation(translated)
        if parsed is not None:
            return parsed
        errors.append(f"{record_id}:bundle_parse:markers missing after translation")
    except Exception as exc:  # pragma: no cover - runtime network fallback
        errors.append(f"{record_id}:bundle:{type(exc).__name__}:{exc}")
    return (
        translate_text(title, cache, errors, record_id, "title"),
        translate_text(abstract, cache, errors, record_id, "abstract"),
        translate_text(keywords, cache, errors, record_id, "keywords"),
    )


def load_cache() -> dict[str, str]:
    if not TRANSLATION_CACHE.exists():
        return {}
    try:
        return json.loads(TRANSLATION_CACHE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_cache(cache: dict[str, str]) -> None:
    TRANSLATION_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def build_table() -> tuple[pd.DataFrame, list[str]]:
    source = pd.read_csv(SOURCE, dtype=str).fillna("")
    cache = load_cache()
    errors: list[str] = []
    rows = []
    total = len(source)
    for idx, raw in enumerate(source.to_dict("records"), start=1):
        record_id = clean(raw.get("primary_review_record_id", ""))
        title_en = clean(raw.get("title", ""))
        abstract_en = clean(raw.get("abstract_for_screening", ""))
        keywords_en = clean(raw.get("keywords_for_screening", ""))
        title_zh, abstract_zh, keywords_zh = translate_bundle(title_en, abstract_en, keywords_en, cache, errors, record_id)
        rows.append(
            {
                "review_order": clean(raw.get("download_queue_position", "")),
                "primary_review_record_id": record_id,
                "title_en": title_en,
                "title_zh": title_zh,
                "abstract_en": abstract_en,
                "abstract_zh": abstract_zh,
                "keywords_en": keywords_en,
                "keywords_zh": keywords_zh,
                "year": clean(raw.get("year", "")),
                "authors": clean(raw.get("authors", "")),
                "venue": clean(raw.get("venue", "")),
                "doi": clean(raw.get("doi", "")),
                "ai_pre_full_text_decision": clean(raw.get("assistant_pre_full_text_decision", "")),
                "full_text_review_priority": clean(raw.get("full_text_review_priority", "")),
                "download_priority": clean(raw.get("download_priority", "")),
                "human_quick_decision": "",
                "human_notes": "",
            }
        )
        if idx % 10 == 0 or idx == total:
            save_cache(cache)
            print(f"translated {idx}/{total}", flush=True)
    save_cache(cache)
    table = pd.DataFrame(rows, columns=MAIN_COLUMNS)
    table["_review_order_num"] = pd.to_numeric(table["review_order"], errors="coerce").fillna(99999)
    table = table.sort_values(["_review_order_num", "primary_review_record_id"]).drop(columns=["_review_order_num"])
    return table, errors


def make_readme(errors: Iterable[str]) -> pd.DataFrame:
    generated_at = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    return pd.DataFrame(
        [
            {"item": "purpose", "value": "Chinese-assisted fast manual review table for the 226 study-level BPR/VDF core candidates."},
            {"item": "source", "value": str(SOURCE.relative_to(PROJECT_ROOT))},
            {"item": "translation_policy", "value": "Machine initial translation with protected BPR/VDF traffic-engineering glossary; English source columns preserved."},
            {"item": "screening_decisions_changed", "value": "no"},
            {"item": "final_prisma_included_count_generated", "value": "no"},
            {"item": "translation_fallback_count", "value": str(len(list(errors)))},
            {"item": "generated_at", "value": generated_at},
        ]
    )


def write_outputs() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    table, errors = build_table()
    table.to_csv(OUTPUT_CSV, index=False)
    with pd.ExcelWriter(OUTPUT_XLSX, engine="openpyxl") as writer:
        make_readme(errors).to_excel(writer, sheet_name="README", index=False)
        table.to_excel(writer, sheet_name=SHEET_NAME, index=False)
        workbook = writer.book
        worksheet = writer.sheets[SHEET_NAME]
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = worksheet.dimensions
        widths = {
            "A": 12,
            "B": 22,
            "C": 48,
            "D": 48,
            "E": 76,
            "F": 76,
            "G": 52,
            "H": 52,
            "I": 10,
            "J": 28,
            "K": 24,
            "L": 20,
            "M": 28,
            "N": 34,
            "O": 34,
            "P": 24,
            "Q": 38,
        }
        for col, width in widths.items():
            worksheet.column_dimensions[col].width = width
        for row in worksheet.iter_rows(min_row=2, max_row=worksheet.max_row):
            for cell in row:
                cell.alignment = cell.alignment.copy(wrap_text=True, vertical="top")
        worksheet.sheet_view.zoomScale = 85
        readme = writer.sheets["README"]
        readme.freeze_panes = "A2"
        readme.auto_filter.ref = readme.dimensions
        readme.column_dimensions["A"].width = 34
        readme.column_dimensions["B"].width = 120
    validate(table, errors)


def validate(table: pd.DataFrame, errors: list[str]) -> None:
    validation_errors = []
    if len(table) != 226:
        validation_errors.append(f"output rows {len(table)} != 226")
    if table["primary_review_record_id"].duplicated().any():
        validation_errors.append("primary_review_record_id is not unique")
    if list(table.columns) != MAIN_COLUMNS:
        validation_errors.append("output columns do not match required fixed schema")
    for col in ["title_en", "abstract_en", "keywords_en"]:
        if col not in table.columns:
            validation_errors.append(f"missing English source column {col}")
    translation_pairs = [
        ("title_en", "title_zh"),
        ("abstract_en", "abstract_zh"),
        ("keywords_en", "keywords_zh"),
    ]
    for source_col, zh_col in translation_pairs:
        source_nonblank = table[source_col].astype(str).str.strip().ne("")
        zh_blank = table[zh_col].astype(str).str.strip().eq("")
        if (source_nonblank & zh_blank).any():
            validation_errors.append(f"blank translated values in {zh_col} where {source_col} is nonblank")
    if table["human_quick_decision"].astype(str).str.strip().ne("").any():
        validation_errors.append("human_quick_decision is not blank")
    if table["human_notes"].astype(str).str.strip().ne("").any():
        validation_errors.append("human_notes is not blank")
    if not OUTPUT_CSV.exists() or not OUTPUT_XLSX.exists():
        validation_errors.append("output CSV/XLSX missing")

    lines = [
        "# Manual Review Translation Table Validation",
        "",
        f"- Output rows: {len(table)}",
        f"- Output CSV: `{OUTPUT_CSV.relative_to(PROJECT_ROOT)}`",
        f"- Output workbook: `{OUTPUT_XLSX.relative_to(PROJECT_ROOT)}`",
        f"- Source: `{SOURCE.relative_to(PROJECT_ROOT)}`",
        f"- Translation fallback/errors: {len(errors)}",
        "- English title/abstract/keywords preserved: yes",
        "- Chinese title/abstract/keywords added: yes",
        "- Human quick-review fields blank: yes",
        "- Screening decisions changed: no",
        "- Final human-verified PRISMA counts generated: no",
        "- Validation note: translation table only, no screening decision changed.",
        "",
    ]
    if errors:
        lines.append("## Translation Fallback Log")
        lines.extend(f"- {error}" for error in errors[:50])
        if len(errors) > 50:
            lines.append(f"- ... {len(errors) - 50} more")
        lines.append("")
    if validation_errors:
        lines.append("## FAIL")
        lines.extend(f"- {error}" for error in validation_errors)
    else:
        lines.append("## PASS")
        lines.extend(
            [
                "- Output table has exactly 226 unique records.",
                "- Required fixed columns are present in order.",
                "- Existing PRISMA screening/full-text files are only read, not modified.",
            ]
        )
    VALIDATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if validation_errors:
        raise RuntimeError("manual review translation table validation failed: " + "; ".join(validation_errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    write_outputs()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
