#!/usr/bin/env python3
"""Build unverified AI-assisted extraction recommendations for batch 05.

The batch targets uncertainty, adverse-weather, oversaturation and adopted
function studies in the local Core A working set. No formal eligibility
decision or PRISMA count is changed.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
EXTRACTED = ROOT / "data" / "extracted" / "prisma_v2"
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"
DRAFTS = ROOT / "outputs" / "drafts" / "transport_reviews"
CORE_A_MATRIX = EXTRACTED / "validated_core_A_extraction_matrix_prisma_v2.csv"
MERGED_REGISTER = EXTRACTED / "merged_full_text_assessment_register_prisma_v2.csv"
PACKET = EXTRACTED / "ai_assisted_core_A_extraction_batch05_model_evolution_prisma_v2.csv"
SUMMARY = TABLES / "ai_assisted_core_A_extraction_batch05_recommendation_summary_prisma_v2.csv"
VALIDATION = LOGS / "ai_assisted_core_A_extraction_batch05_validation_prisma_v2.md"
MEMO = DRAFTS / "core_A_extraction_batch05_ai_memo_zh.md"
ALLOWED = {
    "include_core_A_original_method", "include_core_B_method_evidence",
    "structured_secondary", "contextual_background",
    "exclude_application_only", "exclude_out_of_scope", "maybe_full_text_required",
}
ORDER = [
    "BPRVDFV2000482", "BPRVDFV2001046", "BPRVDFV2000228", "BPRVDFV2000060",
    "BPRVDFV2000551", "BPRVDFV2000127", "BPRVDFV2000370", "SUPP010236",
    "BPRVDFV2000571", "BPRVDFV2000448",
]


def item(decision, confidence, reason, family, tags, mechanism, baseline, changes,
         estimation, environment, data, metrics, transfer, limitation, implication,
         anchors, risk=""):
    return {
        "ai_recommended_evidence_layer_after_full_text_read": decision,
        "ai_confidence": confidence,
        "ai_reason_zh": reason,
        "proposed_primary_structural_family": family,
        "proposed_cross_cutting_tags": tags,
        "function_or_mechanism_summary_zh": mechanism,
        "baseline_comparator": baseline,
        "changed_structure_or_variables_zh": changes,
        "calibration_or_estimation_procedure": estimation,
        "road_environment_and_traffic_regime": environment,
        "data_source_and_application_setting": data,
        "evaluation_metrics_and_validation_strategy": metrics,
        "transferability_or_uncertainty_evidence": transfer,
        "reported_or_inferred_limitation": limitation,
        "implication_for_next_generation_bpr_vdf": implication,
        "evidence_location": anchors,
        "scope_risk_flag": risk,
    }


ANNOTATIONS = {
    "BPRVDFV2000482": item(
        "include_core_B_method_evidence", "high",
        "文章研究随机均衡算法及日际流量变动的期望成本；虽在超容量段测试 modified BPR，但其函数仅为模型敏感性处理，并非中心新 VDF。",
        "", "stochasticity_reliability_uncertainty; capacity_VOC_treatment; assignment_validation",
        "在 GSUE(2)/stochastic-process 比较中，对 BPR 超容量段改为确定性排队线性延伸以避免不合理极端成本。",
        "fourth-order BPR link cost functions", "linear overcapacity extension used to test stochastic equilibrium behaviour",
        "heuristic GSUE and stochastic-process simulation experiments",
        "realistic test networks under day-to-day stochastic flow variation",
        "Weetwood and Sioux Falls test networks with BPR-type functions",
        "convergence, total cost and flow/cost variance comparison",
        "shows sensitivity of stochastic assignment to overcapacity VDF treatment",
        "研究主旨是随机均衡求解；没有提出作为独立模型族校准验证的新函数。",
        "Core B 可支持超容量行为和随机流量是下一代 VDF 的必要检验条件。",
        "L8-L30; L102-L140; L483-L515", "modified_function_is_sensitivity_device_not_central_model",
    ),
    "BPRVDFV2001046": item(
        "include_core_A_original_method", "high",
        "文章提出 Generalized BPR (GBPR)，用降雨强度缩放自由流时间与通行能力，且无雨时严格退化为经典 BPR。",
        "stochastic_reliability_uncertainty_embedded_function",
        "weather_or_road_condition_adjustment; capacity_VOC_treatment; stochasticity_reliability_uncertainty",
        "降雨强度通过两个单调 scale functions 同时提高自由流时间并降低容量。",
        "conventional BPR function", "rainfall-dependent free-flow-time and capacity scaling functions",
        "theoretical formulation with numerical RSUE illustration",
        "road networks under rain intensity and uncertain demand/supply",
        "hypothetical network scenarios parameterised for rainfall conditions",
        "path choice, OD demand and mean/standard-deviation travel-time scenarios",
        "structure explicitly permits weather-dependent conditions; empirical calibration deferred",
        "缩放函数与需求函数均在示例中假设，缺乏实测雨量-旅行时间标定。",
        "环境响应 VDF 应将天气引发的速度和容量变化写入可标定函数结构。",
        "L228-L250; L268-L315; L362-L407", "",
    ),
    "BPRVDFV2000228": item(
        "include_core_A_original_method", "high",
        "论文提出 Ice and Snowfall Based BPR (ISB-BPR)，通过冰雪强度函数缩放自由流旅行时间和容量，是明确的恶劣天气结构扩展。",
        "stochastic_reliability_uncertainty_embedded_function",
        "weather_or_road_condition_adjustment; capacity_VOC_treatment; stochasticity_reliability_uncertainty",
        "ISB-BPR 令冰雪强度增加自由流时间并降低容量；无冰雪时还原 BPR。",
        "conventional BPR function", "ice/snow intensity scales free-flow time and link capacity",
        "SUE plus Monte Carlo reliability demonstration",
        "road network under ice and snowfall degradation",
        "hypothetical small-network scenarios",
        "link/OD travel-time reliability under snowfall intensities",
        "proposes extension to other adverse weather; no field transfer test",
        "模型仅由假设分布和小型网络展示，尚未现场标定。",
        "天气敏感 VDF 需要与可靠性评价连接，同时用观测数据校验缩放关系。",
        "L12-L16; L31-L63; L134-L195", "",
    ),
    "BPRVDFV2000060": item(
        "include_core_B_method_evidence", "medium",
        "该文再次使用 ISB-BPR 以构建旅行时间和容量综合可靠性指标；创新重点在可靠性框架，不宜与 2009 ISB-BPR 新函数重复计入。",
        "", "weather_or_road_condition_adjustment; stochasticity_reliability_uncertainty; assignment_validation",
        "已提出的 ISB-BPR 被用于 elastic-demand UE 与综合可靠性计算。",
        "ISB-BPR formulation already represented by earlier model proposal",
        "integrated reliability and EDUE framework rather than an independently distinct link function",
        "Monte Carlo numerical test",
        "urban road network under ice and snowfall",
        "small hypothetical network",
        "integrated travel-time/capacity reliability sensitivity",
        "notes future field calibration requirement",
        "与 2009 ISB-BPR 机制和示例高度重叠，可能为后续应用/扩展而不是新函数。",
        "作为 Core B 可支持天气函数在可靠性评价中的用途而不重复计算演变节点。",
        "L16-L18; L52-L62; L84-L126; L223-L227",
        "possible_follow_up_reuse_of_2009_isb_bpr",
    ),
    "BPRVDFV2000551": item(
        "include_core_A_original_method", "medium",
        "文章从调度偏好理论推导可加性的旅行时间可靠性成本，并明确提出在每个 link VDF 中加入可靠性项；属于 uncertainty-aware 阻抗结构建议。",
        "stochastic_reliability_uncertainty_embedded_function",
        "stochasticity_reliability_uncertainty; theoretical_derivation; assignment_compatibility",
        "将均值旅行时间 VDF 扩展为含方差或可加累积量的 generalized link cost，以保持路径可加性。",
        "mean-travel-time volume-delay function",
        "additive travel-time variability/reliability term added to link VDF cost",
        "expected-utility/scheduling-preference derivation",
        "road-network assignment under day-to-day uncertain travel time",
        "theoretical study with data requirements outlined rather than empirical dataset",
        "additivity and theoretical consistency conditions",
        "discusses transfer through reliability coefficients and required behavioural calibration",
        "未提供特定 BPR/VDF 数值标定或网络实证；应确认理论 generalized cost 是否落入主模型范围。",
        "下一代 VDF 可嵌入可靠性，但需保留路径可加性并通过行为和交通数据共同标定。",
        "L3-L21; L50-L54; L509-L541",
        "theoretical_generalized_cost_not_empirically_instantiated_vdf",
    ),
    "BPRVDFV2000127": item(
        "include_core_B_method_evidence", "medium",
        "研究比较既有线性 link performance formulation 与微观仿真重建实测旅行时间的表现，没有提出新的函数结构。",
        "", "dynamic_adaptive_representation; assignment_validation; data_comparison",
        "采用 Friesz 等人的线性 LPF 与 VISSIM，对 Istanbul freeway GPS travel times 进行重建比较。",
        "existing linear dynamic link performance formulation and VISSIM",
        "no novel function; validates reconstruction capability of an existing LPF",
        "field-data reconstruction comparison",
        "Istanbul motorway/freeway corridor",
        "GPS probe travel times and microwave traffic sensor data",
        "distributional and reconstruction performance comparison",
        "one freeway route; useful validation setting only",
        "关注旅行时间重建而非 BPR/VDF 结构研发。",
        "可作为动态 LPF 验证环境证据，不作为模型演变节点。",
        "L23-L31; L45-L51; L88-L168", "uses_existing_link_performance_formulation",
    ),
    "BPRVDFV2000370": item(
        "include_core_A_original_method", "high",
        "论文明确提出新的多类别 link travel time function family：以两个 BPR 函数的拥堵依赖凸组合表示 overtaking 差异和高拥堵收敛。",
        "bpr_power_family",
        "HGV_truck_multiclass_adjustment; asymmetric_interactions; capacity_VOC_treatment; assignment_compatibility",
        "各类别在轻度拥堵时具有不同 BPR 时间，高拥堵时经累积分布权重收敛到共同 BPR 极限。",
        "same link travel-time function for all classes and standard BPR",
        "class-dependent BPR convex combination governed by congestion-dependent CDF weights",
        "theoretical derivation and nonlinear-complementarity assignment illustration",
        "static road assignment with vehicles capable of overtaking",
        "cars/motorcycles example network under congested and uncongested scenarios",
        "mathematical properties and numerical assignment demonstration",
        "calibration using real data is explicitly left for future work",
        "模型具备函数原创性但尚未被现场标定验证。",
        "多类别 VDF 需在低拥堵保留类别差异、在高拥堵满足共同速度/时间边界。",
        "L7-L7; L48-L63; L150-L209", "",
    ),
    "SUPP010236": item(
        "include_core_B_method_evidence", "high",
        "报告提出使用 HCM VDF 和 shockwave 方法估计超饱和需求，但核心产出是需求反推程序而非新的 VDF 形式。",
        "", "capacity_VOC_treatment; queue_spillback_oversaturation; data_driven_hybrid_estimation",
        "利用排队传播与 HCM VDF 从速度数据反推超过容量的 arrival demand。",
        "HCM VDF-based delay equation and shockwave method",
        "demand-estimation procedure under oversaturation; no new standalone link function",
        "VISSIM plus limited field validation",
        "oversaturated signalised arterial corridors",
        "INRIX speeds, video observations and simulated corridor data",
        "MAPE and field error below four percent",
        "limitations for metered upstream flow, segment length and multi-entry corridors",
        "该报告支持超饱和输入识别，却不应被列为新 VDF 发明。",
        "下一代 VDF 的超饱和校准需要真实需求估计方法作为配套证据。",
        "L443-L455; L584-L662", "demand_estimation_not_new_vdf",
    ),
    "BPRVDFV2000571": item(
        "include_core_B_method_evidence", "high",
        "研究将 improved conical VDF 引入动态 gravity model 并分析其性质；正文将函数来源指向既有 2013 文献，因而不是原创 VDF 节点。",
        "", "alternative_static_analytic_vdf; assignment_application; theoretical_validation",
        "已有 improved conical VDF 作为成本函数替换原重力模型成本，用于减少 all-or-nothing 行为。",
        "original gravity-model cost function",
        "adoption and theoretical testing of an externally sourced improved conical function",
        "chaos/fractal and bifurcation analysis",
        "origin-destination dynamic gravity model",
        "theoretical two-origin/two-destination experiments",
        "stability and all-or-nothing mitigation metrics",
        "validates selected mathematical properties, not field transferability",
        "函数引用 Zhou et al. 2013 为来源；应回收原始提出论文而不是将本应用文计为原创。",
        "Core B 可证明 alternative VDF 对模型行为的影响，并提示需要追溯原始来源。",
        "L17-L19; L53-L55; L103-L122; L273-L332",
        "adopts_improved_conical_from_cited_2013_source",
    ),
    "BPRVDFV2000448": item(
        "include_core_B_method_evidence", "high",
        "文章使用 HCM VDF 与 shockwave 方法估计超饱和走廊需求，属于方法验证；且与 supplementary report 内容可能存在传播重叠。",
        "", "capacity_VOC_treatment; queue_spillback_oversaturation; data_driven_hybrid_estimation",
        "以速度/排队时刻和 HCM VDF 反算信号化走廊超饱和 arrival demand。",
        "HCM VDF-based method and shockwave method",
        "estimation/validation method rather than a new road-link VDF expression",
        "simulation and field-data testing",
        "oversaturated signalised corridor",
        "INRIX speed profiles, video counts and VISSIM scenarios",
        "MAPE and field error comparisons",
        "notes segment length and multiple-entry limitations",
        "与 `SUPP010236` 报告的作者、方法和实证描述相近，需以单一研究身份或关联报告处理。",
        "Core B 可支持超饱和需求观测需求，但不能增加 Core A 函数数量。",
        "L98-L162; L208-L279; L313-L344",
        "possible_report_article_overlap_with_supp010236",
    ),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    for directory in (EXTRACTED, TABLES, LOGS, DRAFTS):
        directory.mkdir(parents=True, exist_ok=True)
    sources = (CORE_A_MATRIX, MERGED_REGISTER)
    before = {str(path.relative_to(ROOT)): sha256(path) for path in sources}
    matrix = pd.read_csv(CORE_A_MATRIX, keep_default_na=False)
    selected = matrix[matrix["review_record_id"].isin(ORDER)].copy()
    if len(selected) != len(ORDER) or not selected["review_record_id"].is_unique:
        raise ValueError("Expected ten unique batch-05 studies in the Core A working matrix.")
    if set(selected["review_record_id"]) != set(ANNOTATIONS):
        raise ValueError("Batch-05 annotations do not cover selected report IDs.")
    if not all(Path(path).exists() for path in selected["local_markdown_path"]):
        raise ValueError("Batch-05 requires existing Markdown full text for every record.")
    selected["batch_order"] = selected["review_record_id"].map(
        {record_id: index + 1 for index, record_id in enumerate(ORDER)}
    )
    selected = selected.sort_values("batch_order")
    rows = []
    for _, row in selected.iterrows():
        recommendation = ANNOTATIONS[row["review_record_id"]]
        if recommendation["ai_recommended_evidence_layer_after_full_text_read"] not in ALLOWED:
            raise ValueError("Recommendation uses an unapproved evidence-layer value.")
        rows.append({
            "batch_order": row["batch_order"],
            "assessment_record_id": row["assessment_record_id"],
            "review_record_id": row["review_record_id"],
            "title": row["title"],
            "year": row["year"],
            "current_working_evidence_layer": row["protocol_adjudicated_evidence_layer"],
            **recommendation,
            "authors": row["authors"], "venue": row["venue"], "doi": row["doi"],
            "full_text_access_mode": row["full_text_access_mode"],
            "local_markdown_path": row["local_markdown_path"],
            "ai_evidence_source": "local_full_text_markdown_read_for_model_evolution_extraction",
            "ai_review_status": "ai_full_text_extraction_recommendation_unverified",
            "lead_reviewer_confirmed_evidence_layer": "",
            "lead_reviewer_confirmed_primary_structural_family": "",
            "lead_reviewer_confirmed_cross_cutting_tags": "",
            "lead_reviewer_confirmed_function_or_mechanism_summary": "",
            "lead_reviewer_reason_or_override": "",
            "lead_reviewer_confirmed_at": "",
        })
    packet = pd.DataFrame(rows)
    front = [
        "batch_order", "assessment_record_id", "review_record_id", "title", "year",
        "current_working_evidence_layer", "ai_recommended_evidence_layer_after_full_text_read",
        "ai_confidence", "ai_reason_zh", "lead_reviewer_confirmed_evidence_layer",
        "lead_reviewer_confirmed_primary_structural_family", "lead_reviewer_confirmed_cross_cutting_tags",
        "lead_reviewer_confirmed_function_or_mechanism_summary", "lead_reviewer_reason_or_override",
        "lead_reviewer_confirmed_at",
    ]
    packet = packet[front + [column for column in packet.columns if column not in front]]
    packet.to_csv(PACKET, index=False, encoding="utf-8-sig")
    summary = packet.groupby("ai_recommended_evidence_layer_after_full_text_read").size().reset_index(name="records")
    summary["interpretation"] = "AI full-text recommendation only; lead-reviewer confirmation required"
    summary.to_csv(SUMMARY, index=False, encoding="utf-8-sig")
    after = {str(path.relative_to(ROOT)): sha256(path) for path in sources}
    if before != after:
        raise RuntimeError("Formal evidence source changed during packet generation.")
    if packet.filter(regex=r"^lead_reviewer_").replace("", pd.NA).notna().any().any():
        raise RuntimeError("Lead-reviewer fields must be blank.")
    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    distribution = "\n".join(
        f"- `{row.ai_recommended_evidence_layer_after_full_text_read}`: {row.records}"
        for row in summary.itertuples(index=False)
    )
    VALIDATION.write_text(
        "# AI-assisted Core A Extraction Batch 05 Validation\n\n"
        f"- Generated: `{timestamp}`\n"
        f"- Packet rows: `{len(packet)}`; unique report IDs: `{packet['review_record_id'].nunique()}`.\n"
        "- Purpose: evaluate uncertainty, adverse-weather, oversaturation and adopted-function reports under the strict Core A rule.\n"
        "- Status: `ai_full_text_extraction_recommendation_unverified`; no formal decision or PRISMA count changed.\n"
        "- Lead-reviewer confirmation columns: blank by construction.\n"
        "- Formal evidence source CSV checksums: unchanged during generation.\n\n"
        "## Recommendation Distribution\n\n"
        f"{distribution}\n\n"
        "## Boundary Notes\n\n"
        "- `BPRVDFV2000060` uses the ISB-BPR formulation also represented by the earlier 2009 proposal and is recommended as supporting reliability evidence until originality is confirmed.\n"
        "- `BPRVDFV2000571` cites a 2013 source for its improved conical function; the original source should be pursued through documented citation chasing if it is needed for Core A.\n"
        "- `SUPP010236` and `BPRVDFV2000448` appear to disseminate closely related oversaturation demand-estimation evidence and should be study-linked before synthesis.\n",
        encoding="utf-8",
    )
    table_rows = "\n".join(
        f"| {row.review_record_id} | {row.year} | `{row.ai_recommended_evidence_layer_after_full_text_read}` | "
        f"{row.proposed_primary_structural_family or '-'} | {row.scope_risk_flag or '-'} |"
        for row in packet.itertuples(index=False)
    )
    MEMO.write_text(
        "# Core A 模型演变提取 Batch 05：AI 辅助复核备忘\n\n"
        "本批聚焦随机性、恶劣天气、超饱和输入以及引用既有函数的研究。对文章是否提出新函数，"
        "以正文的函数原创来源为准，而非文章是否使用了 VDF 术语。\n\n"
        "## 初步判断\n\n"
        "- `GBPR`、`ISB-BPR` 与 overtaking 多类别函数给出清楚的新结构。\n"
        "- 理论可靠性项加入 VDF 可能属于 Core A，但需要你确认理论 generalized cost 是否满足主 scope。\n"
        "- 超饱和需求反推与引用既有 conical VDF 的论文应提供支持证据或回溯原始模型来源，不应自动扩大 Core A。\n\n"
        "## 待确认记录\n\n"
        "| ID | Year | AI 建议证据层 | 建议结构家族 | 审计风险 |\n"
        "| --- | ---: | --- | --- | --- |\n"
        f"{table_rows}\n\n"
        "请在 Excel 的 `lead_reviewer_confirmed_*` 列确认；未确认前不更新正式 Core A 或最终 PRISMA 数量。\n",
        encoding="utf-8",
    )
    print(f"packet={PACKET};rows={len(packet)}")
    print(f"summary={SUMMARY}")
    print(f"validation={VALIDATION}")
    print(f"memo={MEMO}")


if __name__ == "__main__":
    main()
