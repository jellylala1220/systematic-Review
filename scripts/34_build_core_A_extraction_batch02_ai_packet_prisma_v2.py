#!/usr/bin/env python3
"""Build AI-assisted extraction recommendations for twelve model-evolution reports.

The output is a review packet only. It leaves the formal extraction matrix and
lead-reviewer full-text decisions unchanged.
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
PACKET = EXTRACTED / "ai_assisted_core_A_extraction_batch02_model_evolution_prisma_v2.csv"
SUMMARY = TABLES / "ai_assisted_core_A_extraction_batch02_recommendation_summary_prisma_v2.csv"
VALIDATION = LOGS / "ai_assisted_core_A_extraction_batch02_validation_prisma_v2.md"
MEMO = DRAFTS / "core_A_extraction_batch02_ai_memo_zh.md"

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
    "BPRVDFV2000214",
    "SUPP000686",
    "SUPP002521",
    "BPRVDFV2000271",
    "BPRVDFV2000430",
    "BPRVDFV2000431",
    "BPRVDFV2000256",
    "BPRVDFV2000120",
    "BPRVDFV2000443",
    "BPRVDFV2000249",
    "BPRVDFV2000257",
    "BPRVDFV2000292",
]


def item(
    decision: str,
    confidence: str,
    reason: str,
    family: str,
    tags: str,
    mechanism: str,
    baseline: str,
    changes: str,
    estimation: str,
    environment: str,
    data: str,
    metrics: str,
    transfer: str,
    limitation: str,
    implication: str,
    anchors: str,
    risk: str = "",
) -> dict[str, str]:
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
    "BPRVDFV2000214": item(
        "include_core_A_original_method", "medium",
        "研究建立以 AADT/C 解释每日重复性排队持续时间的三分段经验模型，并明确把它定位为传统 assignment VDF 的潜在改进。",
        "capacity_queue_or_oversaturation_based_function",
        "peak_period_representation; queue_duration; capacity_VOC_treatment; empirical_calibration",
        "将峰小时 V/C 扩展为 AADT/C，估计整个峰期的 recurrent queuing duration。",
        "traditional peak-hour volume-delay function",
        "response changes from travel time/delay at a peak hour to daily recurring queue duration across three AADT/C regimes",
        "OLS and censored LAD regression with residual analysis",
        "urban freeways and recurring bottlenecks",
        "161 observations from 18 US urbanised areas",
        "within 0.5-hour prediction accuracy; residual/outlier assessment",
        "suggests day-to-day variability and extra predictors for future modelling",
        "仅 51% 记录在 0.5 小时误差内，且作者表述为 VDF 的潜在改进而非已部署分配函数。",
        "峰期延误模型应表示排队持续时间与可观测容量边界，而不仅是单小时负载。",
        "L7-L25; L132-L190; L245-L251",
        "potential_vdf_not_direct_assignment_function",
    ),
    "SUPP000686": item(
        "include_core_A_original_method", "high",
        "论文明确因 BPR 不适用于时变路网而提出用于 dynamic traffic assignment 的 time-dependent link travel time functions。",
        "dynamic_time_dependent_link_performance_function",
        "dynamic_adaptive_representation; queue_spillback_oversaturation; capacity_VOC_treatment; kinematic_wave",
        "基于运动波理论递推计算进入路段车辆经历的平均队列长度，再形成各时段 link travel time。",
        "traditional static BPR function",
        "time-dependent inflow, exit capacity and experienced queue replace static flow-only delay expression",
        "kinematic-wave analytical derivation",
        "dynamic road-network loading with exit bottleneck queues",
        "analytical single-link construction for DTA",
        "recursive determination of queue length and link travel time",
        "intended for dynamic traffic assignment",
        "正文展示的是基础路段和同质车辆假设，尚需更广泛网络验证。",
        "动态/超饱和 VDF 需要由流入、流出和队列传播生成时间相关阻抗。",
        "L5-L17; L43-L58; L108-L120; L245-L249",
    ),
    "SUPP002521": item(
        "include_core_B_method_evidence", "high",
        "研究对既有 BPR 参数进行 bootstrap 不确定性估计并测试分配输出敏感性，没有提出新的中心函数结构。",
        "",
        "parameter_recalibration; stochasticity_reliability_uncertainty; road_class_facility_specific_calibration",
        "以速度形式标定 BPR 参数分布，量化参数不确定性对四阶段模型输出的影响。",
        "standard BPR function",
        "parameter distributions rather than point estimates; opposite-flow gamma term already specified",
        "nonlinear regression, bootstrap distributions and Latin hypercube sensitivity tests",
        "Danish highway, urban and local roads under SUE",
        "Mastra/Hastrid observations and Naestved transport model",
        "coefficient of variation for vehicle-kilometres and congested time",
        "demonstrates road-class-dependent parameter uncertainty",
        "数据缺少充分拥堵观测，限制参数估计。",
        "下一代模型的参数应报告不确定性与道路类别差异，而不是仅给默认点值。",
        "L51-L73; L80-L96; L115-L187",
        "method_evidence_not_new_function",
    ),
    "BPRVDFV2000271": item(
        "include_core_A_original_method", "high",
        "研究明确开发新的 DLR VDF，在可供交通分配迭代使用的函数中把卡车比例作用于旅行时间和容量表达。",
        "alternative_static_analytic_vdf",
        "HGV_truck_multiclass_adjustment; capacity_VOC_treatment; transferability; facility_specific_calibration",
        "基于 INRETS 形式建立分段 DLR function，以 truck proportion 改变函数剖面与 motorway capacity。",
        "BPR-based Yun et al. truck VDF; HBS/HCM reference relationships",
        "truck proportion-dependent parameters and two-area function formulation",
        "least-squares fitting to German HBS ideal-type data and North American HCM comparison",
        "two- and three-lane motorways outside urban areas; German and North American contexts",
        "German HBS and US HCM ideal-type data",
        "fit deviation and formal VDF property checks",
        "explicitly tests geographic transferability and finds context-dependent function suitability",
        "过容量区域仍属抽象表达，且梯度未纳入最终函数。",
        "模型应显式处理交通组成和地理可迁移性，而非假定统一参数。",
        "L46-L62; L118-L184; L186-L232",
    ),
    "BPRVDFV2000430": item(
        "include_core_A_original_method", "medium",
        "论文以 BPR 为基础引入容量退化系数和需求波动分布，建立用于路线选择可靠性分析的 travel-time performance function。",
        "stochastic_reliability_uncertainty_embedded_function",
        "capacity_degradation; stochasticity_reliability_uncertainty; parameter_recalibration; weather_or_disruption_proxy",
        "以 capacity degradation coefficient (CDC) 与 demand distribution function of saturation (DDFS) 表示随机供需下的 ETT/TTB。",
        "standard BPR function",
        "capacity degradation and saturation distribution enter BPR-based travel-time budget formulation",
        "parameter calibration and distribution fitting from floating-car speed data",
        "urban expressway/highway under capacity degradation and demand fluctuation",
        "Western Third Ring Road floating-car speeds plus simulation illustration",
        "K-S distribution fit, MAPE and route travel-time reliability illustration",
        "addresses demand/supply randomness; empirical degradation validation remains limited",
        "事故导致容量变化的真实案例尚未验证，且路段相关性被忽略。",
        "可靠性型 VDF 应联合表示随机需求、容量退化和路段相关性。",
        "L286-L319; L334-L390; L405-L413",
        "bpr_based_reliability_framework_scope_boundary",
    ),
    "BPRVDFV2000431": item(
        "include_core_A_original_method", "high",
        "论文提出具有六个参数的新改进 BPR impedance function，将汽车、公交与非机动车流量分别纳入阻抗结构并进行外部道路验证。",
        "bpr_power_family",
        "multiclass_adjustment; nonmotorised_interference; data_driven_calibration; urban_interrupted_flow",
        "将三类交通参与者的容量比幂项以乘积形式组合，表达混合交通干扰对路段旅行时间的作用。",
        "classic BPR impedance function",
        "separate car, bus and bicycle/e-bike volumes and capacities with six calibrated exponents/coefficients",
        "Broyden nonlinear solution using taxi-GPS travel time and observed traffic counts",
        "urban collector roads with mixed motorised/nonmotorised flow in Wuhan",
        "taxi GPS trajectories, field video counts and AnyLogic simulation",
        "comparison to observed time and BPR; simulation verification; second-road validation error",
        "validated on a similar local road section",
        "仅验证两个相似路段，未涵盖行人和反向交通干扰。",
        "下一代阻抗函数需要从 PCU 简化转向可识别的多类型交互变量。",
        "L19-L21; L137-L180; L190-L217; L241-L290",
    ),
    "BPRVDFV2000256": item(
        "include_core_A_original_method", "high",
        "论文明确提出面向双车道农村公路的新 BPR modification，将轻/重卡组成以及水平、纵向道路几何因素加入 VDF。",
        "bpr_power_family",
        "HGV_truck_multiclass_adjustment; weather_road_condition_adjustment; road_class_facility_specific_calibration",
        "在修改 BPR 中增加交通异质性、弯曲度和纵坡项，形成 rural two-lane VDF。",
        "general BPR and existing alternative VDF families",
        "truck categories and road geometry explicitly modify speed-volume relationship",
        "field calibration combined with Vissim microsimulation and held-out road sections",
        "two-lane rural highways; heterogeneous traffic and road geometry",
        "field observations and calibrated simulation in Bosnia and Herzegovina",
        "adjusted R-squared; validation on new sections; comparison with existing VDFs",
        "facility-specific model with tests across different geometries",
        "适用范围限定为固定车道宽度的主要双车道道路。",
        "设施几何与车辆组成可作为可解释的结构因素，并应在未见路段验证。",
        "L276-L294; L346-L404",
    ),
    "BPRVDFV2000120": item(
        "include_core_A_original_method", "high",
        "论文为部分受阻城市主干道首次开发连续 travel time functions，并将流量、卡车比例和阻塞比例的联合作用纳入分配兼容表达。",
        "capacity_queue_or_oversaturation_based_function",
        "weather_road_condition_adjustment; HGV_truck_multiclass_adjustment; signal_intersection_interrupted_flow; simulation_based",
        "基于经验证 CA 微观模拟生成数据，拟合部分封闭道路的连续旅行时间函数，与标准 BPR 比较。",
        "standard BPR with reduced capacity for intact roads",
        "blockage ratio and truck ratio alter the demand-flow/travel-time relationship beyond reduced capacity",
        "calibrated and validated cellular automaton simulation followed by continuous-function estimation",
        "partially blocked signalised urban arterials after hazards",
        "measured Colorado road data for simulation validation and simulated disruption scenarios",
        "microscopic/macroscopic validation and comparison to BPR time estimates",
        "method designed for post-hazard network demand assessment",
        "基于典型单车道受阻场景，复杂多阻塞形态仍未覆盖。",
        "事件/灾害条件下不能只缩减容量，应建模阻塞形态与车辆交互。",
        "L42-L60; L66-L82; L109-L111",
    ),
    "BPRVDFV2000443": item(
        "include_core_A_original_method", "high",
        "论文提出 rolling-horizon dynamic VDF，重新定义 BPR 的关键负载元素以表示时变需求、排队和超饱和瓶颈。",
        "dynamic_time_dependent_link_performance_function",
        "dynamic_adaptive_representation; queue_spillback_oversaturation; capacity_VOC_treatment; data_driven_calibration",
        "以 rolling horizon 中的 time-dependent cumulative demand/discharge ratio 替代静态 V/C，形成 DVDF。",
        "traditional BPR function and TDQDC queue-based model",
        "time-dependent demand, discharge rate and queue extent within BPR-like calibration",
        "rolling-horizon analytical calibration on corridor detector/probe observations",
        "oversaturated corridor bottlenecks and congested freeway segments",
        "Beijing and Los Angeles corridors",
        "goodness-of-fit improvement from reported R-squared 44% to 87%",
        "links bottleneck behaviour to upstream/downstream discharge conditions",
        "聚焦个别路段滚动区间，对完整动态分配系统的适用性仍待扩大验证。",
        "实时 VDF 可保留解析可用性，同时从动态队列与放行率更新阻抗。",
        "L23-L31; L41-L43; L97-L114; L152-L166",
    ),
    "BPRVDFV2000249": item(
        "include_core_A_original_method", "high",
        "论文提出包含可靠性项的 VD(R)F，并在交通分配中与 BPR 对照验证过容量条件的速度、时间和计数误差。",
        "stochastic_reliability_uncertainty_embedded_function",
        "stochasticity_reliability_uncertainty; capacity_VOC_treatment; oversaturation; assignment_validation",
        "在修改 Akcelik travel-time index 的基础上加入 buffer/planning index 可靠性表达形成新 VDF。",
        "BPR function and modified Akcelik TTI",
        "reliability/planning index becomes part of link delay function for assignment",
        "TransCAD calibration and corridor/link validation",
        "Boston regional subarea; freeway and arterial links including V/C above 1.2",
        "Bing travel times, INRIX speeds, count data and suggested routes",
        "speed, time, volume errors; route-diversion agreement; convergence iterations",
        "tests performance in oversaturated route choice setting",
        "更多走廊和 statewide 参数标定仍需要完成。",
        "下一代 VDF 应连接平均延误与旅行时间可靠性，尤其在超容量分配中。",
        "L12-L16; L34-L46; L72-L106; L133-L213; L231-L233",
    ),
    "BPRVDFV2000257": item(
        "include_core_A_original_method", "high",
        "论文提出基于基本图的改进 VDF 与实际标定框架，以更少参数同时表示拥堵和非拥堵状态并支持交通分配。",
        "flow_speed_density_or_fd_derived_function",
        "fundamental_diagram; capacity_VOC_treatment; oversaturation; data_driven_calibration",
        "将 S-shape fundamental diagram 及其最大流惯性参数 m 连接到 VDF，识别过饱和交通状态。",
        "BPR and other existing VDF models",
        "fundamental-diagram-derived single parameter replaces conventional calibration limitations in congested regimes",
        "corridor-level practical calibration and comparative validation",
        "freeway corridors under congested and uncongested conditions",
        "Los Angeles and Beijing corridor datasets",
        "RMSE, MAE and travel time index comparisons",
        "comparison across two geographic contexts",
        "走廊案例仍不足以证明跨道路类型的广泛可迁移性。",
        "将基本图嵌入可用于分配的函数，是同时识别状态和减少标定负担的重要方向。",
        "L7-L9; L17-L39; L53-L73",
    ),
    "BPRVDFV2000292": item(
        "include_core_A_original_method", "medium",
        "论文将 lognormal stochastic link capacity 引入 BPR 以形成 UE 中的解析随机旅行时间/LPF，并以最大似然方法显式处理驾驶行为不确定性。",
        "stochastic_reliability_uncertainty_embedded_function",
        "stochasticity_reliability_uncertainty; weather_road_condition_adjustment; capacity_VOC_treatment; parameter_recalibration",
        "以随机容量分布推导 shifted-lognormal travel time 与可估计的 stochastic BPR link performance representation。",
        "deterministic/mean-capacity BPR and Uchida-Munehiro estimation method",
        "capacity becomes lognormal random variable tied to stochastic macroscopic flow parameters and snow width",
        "maximum-likelihood estimation and comparative BPR estimation",
        "snow-affected road traffic in Sapporo; static UE with stochastic travel time",
        "real traffic observations classified by road snow width",
        "SE/RMSE and fit to q-v/q-t characteristics",
        "explicitly estimates road-condition-dependent stochastic capacity",
        "研究中心兼具估计方法与函数结构；随机假设和多条件小样本仍需验证。",
        "随机容量应以可估计的物理来源进入阻抗函数，并需要层级模型处理条件稀疏性。",
        "L434-L451; L463-L477",
        "new_stochastic_representation_vs_estimation_method_boundary",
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
        raise ValueError("Expected twelve unique batch-02 studies in the Core A working matrix.")
    if set(selected["review_record_id"]) != set(ANNOTATIONS):
        raise ValueError("Batch-02 annotations do not cover selected report IDs.")
    if not all(Path(path).exists() for path in selected["local_markdown_path"]):
        raise ValueError("Batch-02 requires existing Markdown full text for every record.")
    selected["batch_order"] = selected["review_record_id"].map({record_id: index + 1 for index, record_id in enumerate(ORDER)})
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
            "authors": row["authors"],
            "venue": row["venue"],
            "doi": row["doi"],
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
        "# AI-assisted Core A Extraction Batch 02 Validation\n\n"
        f"- Generated: `{timestamp}`\n"
        f"- Packet rows: `{len(packet)}`; unique report IDs: `{packet['review_record_id'].nunique()}`.\n"
        "- Purpose: expand structural model-evolution evidence coverage using local Markdown full texts.\n"
        "- Status: `ai_full_text_extraction_recommendation_unverified`; no formal decision or PRISMA count changed.\n"
        "- Lead-reviewer confirmation columns: blank by construction.\n"
        "- Formal evidence source CSV checksums: unchanged during generation.\n\n"
        "## Recommendation Distribution\n\n"
        f"{distribution}\n\n"
        "## Boundary Notes\n\n"
        "- `BPRVDFV2000214` is an empirical peak-period queue-duration model explicitly presented as a potential VDF improvement; its primary-synthesis status requires confirmation.\n"
        "- `SUPP002521` is retained as uncertainty evidence rather than a new function recommendation.\n"
        "- `BPRVDFV2000292` embeds stochastic capacity in BPR but also centres on estimation; its Core A boundary remains for lead-reviewer adjudication.\n",
        encoding="utf-8",
    )
    lines = "\n".join(
        f"| {row.review_record_id} | {row.year} | `{row.ai_recommended_evidence_layer_after_full_text_read}` | "
        f"{row.proposed_primary_structural_family or '-'} | {row.scope_risk_flag or '-'} |"
        for row in packet.itertuples(index=False)
    )
    MEMO.write_text(
        "# Core A 模型演变提取 Batch 02：AI 辅助复核备忘\n\n"
        "本批围绕排队、动态函数、交通组成、扰动、基本图与随机容量选取十二篇本地全文。"
        "所有判定均为待 lead reviewer 确认的提取建议。\n\n"
        "## 演变线索\n\n"
        "- 早期扩展已从单一峰小时 BPR 转向峰期排队持续时间和时变队列传播。\n"
        "- 交通组成的结构化进入从卡车份额逐渐扩展到非机动车干扰、道路几何和受阻道路条件。\n"
        "- 近期研究集中于动态滚动 VDF、可靠性指标、基本图标定和随机容量的可估计表达。\n"
        "- 参数不确定性证据对 future agenda 有价值，但不自动构成新函数家族。\n\n"
        "## 待确认记录\n\n"
        "| ID | Year | AI 建议证据层 | 建议结构家族 | 审计风险 |\n"
        "| --- | ---: | --- | --- | --- |\n"
        f"{lines}\n\n"
        "请在 Excel 的 `lead_reviewer_confirmed_*` 列确认；未确认前不改变 Core A 正式数量。\n",
        encoding="utf-8",
    )
    print(f"packet={PACKET};rows={len(packet)}")
    print(f"summary={SUMMARY}")
    print(f"validation={VALIDATION}")
    print(f"memo={MEMO}")


if __name__ == "__main__":
    main()
