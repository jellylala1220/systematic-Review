#!/usr/bin/env python3
"""Build an AI-assisted full-text extraction packet for ten evolution studies.

The packet is an auditable recommendation worksheet for lead-reviewer
confirmation. It does not amend the formal Core A matrix or any PRISMA count.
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
PACKET = EXTRACTED / "ai_assisted_core_A_extraction_batch01_model_evolution_prisma_v2.csv"
SUMMARY = TABLES / "ai_assisted_core_A_extraction_batch01_recommendation_summary_prisma_v2.csv"
VALIDATION = LOGS / "ai_assisted_core_A_extraction_batch01_validation_prisma_v2.md"
MEMO = DRAFTS / "core_A_extraction_batch01_ai_memo_zh.md"

ALLOWED = {
    "include_core_A_original_method",
    "include_core_B_method_evidence",
    "structured_secondary",
    "contextual_background",
    "exclude_application_only",
    "exclude_out_of_scope",
    "maybe_full_text_required",
}

ORDER = [
    "BPRVDFV2001096",
    "BPRVDFV2000680",
    "BPRVDFV2000826",
    "BPRVDFV2001016",
    "BPRVDFV2000479",
    "BPRVDFV2000545",
    "BPRVDFV2001043",
    "BPRVDFV2001230",
    "BPRVDFV2000239",
    "BPRVDFV2000427",
]

ANNOTATIONS: dict[str, dict[str, str]] = {
    "BPRVDFV2001096": {
        "ai_recommended_evidence_layer_after_full_text_read": "exclude_out_of_scope",
        "ai_confidence": "high",
        "ai_reason_zh": "函数以交通信号协调中的车辆平均延误与绿灯偏移为对象，不是面向交通量-容量关系或交通分配的 BPR/VDF/道路阻抗模型。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "signal_coordination; interrupted_flow_context",
        "function_or_mechanism_summary_zh": "建立信号协调优化所需的 average delay-versus-offset link performance expression。",
        "baseline_comparator": "signal timing coordination formulation",
        "changed_structure_or_variables_zh": "以 offset/到达时刻和信号设置决定延误，而非以 V/C 或容量拥堵函数表示路段阻抗。",
        "calibration_or_estimation_procedure": "mixed-integer linear programming formulation for signal settings",
        "road_environment_and_traffic_regime": "signalised urban arterial network; interrupted flow",
        "data_source_and_application_setting": "signal coordination optimisation example",
        "evaluation_metrics_and_validation_strategy": "network signal-setting optimisation outcome",
        "transferability_or_uncertainty_evidence": "",
        "reported_or_inferred_limitation": "LPF 术语与本综述的 assignment-compatible VDF 含义发生碰撞。",
        "implication_for_next_generation_bpr_vdf": "可提示交叉口延误的重要性，但不应作为 BPR/VDF 新模型演变证据。",
        "evidence_location": "L46-L63; L83; L228-L230; L293-L326; L664",
        "scope_risk_flag": "link_performance_term_collision_signal_control",
    },
    "BPRVDFV2000680": {
        "ai_recommended_evidence_layer_after_full_text_read": "include_core_B_method_evidence",
        "ai_confidence": "medium",
        "ai_reason_zh": "论文说明并测试 modified Davidson function 在 equilibrium assignment 中的使用；被采用的连续修正形式归因于 Akcelik，而非本文原创函数。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "alternative_vdf_application; oversaturation_treatment; equilibrium_assignment",
        "function_or_mechanism_summary_zh": "使用具有临界流量与超饱和参数的连续 modified Davidson 表达，避免原函数容量处的发散问题。",
        "baseline_comparator": "original Davidson function; equilibrium assignment practice",
        "changed_structure_or_variables_zh": "采用 Akcelik 建议的 finite travel-time extension 和 oversaturation parameter。",
        "calibration_or_estimation_procedure": "network application and parameter estimation on two networks",
        "road_environment_and_traffic_regime": "road networks under equilibrium assignment; capacity/oversaturation boundary",
        "data_source_and_application_setting": "two assignment-network applications",
        "evaluation_metrics_and_validation_strategy": "comparison of equilibrium assignment outcomes",
        "transferability_or_uncertainty_evidence": "supports operational applicability of modified Davidson form",
        "reported_or_inferred_limitation": "原创模型归属需与 Akcelik 原始来源区分。",
        "implication_for_next_generation_bpr_vdf": "说明超饱和处理必须避免容量附近的不可用或发散行程时间。",
        "evidence_location": "L12; L83-L111; L176-L226; L487-L499",
        "scope_risk_flag": "originality_attributed_to_prior_Akcelik_modification",
    },
    "BPRVDFV2000826": {
        "ai_recommended_evidence_layer_after_full_text_read": "include_core_A_original_method",
        "ai_confidence": "medium",
        "ai_reason_zh": "论文提出以 HPMS 与 HCM 关系开发逐路段 highway performance functions 的可复用方法，并明确给出旅行时间/速度与 V/C、车型和道路条件的函数形式。",
        "proposed_primary_structural_family": "flow_speed_density_or_fd_derived_function",
        "proposed_cross_cutting_tags": "facility_specific_calibration; HGV_truck_multiclass_adjustment; capacity_VOC_treatment; HCM_based",
        "function_or_mechanism_summary_zh": "将旅行时间或速度表为 V/P/C/N/R/H/L/T 的函数，以 PCE 化 V/C 形成逐路段 LPF，并在超容量时引入 penalty function。",
        "baseline_comparator": "1965 and 1985 Highway Capacity Manual speed-flow relationships; global-network calibrated functions",
        "changed_structure_or_variables_zh": "以交通组成、地形、车道数、设计速度和时段定义 section-specific performance relationship，并考虑大型组合车辆的 PCE 修改。",
        "calibration_or_estimation_procedure": "HPMS data verification and HCM-derived mathematical approximation by section",
        "road_environment_and_traffic_regime": "US Interstate highways; uninterrupted flow; passenger cars and trucks",
        "data_source_and_application_setting": "HPMS records and HCM speed-flow relations; national designated truck network",
        "evaluation_metrics_and_validation_strategy": "section characterisation; plausibility against HCM-derived relationships",
        "transferability_or_uncertainty_evidence": "section-specific approach contrasted with one global network function",
        "reported_or_inferred_limitation": "关系以 HCM 为基础且超容量 penalty 尚需进一步论证；原创性边界需由 lead reviewer 确认。",
        "implication_for_next_generation_bpr_vdf": "支持将车型构成与设施属性显式纳入可用于分配的路段函数。",
        "evidence_location": "L15-L21; L247-L322; L324-L350",
        "scope_risk_flag": "hcm_derived_function_core_A_boundary_review",
    },
    "BPRVDFV2001016": {
        "ai_recommended_evidence_layer_after_full_text_read": "include_core_A_original_method",
        "ai_confidence": "high",
        "ai_reason_zh": "论文为城市快速路提出包含轿车和卡车非对称作用的 link performance functions，在 BPR 形式内实质改变交通组成表达。",
        "proposed_primary_structural_family": "bpr_power_family",
        "proposed_cross_cutting_tags": "HGV_truck_multiclass_adjustment; facility_specific_calibration; capacity_VOC_treatment",
        "function_or_mechanism_summary_zh": "在基本 BPR 结构中分别表示 car 与 truck volumes，避免预先固定 PCE 比例以估计非对称拥堵作用。",
        "baseline_comparator": "single-class BPR-type link performance function; fixed PCE treatment",
        "changed_structure_or_variables_zh": "独立 car/truck volume components and asymmetric interaction parameters。",
        "calibration_or_estimation_procedure": "empirical calibration of monotone differentiable LPFs",
        "road_environment_and_traffic_regime": "urban freeways; multiclass traffic",
        "data_source_and_application_setting": "11 urban freeway facilities in four metropolitan areas",
        "evaluation_metrics_and_validation_strategy": "parameter significance and comparison of vehicle-class effects",
        "transferability_or_uncertainty_evidence": "facility evidence across several metropolitan areas",
        "reported_or_inferred_limitation": "作者将工作定位为刻画车辆类相互作用的第一步。",
        "implication_for_next_generation_bpr_vdf": "车型异质性不能只以固定 PCE 换算，应允许拥堵状态下的非对称影响。",
        "evidence_location": "L7-L19; L30-L34; L60-L66; L127-L148; L283",
        "scope_risk_flag": "",
    },
    "BPRVDFV2000479": {
        "ai_recommended_evidence_layer_after_full_text_read": "include_core_A_original_method",
        "ai_confidence": "high",
        "ai_reason_zh": "论文明确由 BPR 缺陷出发定义新的 conical volume-delay function 类，并给出函数性质、参数兼容性与分配运行证据。",
        "proposed_primary_structural_family": "alternative_static_analytic_vdf",
        "proposed_cross_cutting_tags": "capacity_VOC_treatment; convergence; transferability",
        "function_or_mechanism_summary_zh": "以双曲圆锥截面构造 VDF，使容量附近与低流量范围保持良好数学性质，同时保持 BPR 的 capacity 和 steepness 参数解释。",
        "baseline_comparator": "BPR volume-delay function",
        "changed_structure_or_variables_zh": "以 conical congestion function 替代 BPR power form。",
        "calibration_or_estimation_procedure": "analytical property derivation and software implementation comparison",
        "road_environment_and_traffic_regime": "static equilibrium road assignment; under and above capacity behaviour",
        "data_source_and_application_setting": "Basel transportation study application reported",
        "evaluation_metrics_and_validation_strategy": "mathematical conditions, computational execution time, convergence in assignment",
        "transferability_or_uncertainty_evidence": "states BPR parameters can generally transfer to corresponding conical form",
        "reported_or_inferred_limitation": "direct statistical estimation from observed speeds and volumes remains future work。",
        "implication_for_next_generation_bpr_vdf": "函数结构设计应同时满足可解释参数、单调性、数值收敛和过容量行为。",
        "evidence_location": "L45-L57; L100-L128; L199-L218",
        "scope_risk_flag": "",
    },
    "BPRVDFV2000545": {
        "ai_recommended_evidence_layer_after_full_text_read": "include_core_A_original_method",
        "ai_confidence": "high",
        "ai_reason_zh": "论文明确修改传统 BPR 函数以纳入卡车比例，并为高速公路和城市主干道开发新的 speed-flow functions。",
        "proposed_primary_structural_family": "bpr_power_family",
        "proposed_cross_cutting_tags": "HGV_truck_multiclass_adjustment; facility_specific_calibration; signal_intersection_interrupted_flow",
        "function_or_mechanism_summary_zh": "在 BPR 型速度-流量表达中增加卡车比例函数项，以反映卡车份额随流量上升导致的额外速度下降。",
        "baseline_comparator": "standard BPR speed-flow relationship; passenger-car-equivalent practice",
        "changed_structure_or_variables_zh": "adds truck proportion term f(T) and facility-specific coefficients for freeways and urban arterials",
        "calibration_or_estimation_procedure": "CORSIM simulation followed by functional-form fitting and regression",
        "road_environment_and_traffic_regime": "freeways and signalised urban arterials; mixed heavy-truck traffic",
        "data_source_and_application_setting": "locally calibrated CORSIM scenarios in Tampa Bay planning context",
        "evaluation_metrics_and_validation_strategy": "goodness of fit including R-squared for simulated speed-flow observations",
        "transferability_or_uncertainty_evidence": "developed for planning-model implementation across facility categories",
        "reported_or_inferred_limitation": "基于仿真而非直接现场流量-速度验证。",
        "implication_for_next_generation_bpr_vdf": "重型车辆比例应作为结构性变量而非静态容量换算因子。",
        "evidence_location": "L5; L26-L38; L67-L103; L147-L176; L307-L311",
        "scope_risk_flag": "",
    },
    "BPRVDFV2001043": {
        "ai_recommended_evidence_layer_after_full_text_read": "include_core_A_original_method",
        "ai_confidence": "high",
        "ai_reason_zh": "论文提出 Generalized BPR (GBPR) link travel time function，将降雨对自由流时间和容量的缩放以及供需不确定性嵌入道路分配框架。",
        "proposed_primary_structural_family": "stochastic_reliability_uncertainty_embedded_function",
        "proposed_cross_cutting_tags": "weather_road_condition_adjustment; stochasticity_reliability_uncertainty; capacity_VOC_treatment; SUE_assignment",
        "function_or_mechanism_summary_zh": "GBPR 以降雨强度函数分别缩放自由流时间与容量；无雨时回到 conventional BPR，并在 RSUE 中传播旅行时间不确定性。",
        "baseline_comparator": "conventional BPR function",
        "changed_structure_or_variables_zh": "rainfall intensity, free-flow travel-time scaling, capacity scaling, stochastic supply and demand",
        "calibration_or_estimation_procedure": "theoretical formulation with numerical sensitivity examples",
        "road_environment_and_traffic_regime": "road network under adverse rainfall and uncertain demand/supply",
        "data_source_and_application_setting": "illustrative network and Sioux Falls numerical example",
        "evaluation_metrics_and_validation_strategy": "sensitivity of effective travel time/path choice; algorithm convergence",
        "transferability_or_uncertainty_evidence": "explicit reliability and weather-forecast representation",
        "reported_or_inferred_limitation": "GBPR 与随机需求假设需要观测数据标定和验证。",
        "implication_for_next_generation_bpr_vdf": "环境冲击应作用于可解释的自由流与容量机制，并显式传播可靠性。",
        "evidence_location": "L24-L28; L97-L111; L243-L259; L504-L555; L656-L670",
        "scope_risk_flag": "",
    },
    "BPRVDFV2001230": {
        "ai_recommended_evidence_layer_after_full_text_read": "include_core_A_original_method",
        "ai_confidence": "medium",
        "ai_reason_zh": "STAQ 并非新的显式 VDF，而是面向静态交通分配提出以基本图、容量约束、排队和溢出计算 link travel times 的替代路段性能框架。",
        "proposed_primary_structural_family": "capacity_queue_or_oversaturation_based_function",
        "proposed_cross_cutting_tags": "queue_spillback_oversaturation; fundamental_diagram; dynamic_adaptive_representation; capacity_VOC_treatment",
        "function_or_mechanism_summary_zh": "从 link transmission model 构造静态特例，使用 squeezing 与 queuing phases 隐式生成路段行程时间，替代 BPR 型可分离函数。",
        "baseline_comparator": "Beckmann/BPR static assignment; capacity-constrained and quasi-dynamic assignment models",
        "changed_structure_or_variables_zh": "explicit link capacity, stationary demand, queues, shockwaves, spillback and fundamental diagram-based propagation",
        "calibration_or_estimation_procedure": "algorithmic formulation and prototype application",
        "road_environment_and_traffic_regime": "congested regional and urban road networks; bottlenecks and spillback",
        "data_source_and_application_setting": "hypothetical test networks and Amsterdam network prototype",
        "evaluation_metrics_and_validation_strategy": "flow/speed behaviour, event handling and computational-complexity illustration",
        "transferability_or_uncertainty_evidence": "designed for strategic planning networks but equilibrium-loop application remains pending",
        "reported_or_inferred_limitation": "不是显式函数；原型尚未在真实 route-choice equilibrium 中验证，交叉口延误尚未加入。",
        "implication_for_next_generation_bpr_vdf": "严重拥堵环境需要超越可分离 BPR，表示上游排队、溢出与基本图约束。",
        "evidence_location": "L14-L26; L96-L160; L180-L182; L197-L209; L612-L720; L742-L748; L879-L900",
        "scope_risk_flag": "framework_not_explicit_vdf_requires_scope_confirmation",
    },
    "BPRVDFV2000239": {
        "ai_recommended_evidence_layer_after_full_text_read": "include_core_A_original_method",
        "ai_confidence": "medium",
        "ai_reason_zh": "论文明确将 BPR 中的流量比替换为基于交通密度的阻抗表达，并按道路等级标定参数，属于结构修改但需核对其与早期文献的原创关系。",
        "proposed_primary_structural_family": "flow_speed_density_or_fd_derived_function",
        "proposed_cross_cutting_tags": "parameter_recalibration; density_based_representation; road_class_facility_specific_calibration",
        "function_or_mechanism_summary_zh": "以 k/kj 替换 BPR 中 q/c，通过速度-密度关系构造仍保持单调增加的 road resistance function。",
        "baseline_comparator": "standard BPR link performance function",
        "changed_structure_or_variables_zh": "replaces flow-to-capacity term with traffic-density-to-jam-density term",
        "calibration_or_estimation_procedure": "least-squares parameter calibration by highway class",
        "road_environment_and_traffic_regime": "Chinese freeways and classified highways; congested road resistance",
        "data_source_and_application_setting": "road-class parameter fitting",
        "evaluation_metrics_and_validation_strategy": "fit assessment by highway class",
        "transferability_or_uncertainty_evidence": "argues parameters require localisation beyond US recommended values",
        "reported_or_inferred_limitation": "第四等级道路受非机动车影响拟合不佳；可能基于更早的中国研究。",
        "implication_for_next_generation_bpr_vdf": "拥堵分支中密度信息可改善仅依赖流量的阻抗表达，但需明确道路类型适用性。",
        "evidence_location": "L13; L59-L76; L184-L206; L245-L268",
        "scope_risk_flag": "potential_prior_local_source_originality_check",
    },
    "BPRVDFV2000427": {
        "ai_recommended_evidence_layer_after_full_text_read": "include_core_B_method_evidence",
        "ai_confidence": "high",
        "ai_reason_zh": "核心贡献是用测得的速度与流量推导交通密度来估计 macroscopic VDF；论文标定现有 BPR 并指出未来才可能发展新数学形式。",
        "proposed_primary_structural_family": "",
        "proposed_cross_cutting_tags": "density_based_estimation; parameter_recalibration; empirical_speed_flow_data; oversaturation_evidence",
        "function_or_mechanism_summary_zh": "用密度替代仅依赖 flow observations 的标定过程，使容量以上的状态可用于既有 VDF 参数估计。",
        "baseline_comparator": "flow-based estimation of BPR-type macroscopic VDF",
        "changed_structure_or_variables_zh": "estimation data representation changes to density; not a confirmed new VDF structure",
        "calibration_or_estimation_procedure": "BPR estimation from measured speeds and flows transformed into density",
        "road_environment_and_traffic_regime": "urban/macroscopic road-network congestion including above-capacity states",
        "data_source_and_application_setting": "measured speed and flow observations",
        "evaluation_metrics_and_validation_strategy": "estimation quality and ability to represent congested observations",
        "transferability_or_uncertainty_evidence": "method supports empirical estimation where flow alone is non-monotone",
        "reported_or_inferred_limitation": "提出的是估计方法而非本文已定义的新函数形式。",
        "implication_for_next_generation_bpr_vdf": "未来新 VDF 的标定数据应包含密度或可辨识的拥堵分支信息。",
        "evidence_location": "L26-L44; L62-L88; L215-L217",
        "scope_risk_flag": "new_estimation_method_not_new_function_structure",
    },
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    for directory in (EXTRACTED, TABLES, LOGS, DRAFTS):
        directory.mkdir(parents=True, exist_ok=True)

    sources = (CORE_A_MATRIX, MERGED_REGISTER)
    checksums_before = {str(path.relative_to(ROOT)): sha256(path) for path in sources}
    matrix = pd.read_csv(CORE_A_MATRIX, keep_default_na=False)
    selected = matrix[matrix["review_record_id"].isin(ORDER)].copy()
    if len(selected) != len(ORDER) or not selected["review_record_id"].is_unique:
        raise ValueError("Expected ten unique batch-01 studies in the current Core A working matrix.")
    if set(selected["review_record_id"]) != set(ANNOTATIONS):
        raise ValueError("Annotation coverage does not match selected batch-01 study IDs.")
    if not all(Path(path).exists() for path in selected["local_markdown_path"]):
        raise ValueError("Every batch-01 study must have an existing local Markdown full text.")

    selected["batch_order"] = selected["review_record_id"].map({record_id: index + 1 for index, record_id in enumerate(ORDER)})
    selected = selected.sort_values("batch_order")
    rows: list[dict[str, str | int]] = []
    for _, record in selected.iterrows():
        annotation = ANNOTATIONS[record["review_record_id"]]
        decision = annotation["ai_recommended_evidence_layer_after_full_text_read"]
        if decision not in ALLOWED:
            raise ValueError(f"Unapproved recommendation: {decision}")
        rows.append(
            {
                "batch_order": record["batch_order"],
                "assessment_record_id": record["assessment_record_id"],
                "review_record_id": record["review_record_id"],
                "title": record["title"],
                "year": record["year"],
                "current_working_evidence_layer": record["protocol_adjudicated_evidence_layer"],
                **annotation,
                "authors": record["authors"],
                "venue": record["venue"],
                "doi": record["doi"],
                "full_text_access_mode": record["full_text_access_mode"],
                "local_markdown_path": record["local_markdown_path"],
                "ai_evidence_source": "local_full_text_markdown_read_for_model_evolution_extraction",
                "ai_review_status": "ai_full_text_extraction_recommendation_unverified",
                "lead_reviewer_confirmed_evidence_layer": "",
                "lead_reviewer_confirmed_primary_structural_family": "",
                "lead_reviewer_confirmed_cross_cutting_tags": "",
                "lead_reviewer_confirmed_function_or_mechanism_summary": "",
                "lead_reviewer_reason_or_override": "",
                "lead_reviewer_confirmed_at": "",
            }
        )
    packet = pd.DataFrame(rows)
    review_columns = [
        "batch_order",
        "assessment_record_id",
        "review_record_id",
        "title",
        "year",
        "current_working_evidence_layer",
        "ai_recommended_evidence_layer_after_full_text_read",
        "ai_confidence",
        "ai_reason_zh",
        "lead_reviewer_confirmed_evidence_layer",
        "lead_reviewer_confirmed_primary_structural_family",
        "lead_reviewer_confirmed_cross_cutting_tags",
        "lead_reviewer_confirmed_function_or_mechanism_summary",
        "lead_reviewer_reason_or_override",
        "lead_reviewer_confirmed_at",
    ]
    packet = packet[review_columns + [column for column in packet.columns if column not in review_columns]]
    packet.to_csv(PACKET, index=False, encoding="utf-8-sig")

    summary = (
        packet.groupby("ai_recommended_evidence_layer_after_full_text_read", dropna=False)
        .size()
        .reset_index(name="records")
        .sort_values(["records", "ai_recommended_evidence_layer_after_full_text_read"], ascending=[False, True])
    )
    summary["interpretation"] = "AI full-text recommendation only; lead-reviewer confirmation required"
    summary.to_csv(SUMMARY, index=False, encoding="utf-8-sig")

    checksums_after = {str(path.relative_to(ROOT)): sha256(path) for path in sources}
    if checksums_before != checksums_after:
        raise RuntimeError("Source evidence registers changed during recommendation-packet generation.")
    if packet.filter(regex=r"^lead_reviewer_").replace("", pd.NA).notna().any().any():
        raise RuntimeError("Lead-reviewer confirmation columns must remain blank.")

    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    count_text = "\n".join(
        f"- `{row.ai_recommended_evidence_layer_after_full_text_read}`: {row.records}"
        for row in summary.itertuples(index=False)
    )
    VALIDATION.write_text(
        "# AI-assisted Core A Extraction Batch 01 Validation\n\n"
        f"- Generated: `{timestamp}`\n"
        "- Purpose: prepare model-evolution extraction evidence for lead-reviewer confirmation.\n"
        f"- Packet rows: `{len(packet)}`; unique record IDs: `{packet['review_record_id'].nunique()}`.\n"
        "- Input scope: ten local Markdown reports already present in the current working Core A matrix.\n"
        "- Status: `ai_full_text_extraction_recommendation_unverified`; no formal eligibility decision changed.\n"
        "- Lead-reviewer confirmation fields: blank by construction.\n"
        "- Formal source CSV checksums: unchanged during generation.\n\n"
        "## Recommendation Distribution\n\n"
        f"{count_text}\n\n"
        "## Boundary Notes\n\n"
        "- A recommendation to downgrade a current working Core A item does not alter PRISMA counts until confirmed by the lead reviewer.\n"
        "- A framework that computes assignment-compatible link travel times without an explicit VDF equation is flagged for scope confirmation.\n"
        "- This artifact must not be cited as final included evidence before lead-reviewer verification.\n",
        encoding="utf-8",
    )
    memo_rows = "\n".join(
        "| {review_record_id} | {year} | `{decision}` | {family} | {risk} |".format(
            review_record_id=row["review_record_id"],
            year=row["year"],
            decision=row["ai_recommended_evidence_layer_after_full_text_read"],
            family=row["proposed_primary_structural_family"] or "-",
            risk=row["scope_risk_flag"] or "-",
        )
        for _, row in packet.iterrows()
    )
    MEMO.write_text(
        "# Core A 模型演变提取 Batch 01：AI 辅助复核备忘\n\n"
        "本表覆盖十篇本地 Markdown 全文。它用于确定分类章节应建立在哪些真正的模型结构证据上，"
        "不是 lead reviewer 的最终纳入或降级决定。\n\n"
        "## 初步边界发现\n\n"
        "- `Conical volume-delay functions`、truck-adjusted BPR 和 weather-sensitive GBPR 提供了明确的新函数结构证据。\n"
        "- `STAQ` 提供的是替代传统可分离 VDF 的排队/溢出路段性能框架；是否纳入 Core A 取决于你对“新模型框架”的边界确认。\n"
        "- Davidson 应用论文与 density-based estimation 论文更适合作为 Core B 方法证据，除非你确认其含有本文尚未定位的原创函数。\n"
        "- 信号配时论文中的 `link performance function` 属于术语碰撞，当前不支持 BPR/VDF 新模型叙事。\n\n"
        "## 待确认记录\n\n"
        "| ID | Year | AI 建议证据层 | 建议结构家族 | 主要审计风险 |\n"
        "| --- | ---: | --- | --- | --- |\n"
        f"{memo_rows}\n\n"
        "请在工作簿的 `lead_reviewer_confirmed_*` 列确认或覆盖建议；确认前正文结果章节不采用这些数量。\n",
        encoding="utf-8",
    )
    print(f"packet={PACKET};rows={len(packet)}")
    print(f"summary={SUMMARY}")
    print(f"validation={VALIDATION}")
    print(f"memo={MEMO}")


if __name__ == "__main__":
    main()
