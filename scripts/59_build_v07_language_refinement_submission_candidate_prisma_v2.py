#!/usr/bin/env python3
"""Create the V07 manuscript package from V06 by bounded prose revision.

V07 retains all confirmed evidence classifications, PRISMA counts, figures,
tables and references from V06. It refines reader-facing prose and corrects
superseded pending wording in the supplementary materials.
"""

from __future__ import annotations

import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
V06 = ROOT / "outputs" / "revisions" / "v06_submission_candidate"
V07 = ROOT / "outputs" / "revisions" / "v07_submission_candidate"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"

MAIN_V06 = V06 / "bpr_vdf_systematic_review_manuscript_v06.md"
SUPP_V06 = V06 / "supplementary_material_v06.md"
MAIN_V07 = V07 / "bpr_vdf_systematic_review_manuscript_v07.md"
SUPP_V07 = V07 / "supplementary_material_v07.md"
PACK_V07 = V07 / "bpr_vdf_systematic_review_v07_complete_review_pack.md"
REVISION_NOTE = V07 / "v06_to_v07_revision_summary_zh.md"


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"Expected one V06 passage for {label}, found {text.count(old)}.")
    return text.replace(old, new, 1)


def copy_assets_and_support_files() -> None:
    V07.mkdir(parents=True, exist_ok=True)
    shutil.copytree(V06 / "assets", V07 / "assets", dirs_exist_ok=True)
    shutil.copytree(V06 / "tables", V07 / "tables", dirs_exist_ok=True)
    for extension in ("csv", "xlsx"):
        source = V06 / f"core_A_complete_bibliography_v06.{extension}"
        destination = V07 / f"core_A_complete_bibliography_v07.{extension}"
        shutil.copy2(source, destination)


def build_main_markdown() -> None:
    text = MAIN_V06.read_text(encoding="utf-8")
    changes = [
        (
            "research questions",
            "This review addresses three research questions. **RQ1** asks: what new structural forms and substantive modifications have shaped the evolution of BPR/VDF/LPF and road impedance models? **RQ2** asks: how do these models differ across road environment, traffic regime, data source, explanatory factors, calibration approach and evaluation metrics? **RQ3** asks: what requirements for next-generation assignment-compatible VDFs emerge from the limitations and supporting validation evidence? Its contribution is not a catalogue of VDF names, but a PRISMA-reported function-level account of how assignment-compatible impedance models have changed, how mature their evidence is, and what design requirements follow for future development.",
            "Three research questions organise the synthesis. **RQ1** examines the structural forms and substantive modifications that have shaped BPR/VDF/LPF and road impedance model development. **RQ2** compares these models by road environment, traffic regime, data, explanatory factors, calibration and evaluation. **RQ3** identifies requirements for next-generation assignment-compatible VDFs from the limitations and supporting validation evidence. The contribution is a PRISMA-reported, function-level account of model change, evidence maturity and future design requirements, rather than a catalogue of VDF names.",
        ),
        (
            "reader-facing evidence layers",
            "Four retained evidence layers were established. `include_core_A_original_method` identifies studies that propose a new model or a substantive reusable structural change; this layer alone establishes the model-evolution synthesis. `include_core_B_method_evidence` includes methodologically informative comparison, estimation, validation, uncertainty or transferability evidence that does not originate the model. `structured_secondary` contains useful local evidence on environments, datasets or metrics without a new generalisable function. `contextual_background` retains manuals, historical standards, reviews and positioning material. Reports were excluded as `exclude_application_only` when BPR/VDF was only an input to another road application and as `exclude_out_of_scope` when they concerned generic prediction, non-road systems or no qualifying function development.",
            "Four evidence layers were retained. Core A contains studies proposing a new model or a substantive reusable structural change and alone establishes the model-evolution synthesis. Core B contains comparison, estimation, validation, uncertainty or transferability evidence without originating a model. Structured secondary evidence contributes local information on environments, datasets or metrics; contextual sources support history and positioning. Application-only uses of BPR/VDF and studies without qualifying road-function development were excluded.",
        ),
        (
            "Table 1 primary synthesis label",
            "| Primary synthesis | Confirmed include_core_A_original_method studies only. |",
            "| Primary synthesis | Lead-reviewer-confirmed Core A model-origin studies only. |",
        ),
        (
            "search strategy prose",
            "The formal database search was completed on **21 May 2026** using results from Engineering Village/Compendex, TRID, Scopus, Web of Science and IEEE Xplore. Twenty query exports were used: six each from Compendex and TRID, three each from Scopus and Web of Science and two from IEEE. The query design combined explicit BPR/Bureau of Public Roads, volume-delay, link performance and road impedance terminology with traffic assignment, calibration or function-development terms. Alternative-function terminology included Conical, Akcelik, Davidson and Spiess. Terms such as `travel time function` or `speed-flow relationship` were eligible only where coupled with BPR/VDF, impedance or traffic-assignment context; generic travel-time prediction was outside the primary scope. Complete search strategies are supplied in Supplementary Appendix S1.",
            "The formal database search was completed on **21 May 2026** in Engineering Village/Compendex, TRID, Scopus, Web of Science and IEEE Xplore. Twenty query exports combined BPR/Bureau of Public Roads, volume-delay, link performance and road impedance terms with traffic assignment, calibration and function-development terms, together with named analytic alternatives (Conical, Akcelik, Davidson and Spiess). `Travel time function` and `speed-flow relationship` were eligible only when linked to BPR/VDF, impedance or traffic-assignment context. Complete search strategies and database-specific query counts are supplied in Supplementary Appendix S1.",
        ),
        (
            "extraction prose",
            "Each confirmed Core A study was extracted into a function-level matrix recording bibliographic identity; evidence location; named function and equation or mechanism; comparator; modified variables or structural mechanism; calibration or estimation procedure; road setting and traffic regime; data and application context; evaluation and validation; transferability or uncertainty evidence; limitations; and implications for future VDF design. Evidence locations were retained to permit source-level checking of synthesis claims.",
            "Core A extraction recorded bibliographic identity and evidence location; the named function, mechanism and comparator; modified variables; calibration procedure; road setting and data; evaluation, validation, transferability or uncertainty evidence; limitations; and design implications. Evidence locations permit source-level checking of synthesis claims.",
        ),
        (
            "maturity appraisal prose",
            "Model-development appraisal separated eligibility from evidence maturity. A Core A study qualifies through a new or materially changed assignment-compatible function, while readiness for wider planning use requires further evidence. Four maturity levels were assessed from extracted reporting: **Formulated**, where a new function or mechanism is specified; **Calibrated**, where parameters or behaviour are fitted using empirical or high-fidelity simulated evidence; **Validated**, where independent, out-of-sample or cross-setting evidence is provided; and **Deployment-tested**, where assignment behaviour, convergence, operational use or transferability is examined. Table 3 reports study counts at each level by family. Supplementary Table S3 preserves the study-level coding, which was prepared through AI-assisted extraction and approved by the lead reviewer for final synthesis. Non-identification in extraction is treated as an unobserved maturity item, rather than proof that evidence is absent from the source. Closely related eligible reports are linked as model lineages in Figure 2.",
            "Appraisal separated eligibility from evidence maturity. Core A eligibility requires a new or materially changed assignment-compatible function; readiness for wider planning use requires further evidence. Four levels were assessed: **Formulated** (mechanism specified), **Calibrated** (fitted using empirical or high-fidelity simulated evidence), **Validated** (independent, out-of-sample or cross-setting evidence) and **Deployment-tested** (assignment, convergence, operational or transferability testing). Table 3 reports family counts, while Supplementary Table S3 preserves the study-level coding prepared through AI-assisted extraction and approved by the lead reviewer. Evidence not identified in extraction is treated as unobserved rather than absent. Figure 2 links closely related eligible reports as model lineages.",
        ),
        (
            "cross-cutting synthesis",
            "This distribution identifies where modelling pressure has accumulated; it is not a ranking of model success or implementation prevalence. After synthesis-only normalisation of confirmed cross-cutting tags, changes to capacity or V/C treatment occur in 32 Core A studies; vehicle-class or heavy-vehicle adjustment in 19; facility-specific calibration in 16; parameter recalibration in 13; signal/interrupted-flow treatment and weather/road-condition adjustment each in 12; stochasticity/reliability/uncertainty in 11; and queue/spillback/oversaturation and data-driven estimation each in 10. BPR development has therefore increasingly involved what capacity and loading mean under context, not simply which value should be assigned to an exponent.",
            "This distribution indicates where modelling pressure has accumulated, not a ranking of model success. Cross-cutting tags reinforce that interpretation: capacity or V/C treatment occurs in 32 Core A studies, vehicle-class or heavy-vehicle adjustment in 19, facility-specific calibration in 16, parameter recalibration in 13, and signal or weather effects in 12 each. Queue, uncertainty, dynamics and data-supported estimation recur across later families. BPR development has therefore increasingly involved what capacity and loading mean under context, not simply which value is assigned to an exponent.",
        ),
        (
            "lineage interpretation",
            "Beyond family-level evolution, the corpus reveals how related studies develop shared lines of modelling change. Some changes are direct model lineages. The signalised-link travel-time formulations reported by So and colleagues in 2016 and 2017 remain distinct eligible Core A reports because each provides a confirmed model-development contribution, but their positions in Figure 2 are connected: they develop an observed upstream-travel-time approach to signal V/C rather than introducing two unrelated conceptual departures. Similarly, the two 2021 disruption-oriented impedance studies retained in the uncertainty family are connected as related developments in a common risk-sensitive assignment setting. Their retention does not license a claim that the model idea arose independently twice.",
            "Beyond family-level evolution, the corpus reveals shared lines of modelling change. The signalised-link travel-time formulations reported by So and colleagues in 2016 and 2017 remain distinct Core A reports because each contributes to model development. Figure 2 nevertheless links them as a shared lineage: both develop an observed upstream-travel-time approach to signal V/C rather than unrelated conceptual departures. Similarly, the two 2021 disruption-oriented impedance studies are connected as related developments in a common risk-sensitive assignment setting, not as independent origins of the same idea.",
        ),
        (
            "maturity findings",
            "Table 3 distinguishes model-origin evidence from evidence maturity and reports study counts rather than qualitative ranking symbols. Every Core A study is **Formulated** by definition. **Calibrated** evidence is identified in `38/56` studies, **Validated** evidence in `17/56`, explicit cross-setting transfer testing in `2/56`, and assignment or deployment testing in `10/56`; twelve studies explicitly represent or quantify uncertainty. Calibration is most visible in BPR-power, FD-derived and data-supported models, whereas validation remains limited across all families. Cross-setting transfer is especially sparse, although planning use is a central motivation for assignment-compatible function design. These counts describe the approved study-level extraction; they do not imply that evidence not recorded in extraction was absent from the original reports.",
            "Table 3 distinguishes model-origin evidence from maturity. All Core A studies are **Formulated** by definition; `38/56` are **Calibrated**, `17/56` **Validated**, `2/56` explicitly transfer-tested and `10/56` assignment- or deployment-tested. Twelve studies represent or quantify uncertainty. Calibration is most visible in BPR-power, FD-derived and data-supported models, while independent transfer evidence is sparse across families. These counts describe approved extraction; evidence not recorded is treated as unobserved rather than absent.",
        ),
        (
            "AI disclosure",
            "AI-assisted tools were used to organise screening and full-text registers, prepare evidence-extraction text from locally available full texts after lead-reviewer authorisation, check numerical consistency and traceability, and support drafting and language editing of this manuscript. AI-generated recommendations were not treated as independent human eligibility decisions. The lead reviewer read the candidate full texts, confirmed the final evidence-layer classifications and model-contribution judgements used in the synthesis, approved the extracted evidence fields used for this manuscript, and retains responsibility for the interpretation and submitted work.",
            "AI-assisted tools supported screening organisation, evidence-extraction preparation, numerical and traceability checks, and drafting and language editing. They were not treated as independent human eligibility decisions. The lead reviewer read the candidate full texts, confirmed evidence layers and model-contribution judgements, approved the extracted fields and maturity coding used in the synthesis, and retains responsibility for the manuscript.",
        ),
    ]
    for label, old, new in changes:
        text = replace_once(text, old, new, label)
    MAIN_V07.write_text(text, encoding="utf-8")


def build_supplement_and_pack() -> None:
    supplement = SUPP_V06.read_text(encoding="utf-8").replace("V06", "V07").replace("v06", "v07")
    supplementary_changes = [
        (
            "- All confirmed final Core A records have locally auditable Markdown evidence paths.",
            "- Confirmed Core A extraction entries retain auditable evidence-location fields in the evidence register.",
        ),
        (
            "- Confirm the new 56-study evidence-maturity audit in Supplementary Table S3 before treating the Table 3 maturity counts as final manuscript findings.",
            "- The 56-study evidence-maturity coding has been approved for final synthesis and is reported in Supplementary Table S3.",
        ),
        (
            "- Complete the reference-confirmation fields for all 56 Core A studies; the current working prose reference section lists 23 Core A studies and is not yet the final primary-study bibliography.",
            "- Table S1 supplies the complete Core A bibliography; unresolved DOI statuses are reported transparently and do not alter eligibility.",
        ),
        (
            "`ai_use_disclosure_statement_working.md`; manuscript v04",
            "`ai_use_disclosure_statement_working.md`; manuscript V07",
        ),
    ]
    for old, new in supplementary_changes:
        supplement = replace_once(supplement, old, new, f"supplement: {old[:25]}")
    SUPP_V07.write_text(supplement, encoding="utf-8")
    PACK_V07.write_text(
        MAIN_V07.read_text(encoding="utf-8")
        + "\n\n\\newpage\n\n"
        + SUPP_V07.read_text(encoding="utf-8"),
        encoding="utf-8",
    )


def write_revision_documents() -> None:
    REVISION_NOTE.write_text(
        "# V06 至 V07 稿件修订说明\n\n"
        "## 修订定位\n\n"
        "V07 以 V06 为证据和内容基线，只进行投稿语言与呈现层面的定点修订。"
        "本轮没有重新分类研究，没有改变 PRISMA 流程、Core A 范围、结构家族或证据成熟度数值。"
        "修订目标是保留严格的综述方法，同时减少正文中呈现为内部工作流或数据库字段的措辞。\n\n"
        "## 保持不变的研究口径\n\n"
        "- 正式检索：5 个数据库，检索日期为 **21 May 2026**。\n"
        "- Records identified: **2,367**；duplicates removed: **1,005**；records screened: **1,362**。\n"
        "- Full-text reports assessed: **241**；duplicate report copies resolved: **4**；classified study identities: **237**。\n"
        "- Primary model-development synthesis: **Core A n = 56**。\n"
        "- Supporting layers: Core B **81**，structured secondary **11**，contextual background **19**。\n"
        "- Exclusions: application-only **31**，out-of-scope **24**，language **15**。\n"
        "- 七类 Core A structural families 与 Table 3 maturity counts 均保持 V06 的 approved values。\n\n"
        "## 主文改动\n\n"
        "| 位置 | V07 修改 | 理由 |\n"
        "| --- | --- | --- |\n"
        "| Introduction 结尾 | 将三个 RQ 改为更紧凑的分析性表述 | 让贡献陈述更早、更清楚，避免问句堆叠。 |\n"
        "| Methods 2.1 | 正文用 Core A/Core B/secondary/contextual 表述 evidence layers；不再展示原始编码标签 | 保留严格边界，但减少内部表格字段的报告感。正式编码仍保留于审计材料。 |\n"
        "| Methods 2.2 | 压缩 database query 过程说明，将数据库级 query 细节明确交由 Appendix S1 | 主文保留可复现的搜索边界与日期，减少流程化叙述。 |\n"
        "| Methods 2.5 | 精简 extraction 与 maturity 描述 | 保留 eligibility/maturity 分离、AI-assisted extraction approval 和 evidence-location 可追溯性。 |\n"
        "| Section 3 | 压缩 cross-cutting tag 与 lineage 段落 | 突出跨研究结论，减少防御性解释。 |\n"
        "| Section 4 | 将 maturity findings 改为直接的结果句 | 数值不变，结论更易读取。 |\n"
        "| Declaration | 简化 AI disclosure 的句法 | 仍明确 AI 非人工审查者、最终判断及责任属于 lead reviewer。 |\n\n"
        "## 补充材料修正\n\n"
        "V06 补充材料仍残留两项已经完成的待办文字：maturity coding 确认和完整 Core A 题录确认。"
        "V07 将其改为已完成状态说明，并将 checklist 和附件文件名同步为 V07。"
        "这一修正不改变任何研究判定或计数，只使审计材料与已经锁定的正文状态一致。\n\n"
        "## 写作边界\n\n"
        "Methods 仍然保留 PRISMA identity resolution、evidence layers、lead-reviewer confirmation 和 AI transparency，"
        "因为这些要素是该严格 Core A 定义可辩护的基础。V07 仅将内部编码和已完成的流程性说明从主文中适度移出或改写为期刊叙述。\n",
        encoding="utf-8",
    )
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "manuscript_stage_gate_status_v07_prisma_v2.md").write_text(
        "# Manuscript Stage Gate Status - V07\n\n"
        "- Manuscript stage: **post-confirmation language refinement**.\n"
        "- Evidence basis: lead-reviewer-confirmed final evidence register and approved maturity coding used in V06.\n"
        "- Locked outputs retained: Core A n = 56; final classified study identities n = 237; seven structural families unchanged.\n"
        "- V07 action: prose refinement and correction of superseded supplementary pending wording only.\n"
        "- No eligibility, classification, PRISMA count or maturity-count change was made by this script.\n",
        encoding="utf-8",
    )
    (LOGS / "manuscript_section_revision_log_v07_prisma_v2.md").write_text(
        "# Manuscript Section Revision Log - V07\n\n"
        "| Section | Action | Evidence boundary |\n| --- | --- | --- |\n"
        "| Introduction | Tightened RQ and contribution paragraph | Thesis and scope unchanged. |\n"
        "| Methods 2.1-2.5 | Replaced internal code-like labels with reader-facing evidence layers; shortened process prose | PRISMA, eligibility, maturity and AI boundary retained. |\n"
        "| Sections 3-4 | Tightened cross-study and maturity synthesis | Counts and extracted findings unchanged. |\n"
        "| Declaration | Shortened AI disclosure | Lead-reviewer responsibility remains explicit. |\n"
        "| Supplement | Removed obsolete pending statements | Approval status corrected; evidence unchanged. |\n",
        encoding="utf-8",
    )
    source_ledger = LOGS / "manuscript_claim_evidence_ledger_v06_prisma_v2.md"
    ledger = source_ledger.read_text(encoding="utf-8").replace("V06", "V07")
    ledger += "\n- V07 note: all claim-evidence links are inherited unchanged from the approved V06 evidence basis; this revision changes prose only.\n"
    (LOGS / "manuscript_claim_evidence_ledger_v07_prisma_v2.md").write_text(ledger, encoding="utf-8")


def main() -> None:
    copy_assets_and_support_files()
    build_main_markdown()
    build_supplement_and_pack()
    write_revision_documents()
    print(f"created={MAIN_V07}")
    print(f"created={SUPP_V07}")
    print(f"created={PACK_V07}")
    print(f"created={REVISION_NOTE}")


if __name__ == "__main__":
    main()
