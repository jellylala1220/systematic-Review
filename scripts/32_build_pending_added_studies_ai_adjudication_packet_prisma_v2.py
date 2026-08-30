#!/usr/bin/env python3
"""Prepare an AI-assisted adjudication packet for the 14 added Markdown studies.

This script writes recommendation artifacts only. It does not populate formal
lead-reviewer decisions or alter the merged full-text assessment register.
Recommendations are based on full-text Markdown evidence anchors inspected for
the manuscript-stage reconciliation.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
EXTRACTED = ROOT / "data" / "extracted" / "prisma_v2"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
DRAFTS = ROOT / "outputs" / "drafts" / "transport_reviews"
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"

CONFIRMATION_QUEUE = EXTRACTED / "lead_reviewer_next_confirmation_queue_prisma_v2.csv"
MERGED_REGISTER = EXTRACTED / "merged_full_text_assessment_register_prisma_v2.csv"
CORE_A_MATRIX = EXTRACTED / "validated_core_A_extraction_matrix_prisma_v2.csv"
PACKET = EXTRACTED / "ai_assisted_pending_added_studies_adjudication_packet_prisma_v2.csv"
SUMMARY = TABLES / "ai_assisted_pending_added_studies_recommendation_summary_prisma_v2.csv"
VALIDATION = LOGS / "ai_assisted_pending_added_studies_adjudication_validation_prisma_v2.md"
MEMO = DRAFTS / "pending_added_studies_ai_review_memo_zh.md"

ALLOWED = {
    "include_core_A_original_method",
    "include_core_B_method_evidence",
    "structured_secondary",
    "contextual_background",
    "exclude_application_only",
    "exclude_out_of_scope",
    "maybe_full_text_required",
}

RECOMMENDATIONS: dict[str, dict[str, str]] = {
    "BPRVDFV2000068": {
        "ai_recommended_decision": "contextual_background",
        "ai_confidence": "high",
        "ai_reason_zh": "题名和正文明确为对 link capacity/volume-delay curves 的综述，用于历史定位与滚雪球，不是原创函数。",
        "model_contribution_assessment_zh": "总结测量方法、函数适配性与可迁移性问题，未提出本研究的新模型。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "historical_review; transferability_context",
        "evidence_location": "L11-L21",
        "evidence_basis_zh": "摘要与引言声明其任务是评述交通分配所用 link capacity/volume-delay curves 的现状。",
        "scope_risk_flag": "key_historical_review_retain_for_citation_chasing",
        "effect_if_confirmed": "retained_contextual_not_primary_synthesis",
    },
    "BPRVDFV2000297": {
        "ai_recommended_decision": "structured_secondary",
        "ai_confidence": "high",
        "ai_reason_zh": "以南京 RFID 数据对既有 BPR 框架作分时段本地标定并比较拟合度，提供环境与数据证据，但没有可泛化的新函数结构。",
        "model_contribution_assessment_zh": "对城市交叉口干扰条件下的 BPR 参数差异有信息价值；核心贡献是本地校准。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "parameter_recalibration; urban_interrupted_flow; RFID_data; time_period_stratification",
        "evidence_location": "L61-L89; L143-L149; L220-L262",
        "evidence_basis_zh": "正文把标准 BPR 线性化后按时段拟合南京 RFID 数据，并将结果表述为 local area calibration。",
        "scope_risk_flag": "local_calibration_not_new_structure",
        "effect_if_confirmed": "support_environment_data_metric_comparison_only",
    },
    "BPRVDFV2000340": {
        "ai_recommended_decision": "exclude_application_only",
        "ai_confidence": "high",
        "ai_reason_zh": "研究开放社区对容量和通行时间的影响，调用已有 BPR 公式与 KCL 进行情景计算，并未开发新的 VDF。",
        "model_contribution_assessment_zh": "BPR 是开放社区政策仿真的计算组件，结果围绕 Braess paradox 和社区开放展开。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "network_design_application; community_opening; KCL",
        "evidence_location": "L105-L123; L169-L219",
        "evidence_basis_zh": "方法段明示采用已有 Wang 等人的 BPR 公式；结论评价开放社区方案而非新函数。",
        "scope_risk_flag": "bpr_in_title_but_application_only",
        "effect_if_confirmed": "exclude_from_primary_and_supporting_model_synthesis",
    },
    "BPRVDFV2000559": {
        "ai_recommended_decision": "exclude_application_only",
        "ai_confidence": "high",
        "ai_reason_zh": "新贡献为多式联运级联失效的 CVaR 与负载重分配方法，BPR 仅用于构造风险/行程时间输入。",
        "model_contribution_assessment_zh": "未提出 road-link BPR/VDF/LPF 函数结构；研究目标也不是道路交通分配函数发展。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "multimodal_network; risk_control; CVaR_application",
        "evidence_location": "L19; L45; L89-L111; L383-L385",
        "evidence_basis_zh": "作者将 BPR 用于改进 CVaR 并求解多式联运网络的负载重分配。",
        "scope_risk_flag": "non_road_multimodal_application",
        "effect_if_confirmed": "exclude_from_model_evolution_corpus",
    },
    "BPRVDFV2000255": {
        "ai_recommended_decision": "exclude_out_of_scope",
        "ai_confidence": "high",
        "ai_reason_zh": "研究以 soft set 建立天气条件下的 travel-time prediction model，BPR 仅作为精度比较基准。",
        "model_contribution_assessment_zh": "不定义用于交通分配或 link impedance 的新 VDF/LPF。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "weather; travel_time_prediction; comparator_only",
        "evidence_location": "L7-L9; L42-L46",
        "evidence_basis_zh": "摘要表述为预测模型并说明与 BPR function model 比较预测误差。",
        "scope_risk_flag": "generic_prediction_with_bpr_comparator",
        "effect_if_confirmed": "exclude_from_review_scope",
    },
    "BPRVDFV2000432": {
        "ai_recommended_decision": "exclude_application_only",
        "ai_confidence": "medium",
        "ai_reason_zh": "论文建立社区开放后的道路容量评价模型，虽组合 BPR、非机动车与行人因素，但结果对象是容量政策评估而非通用阻抗函数发展。",
        "model_contribution_assessment_zh": "包含应用场景中的 travel-time/capacity model 修改，尚未证明为可迁移的 assignment-compatible VDF 新结构。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "community_opening; pedestrian_nonmotor_adjustment; capacity_evaluation_application",
        "evidence_location": "L149-L151; L256-L282; L303-L309",
        "evidence_basis_zh": "方法将 BPR 与 RCA/多层网络容量评价结合；结论报告社区开放的容量变化。",
        "scope_risk_flag": "possible_function_modification_with_application_objective",
        "effect_if_confirmed": "exclude_application_only_unless_lead_reviewer_identifies_reusable_vdf",
    },
    "BPRVDFV2000434": {
        "ai_recommended_decision": "exclude_application_only",
        "ai_confidence": "high",
        "ai_reason_zh": "研究提出的是间歇公交专用道动态控制优化方法，使用 HCM delay equation 和 BPR 构造控制目标，未提出新的 VDF。",
        "model_contribution_assessment_zh": "BPR 服务于公交优先控制应用，研究对象超出新的 road-link VDF 方法演变核心。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "bus_lane_control; public_transport_priority; optimization_application",
        "evidence_location": "L52-L54; L722-L724",
        "evidence_basis_zh": "贡献陈述和结论均聚焦 bus lane setting/control，并说明依据 HCM 与 BPR 构造模型。",
        "scope_risk_flag": "public_transport_control_using_bpr",
        "effect_if_confirmed": "exclude_from_primary_model_synthesis",
    },
    "BPRVDFV2000266": {
        "ai_recommended_decision": "exclude_application_only",
        "ai_confidence": "medium",
        "ai_reason_zh": "全文含 modified BPR 与排队模块，但其中心贡献为风险态度异质性的动态方式选择框架；密度式 BPR 修改明确参考既有研究。",
        "model_contribution_assessment_zh": "可能提供 BPR 作为行为模型组件的应用证据，但不是明确原创的 assignment-compatible VDF。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "density_based_bpr_used_in_application; hypercongestion_queue; mode_choice",
        "evidence_location": "L51-L55; L102-L140; L449-L451",
        "evidence_basis_zh": "正文称依据 Kucharski and Drabicki 将 BPR 改为密度形式，并嵌入风险方式选择模型。",
        "scope_risk_flag": "possible_core_false_negative_modified_bpr_but_borrowed_for_mode_choice",
        "effect_if_confirmed": "exclude_application_only_or_promote_only_with_original_function_evidence",
    },
    "EXTBPR0001": {
        "ai_recommended_decision": "contextual_background",
        "ai_confidence": "high",
        "ai_reason_zh": "这是美国公路局的 Traffic Assignment Manual，是 BPR 起源和历史定位的重要来源，但按协议不作为原创模型研究计数。",
        "model_contribution_assessment_zh": "标准/手册型来源，用于解释早期交通分配语境和 citation chasing。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "BPR_origin; manual_or_standard; historical_context",
        "evidence_location": "L40-L41; L86-L94",
        "evidence_basis_zh": "文档身份为 Bureau of Public Roads manual，并说明完整 traffic assignment process。",
        "scope_risk_flag": "foundational_manual_retain_contextually",
        "effect_if_confirmed": "retained_contextual_not_primary_synthesis",
    },
    "EXTBPR0002": {
        "ai_recommended_decision": "include_core_B_method_evidence",
        "ai_confidence": "high",
        "ai_reason_zh": "比较 FHWA/BPR 型函数与 Davidson 函数在 equilibrium assignment 中的影响，并讨论容量定义和道路类型参数问题，但不提出新的核心函数。",
        "model_contribution_assessment_zh": "可支持函数族比较、容量敏感性和适用性论证，不作为新模型起点。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "function_family_comparison; capacity_definition; assignment_validation",
        "evidence_location": "L39-L43; L184-L190; L263-L269",
        "evidence_basis_zh": "作者说明不测试或拟合新函数，而是比较两类既有 congestion curves 对分配结果的影响。",
        "scope_risk_flag": "",
        "effect_if_confirmed": "retain_as_comparative_method_evidence",
    },
    "EXTBPR0003": {
        "ai_recommended_decision": "include_core_A_original_method",
        "ai_confidence": "high",
        "ai_reason_zh": "论文明确提出替代 Davidson 的新 travel-time function，同时给出 steady-state 和 time-dependent forms，并解释参数与交通控制条件。",
        "model_contribution_assessment_zh": "满足原创 assignment-compatible link travel-time/VDF 结构贡献标准。",
        "proposed_primary_structural_family": "alternative_static_analytic_vdf",
        "proposed_cross_cutting_tags": "time_dependent_representation; capacity_treatment; signal_intersection_interrupted_flow",
        "evidence_location": "L47-L53; L229-L273; L325-L329",
        "evidence_basis_zh": "正文给出新函数方程并声明其用于克服 Davidson 的概念与标定问题。",
        "scope_risk_flag": "",
        "effect_if_confirmed": "add_to_primary_core_A_synthesis",
    },
    "EXTBPR0004": {
        "ai_recommended_decision": "include_core_B_method_evidence",
        "ai_confidence": "medium",
        "ai_reason_zh": "报告为将 HCM delay relations 接入预测/分配模型提供规范、参数与容量处理建议，主要是标准适配和参数方法证据。",
        "model_contribution_assessment_zh": "可支撑 facility-specific capacity/BPR calibration 比较；尚不足以判为原创新函数家族。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "HCM_compatibility; facility_specific_parameters; signal_intersection_delay",
        "evidence_location": "L68-L86; L286-L356; L719-L727",
        "evidence_basis_zh": "报告提出速度-交通量参数和 HCM-type delay specification，并讨论如何调整旧 BPR 参数。",
        "scope_risk_flag": "technical_report_possible_core_A_if_new_reusable_function_confirmed",
        "effect_if_confirmed": "retain_as_method_evidence_pending_lead_core_boundary_check",
    },
    "EXTBPR0006": {
        "ai_recommended_decision": "include_core_A_original_method",
        "ai_confidence": "high",
        "ai_reason_zh": "提出将拥堵概率及放大因子嵌入 BPR 的概率动态 generalized impedance，并置入 SUE assignment 框架。",
        "model_contribution_assessment_zh": "形成新的随机/可靠性嵌入式道路阻抗结构，明确面向路网分配。",
        "proposed_primary_structural_family": "stochastic_reliability_uncertainty_embedded_function",
        "proposed_cross_cutting_tags": "congestion_probability; dynamic_impedance; disruption; SUE_assignment",
        "evidence_location": "L75-L79; L92-L98; L120-L134",
        "evidence_basis_zh": "方法段定义拥堵概率与放大因子，并给出嵌入传统 BPR 的 improved impedance function。",
        "scope_risk_flag": "recent_user_supplied_external_source_check_bibliographic_metadata",
        "effect_if_confirmed": "add_to_primary_core_A_synthesis",
    },
    "EXTBPR0007": {
        "ai_recommended_decision": "include_core_A_original_method",
        "ai_confidence": "high",
        "ai_reason_zh": "提出静态分配可用的 instantaneous traffic assignment model，以新的瞬时排队延误机制表达时段内需求波动和容量超限。",
        "model_contribution_assessment_zh": "属于 assignment-compatible capacity/queue/oversaturation link-performance framework 的原创贡献。",
        "proposed_primary_structural_family": "capacity_queue_or_oversaturation_based_function",
        "proposed_cross_cutting_tags": "instantaneous_queue; capacity_constraint; within_period_demand_fluctuation; stochastic_user_equilibrium",
        "evidence_location": "L35-L39; L61-L67; L143-L161; L324-L368",
        "evidence_basis_zh": "摘要及方法定义新的 instantaneous queue/ITA，关联 link capacity、delay 和 assignment fixed-point formulation。",
        "scope_risk_flag": "",
        "effect_if_confirmed": "add_to_primary_core_A_synthesis",
    },
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    for directory in (EXTRACTED, LOGS, DRAFTS, TABLES):
        directory.mkdir(parents=True, exist_ok=True)

    source_paths = (CONFIRMATION_QUEUE, MERGED_REGISTER, CORE_A_MATRIX)
    before = {str(path.relative_to(ROOT)): sha256(path) for path in source_paths}
    queue = pd.read_csv(CONFIRMATION_QUEUE, keep_default_na=False)
    pending = queue[queue["confirmation_task"] == "assign_evidence_layer_for_added_markdown_study"].copy()
    if len(pending) != 14 or not pending["review_record_id"].is_unique:
        raise ValueError("Expected 14 unique added Markdown studies awaiting role adjudication.")
    if set(pending["review_record_id"]) != set(RECOMMENDATIONS):
        missing = set(pending["review_record_id"]) - set(RECOMMENDATIONS)
        extra = set(RECOMMENDATIONS) - set(pending["review_record_id"])
        raise ValueError(f"Recommendation coverage mismatch. Missing={missing}; extra={extra}")

    packet_rows: list[dict[str, str]] = []
    for _, row in pending.iterrows():
        recommendation = RECOMMENDATIONS[row["review_record_id"]]
        if recommendation["ai_recommended_decision"] not in ALLOWED:
            raise ValueError(f"Unapproved decision for {row['review_record_id']}")
        packet_rows.append(
            {
                "assessment_record_id": row["assessment_record_id"],
                "review_record_id": row["review_record_id"],
                "title": row["title"],
                "authors": row["authors"],
                "year": row["year"],
                "venue": row["venue"],
                "doi": row["doi"],
                "identification_route": row["identification_route"],
                "full_text_access_mode": row["full_text_access_mode"],
                "markdown_path": row["local_markdown_path"],
                "formal_status_before_packet": row["protocol_adjudicated_evidence_layer"],
                **recommendation,
                "ai_evidence_source": "local_full_text_markdown_read_for_manuscript_stage_triage",
                "ai_review_status": "ai_full_text_recommendation_unverified",
                "lead_reviewer_confirmed_decision": "",
                "lead_reviewer_confirmed_family": "",
                "lead_reviewer_reason_or_override": "",
                "lead_reviewer_confirmed_at": "",
            }
        )
    packet = pd.DataFrame(packet_rows)
    packet = packet[
        [
            "assessment_record_id",
            "review_record_id",
            "title",
            "year",
            "identification_route",
            "ai_recommended_decision",
            "ai_confidence",
            "ai_reason_zh",
            "proposed_primary_structural_family",
            "scope_risk_flag",
            "lead_reviewer_confirmed_decision",
            "lead_reviewer_confirmed_family",
            "lead_reviewer_reason_or_override",
            "evidence_location",
            "evidence_basis_zh",
            "model_contribution_assessment_zh",
            "proposed_cross_cutting_tags",
            "effect_if_confirmed",
            "authors",
            "venue",
            "doi",
            "full_text_access_mode",
            "markdown_path",
            "formal_status_before_packet",
            "ai_evidence_source",
            "ai_review_status",
            "lead_reviewer_confirmed_at",
        ]
    ]
    packet.to_csv(PACKET, index=False, encoding="utf-8-sig")

    summary = (
        packet.groupby("ai_recommended_decision", dropna=False)
        .size()
        .rename("records")
        .reset_index()
    )
    summary["interpretation"] = summary["ai_recommended_decision"].map(
        {
            "include_core_A_original_method": "AI recommends consideration for primary model synthesis; lead confirmation required.",
            "include_core_B_method_evidence": "AI recommends methodological supporting evidence only.",
            "structured_secondary": "AI recommends structured descriptive support only.",
            "contextual_background": "AI recommends history/citation-chasing retention only.",
            "exclude_application_only": "AI recommends exclusion because BPR/VDF is used within another application objective.",
            "exclude_out_of_scope": "AI recommends exclusion outside assignment-compatible VDF model development.",
        }
    )
    summary["decision_status"] = "ai_recommendation_unverified_not_prisma_count"
    summary.to_csv(SUMMARY, index=False, encoding="utf-8-sig")

    after = {str(path.relative_to(ROOT)): sha256(path) for path in source_paths}
    unchanged = before == after
    now = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    validation = f"""# AI-Assisted Pending Added-Study Adjudication Packet Validation

- Generated at: `{now}`
- Scope: the `14` distinct local Markdown studies not yet assigned a formal evidence layer in the merged full-text register.
- Status: `{"PASS_RECOMMENDATIONS_PENDING_LEAD_REVIEWER" if unchanged else "FAIL_SOURCE_CHANGED"}`
- Boundary: this packet stores AI-assisted full-text recommendations only; it does **not** alter formal PRISMA decisions or produce a final Core A number.

## Checks

| Check | Result |
| --- | --- |
| Added distinct pending Markdown studies expected | 14 |
| Recommendation rows written | {len(packet)} |
| Unique `review_record_id` values | {packet["review_record_id"].nunique()} |
| Blank lead-reviewer decision cells retained | {"PASS" if (packet["lead_reviewer_confirmed_decision"] == "").all() else "FAIL"} |
| Formal source registers unchanged | {"PASS" if unchanged else "FAIL"} |
| AI-recommended possible Core A additions | {int((packet["ai_recommended_decision"] == "include_core_A_original_method").sum())} (unverified) |

## Recommendation Summary

| AI recommended layer | Records | Status |
| --- | ---: | --- |
"""
    for _, row in summary.iterrows():
        validation += f"| `{row['ai_recommended_decision']}` | {row['records']} | unverified pending lead reviewer |\n"
    validation += "\n## Source Checksums\n\n"
    for path, digest in before.items():
        validation += f"- `{path}`: `{digest}` (unchanged: `{'yes' if after[path] == digest else 'no'}`)\n"
    VALIDATION.write_text(validation, encoding="utf-8")

    memo = """# 新增 14 篇 Markdown 研究的 AI 辅助全文判定备忘录

## 使用边界

本备忘录依据本地 Markdown 全文定位方法贡献，只为 lead reviewer
提供快速确认依据。以下判断均为 `ai_full_text_recommendation_unverified`，
不会自动进入正式 PRISMA 计数或改变最终 Core A。

## 推荐概览

| 建议层级 | 数量 | 处理含义 |
| --- | ---: | --- |
| `include_core_A_original_method` | 3 | 可能新增进入主模型演变 synthesis，须确认函数/机制证据 |
| `include_core_B_method_evidence` | 2 | 支持函数比较、HCM/容量/标定讨论，不构成新模型主线 |
| `structured_secondary` | 1 | 支持环境、数据和评价矩阵 |
| `contextual_background` | 2 | 用于历史定位与 citation chasing |
| `exclude_application_only` | 5 | BPR/VDF 是应用模型组件，非新函数主贡献 |
| `exclude_out_of_scope` | 1 | 一般 travel-time prediction，不属于 VDF 方法演变 |

## 建议加入 Core A 的三个新增候选

| Record ID | 研究 | 判定依据 | 建议结构族 |
| --- | --- | --- | --- |
| `EXTBPR0003` | Akcelik (1991), Davidson function/time-dependent alternative | 明确提出新的稳态与时变 travel-time function 以解决 Davidson 的概念与标定问题。 | `alternative_static_analytic_vdf` |
| `EXTBPR0006` | Probabilistic-dynamic generalised impedance (2026) | 将拥堵概率与放大因子嵌入 BPR/link impedance，并用于 SUE assignment。 | `stochastic_reliability_uncertainty_embedded_function` |
| `EXTBPR0007` | Instantaneous queuing traffic assignment (2025) | 提出以时段内需求波动和容量超限形成瞬时排队延误的 assignment framework。 | `capacity_queue_or_oversaturation_based_function` |

## 需要重点人工复核的边界

- `BPRVDFV2000266` 含有 modified BPR 和 hypercongestion queue，但正文说明密度式
  BPR 参照既有研究，主贡献为风险态度异质性和方式选择；当前建议
  `exclude_application_only`。只有确认其提出了原创、可用于交通分配的函数结构时，
  才应提升。
- `EXTBPR0004` 对 HCM-compatible delay relations 和 BPR 参数/容量处理提供较强
  方法证据，当前建议 `include_core_B_method_evidence`。如 lead reviewer 认定其
  给出了独立、可复用的新函数结构，可进一步审议 Core A。
- `BPRVDFV2000432` 在社区开放评价中组合了 BPR 与行人/非机动车容量因素；
  当前证据指向情景应用，不足以作为通用 VDF 演变研究。

## 下一步填写

请在配套 Excel 表中填写 `lead_reviewer_confirmed_decision`、
`lead_reviewer_confirmed_family` 和必要的 override reason。确认后才可把新增
Core A 合并到 extraction matrix 并更新最终 PRISMA flow。
"""
    MEMO.write_text(memo, encoding="utf-8")
    print(f"packet_rows={len(packet)}")
    print(f"recommended_core_A={(packet['ai_recommended_decision'] == 'include_core_A_original_method').sum()}")
    print(f"packet={PACKET}")
    print(f"validation={VALIDATION}")


if __name__ == "__main__":
    main()
