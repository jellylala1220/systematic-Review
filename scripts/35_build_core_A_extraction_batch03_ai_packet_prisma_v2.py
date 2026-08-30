#!/usr/bin/env python3
"""Build AI-assisted extraction recommendations for twelve boundary reports.

This packet targets boundary and data-driven studies already present in the
working Core A matrix. It does not modify lead-reviewer decisions or PRISMA
counts.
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
PACKET = EXTRACTED / "ai_assisted_core_A_extraction_batch03_model_evolution_prisma_v2.csv"
SUMMARY = TABLES / "ai_assisted_core_A_extraction_batch03_recommendation_summary_prisma_v2.csv"
VALIDATION = LOGS / "ai_assisted_core_A_extraction_batch03_validation_prisma_v2.md"
MEMO = DRAFTS / "core_A_extraction_batch03_ai_memo_zh.md"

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
    "BPRVDFV2000230",
    "BPRVDFV2000277",
    "BPRVDFV2000586",
    "BPRVDFV2000007",
    "BPRVDFV2000803",
    "BPRVDFV2000193",
    "BPRVDFV2000375",
    "BPRVDFV2000641",
    "BPRVDFV2000447",
    "BPRVDFV2000065",
    "BPRVDFV2000451",
    "BPRVDFV2000568",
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
    "BPRVDFV2000230": item(
        "include_core_A_original_method", "medium",
        "研究除按道路等级重标定 BPR 外，还提出左转和右转信号交叉口的指数阻抗模型；节点结构贡献需由 lead reviewer 确认。",
        "bpr_power_family",
        "parameter_recalibration; road_class_facility_specific_calibration; signal_intersection_interrupted_flow",
        "路段使用按道路类别标定的 BPR，节点则以含转向冲突和容量折减的指数函数表示附加阻抗。",
        "standard BPR road-section function",
        "road-class-specific alpha/beta plus new exponential left-turn and right-turn intersection impedance components",
        "SPSS fitting for section parameters and empirical verification of intersection functions",
        "urban arterial, secondary and branch roads with signalised intersections",
        "typical road sections and intersections in Ningbo, China",
        "comparison of theoretical and observed impedance tables",
        "local road-class specification only; no external transfer test",
        "路段部分可能属于本地标定；其 Core A 身份主要取决于节点指数模型是否落在本综述的 link impedance 边界内。",
        "可分配阻抗模型应在城市网络中分离路段拥堵与信号节点延误机制。",
        "L12-L18; L41-L75; L218-L243",
        "section_calibration_plus_node_model_scope_boundary",
    ),
    "BPRVDFV2000277": item(
        "include_core_B_method_evidence", "high",
        "文章创新在于同时估计需求与既定 link cost function 参数的 reverse assignment 优化框架，而非新的 BPR/VDF 函数结构。",
        "",
        "parameter_recalibration; assignment_calibration; uncertainty_estimation",
        "联合最小化计数流量、旅行时间和先验需求误差，求解 BPR 参数与需求。",
        "BPR link cost function specified as supply model input",
        "joint estimation framework changes calibration procedure, not the cost-flow functional form",
        "nonlinear optimisation with deterministic/stochastic user equilibrium tests",
        "congested static traffic assignment networks",
        "synthetic tests and real transport system application with counts and measured times",
        "mean squared error for cost, demand and flow reproduction",
        "tests sensitivity to a priori parameter and demand errors",
        "不提出新的阻抗函数形式，不能承担主模型演变证据。",
        "Core B 可说明下一代 VDF 应与 OD/需求标定一致估计，但不能替代新函数结构证据。",
        "L47-L49; L90-L136; L690-L738",
        "calibration_framework_not_new_vdf_structure",
    ),
    "BPRVDFV2000586": item(
        "include_core_A_original_method", "high",
        "研究提出用于交通分配的多车型、多状态 speed-volume/VDF 模型，直接替代 PCU 聚合和同一函数假设。",
        "flow_speed_density_or_fd_derived_function",
        "HGV_truck_multiclass_adjustment; asymmetric_interactions; road_class_facility_specific_calibration",
        "以各车型流量为自变量形成分车型、多状态速度函数，并由速度转化分配所需的车型旅行时间。",
        "single-class homogeneous VDF and PCU-based BPR-type functions",
        "class-wise volumes and asymmetric interactions replace aggregate PCU demand",
        "HETEROSIM-generated scenario estimation with validation cases",
        "six-lane urban mid-block roads under heterogeneous mixed traffic",
        "Chennai traffic composition and microsimulation scenarios",
        "MAPE and validation comparisons against single-class models",
        "shows dependence on traffic composition and class mix",
        "函数基于模拟和特定城市六车道路段，外部设施验证有限。",
        "下一代函数需要识别车辆类别之间的不对称干扰，避免单一 PCU 聚合遮蔽阻抗差异。",
        "L19-L21; L118-L128; L278-L308; L349-L366",
    ),
    "BPRVDFV2000007": item(
        "include_core_A_original_method", "high",
        "论文提出按车辆类别分别计算的分段连续 BPR-type link travel time function，并把交通组成显式写入函数结构。",
        "bpr_power_family",
        "HGV_truck_multiclass_adjustment; capacity_VOC_treatment; simulation_based_calibration",
        "对每一车型建立含组成函数和阈值的 BPR 幂函数；组成作用不足时退回车型特定 BPR 形式。",
        "standard aggregate BPR and earlier truck-adjusted BPR-type functions",
        "vehicle-specific free-flow times, composition multipliers and thresholded piecewise structure",
        "calibrated VISSIM simulation followed by regression and experiment validation",
        "uninterrupted freeways with cars, light trucks and heavy trucks",
        "VISSIM scenarios calibrated from I-210 West traffic information",
        "goodness-of-fit statistics and separate two-/three-vehicle experiments",
        "intended for network analysis but calibrated on hypothetical freeway conditions",
        "交通组成阈值和函数参数对车型集合及设施特征敏感。",
        "多类道路分配需要车型专属且可标定的阻抗表达，而非共享平均 BPR。",
        "L16-L18; L119-L123; L196-L216; L418-L437",
    ),
    "BPRVDFV2000803": item(
        "include_core_B_method_evidence", "high",
        "研究将雨量、检测器和路网数据融合后分别标定既有 VDF 的湿/干参数，提供环境适用性证据，但没有建立新函数形式。",
        "",
        "parameter_recalibration; weather_or_road_condition_adjustment; capacity_VOC_treatment; data_fusion",
        "对干燥和降雨条件分别更新 free-flow speed/capacity 并标定常见 VDF 参数。",
        "common existing VDF forms",
        "weather-conditioned parameter sets rather than a newly derived VDF",
        "spatial data join, precipitation clustering, nonlinear VDF calibration",
        "motorways under dry and rainy conditions",
        "loop-detector, network and meteorological records in South East Queensland",
        "parameter comparison and calibration validity analysis",
        "demonstrates weather dependence of parameter applicability",
        "以条件分组标定为主，未产生可复用的新函数结构。",
        "天气应成为参数有效性与迁移性评估的重要维度，但不必将每次环境标定称为新模型。",
        "L19-L21; L33-L41; L58-L66; L118-L132",
        "weather_conditioned_calibration_not_new_structure",
    ),
    "BPRVDFV2000193": item(
        "include_core_B_method_evidence", "high",
        "研究贡献是把 Google travel time 与自动计数器连接起来标定本地 VDF，所比较函数仍为既有曲线和参数版本。",
        "",
        "parameter_recalibration; data_driven_hybrid_estimation; road_class_facility_specific_calibration",
        "形成自动采集和清洗管线，为不同路段拟合 context-specific volume-delay curves。",
        "standard BPR/base curve and data-informed parameter variants",
        "crowd-sourced delay and counter volume improve parameter estimation rather than defining a new reusable structural form",
        "paired Google Directions and ATC observations with curve fitting and DBSCAN cleaning",
        "selected urban roads in Greater London",
        "17,745 paired observations from ATCs and Google traffic speed data",
        "travel-time and speed MAE by traffic-volume quartile",
        "discusses geometry, vehicle mix, weather and land-use factors limiting transfer",
        "高拥堵/超饱和观测被作为残差处理，函数仍不能表达 spillback 或 flow breakdown。",
        "大规模数据可支持本地化 VDF 参数，但新结构仍须表示超饱和状态与外生因素。",
        "L34-L54; L173-L175; L291-L297; L388-L430",
        "novel_data_pipeline_without_new_function_form",
    ),
    "BPRVDFV2000375": item(
        "include_core_A_original_method", "high",
        "研究把 BPR 作为物理先验嵌入端到端深度学习框架，同步估计动态容量与函数参数，形成可复用的混合阻抗建模框架。",
        "data_driven_or_hybrid_impedance_function",
        "data_driven_hybrid_estimation; dynamic_adaptive_representation; capacity_VOC_treatment; parameter_recalibration",
        "容量模块和参数模块输出进入 BPR 旅行时间层，由可观测旅行时间误差共同训练。",
        "traditional HCM-style capacity adjustment and fixed-parameter BPR",
        "capacity and BPR shape parameters become jointly trainable nonlinear functions of link and traffic features",
        "end-to-end neural training with PeLU constraints and pretraining",
        "urban road links with traffic signals and varying link conditions",
        "8,000 Vissim road-link simulations split into training and validation sets",
        "normalised MSE of travel time and comparison of inferred capacity to observed maxima",
        "tests noise robustness, but real-world transfer is proposed rather than demonstrated",
        "仅使用仿真数据；真实道路、缺失特征与不同设施类型的验证尚未完成。",
        "混合 VDF 应保留可解释的物理函数约束，同时允许容量和参数随情境变化。",
        "L7-L15; L53-L59; L246-L267; L299-L337",
        "simulation_only_hybrid_model_requires_external_validation",
    ),
    "BPRVDFV2000641": item(
        "include_core_B_method_evidence", "medium",
        "论文开发适用于不同 VDF 形式的降雨标定方法，并以 BPR 演示雨天和超饱和曲线处理；中心贡献偏向标定框架。",
        "",
        "parameter_recalibration; weather_or_road_condition_adjustment; signal_intersection_interrupted_flow; queue_spillback_oversaturation",
        "量化雨天容量和自由流速度变化，拟合雨情类别曲线并约束超饱和段趋近理想天气曲线。",
        "BPR function chosen as demonstration function",
        "weather-specific calibration and oversaturated-curve treatment without a novel central function expression",
        "local survey, least-squares curve fitting and rain-category adjustment",
        "urban signalised roads under ideal/light/heavy rain in Belgrade",
        "meteorological data, saturation-flow video, GPS floating cars and plate-recognition travel times",
        "RMSE and MAE proposed for fitted curve deviation",
        "explicitly notes local climate/driver effects on transferability",
        "作者说明方法适用于不同 VDF 类型，BPR 只是示例；因此新函数身份不足。",
        "环境响应 VDF 需要标准化的条件标定协议和超饱和验证，而非只更换参数。",
        "L28-L32; L52-L62; L135-L165; L199-L259",
        "weather_methodology_demonstrated_on_bpr_not_new_function",
    ),
    "BPRVDFV2000447": item(
        "include_core_A_original_method", "high",
        "文章明确提出 MBPR，将 travel time uncertainty 以新增参数写入确定性 BPR，且说明 BPR 可由 MBPR 的参数特例恢复。",
        "stochastic_reliability_uncertainty_embedded_function",
        "stochasticity_reliability_uncertainty; queue_spillback_oversaturation; dynamic_adaptive_representation; parameter_recalibration",
        "使用同流量下的 TTU 表示旅行时间异质性，并通过 gamma/delta 修改自由流和延误表达。",
        "deterministic BPR function",
        "travel time uncertainty and two additional parameters extend deterministic BPR to stochastic/time-dependent conditions",
        "nonlinear optimisation using empirical and simulated datasets",
        "Indian urban arterial and real-world urban road network simulation",
        "empirical arterial observations and simulation output",
        "BPR versus MBPR fit and before-after traffic control application",
        "links TTU to supply and demand heterogeneity",
        "超饱和、排队消散和动态行为的表达仍主要由 TTU 代理。",
        "下一代 BPR 可将可靠性显式嵌入解析结构，但应进一步绑定物理排队机制。",
        "L23-L25; L51-L55; L89-L95; L143-L169",
    ),
    "BPRVDFV2000065": item(
        "include_core_A_original_method", "medium",
        "研究不仅重新标定 BPR，还提出指数型和 MARS link performance models；MARS 能否满足分配的单调与可微要求仍需人工确认。",
        "data_driven_or_hybrid_impedance_function",
        "data_driven_hybrid_estimation; parameter_recalibration; road_class_facility_specific_calibration",
        "以真实数据比较本地 BPR、指数函数与 MARS 样条模型的旅行时间拟合。",
        "locally calibrated BPR",
        "exponential form and non-parametric MARS spline replace fixed BPR functional form",
        "nonlinear regression and MARS fitting",
        "urban arterials under multiple V/C levels in Baghdad",
        "field travel time and concurrent flow measurements for 30 streets",
        "correlation and variance accounted for; comparative fit",
        "model is developed for local arterials with no reported external transfer test",
        "MARS 表现较好，但其用于均衡分配所需的单调性、凸性和可微性没有充分验证。",
        "数据驱动替代函数必须在提高拟合之外保留 assignment-compatible 数学性质。",
        "L7-L15; L33-L37; L74-L108; L182-L275",
        "machine_learning_fit_assignment_compatibility_unconfirmed",
    ),
    "BPRVDFV2000451": item(
        "include_core_A_original_method", "high",
        "论文明确改写经典 BPR，以需求/容量比替代流量/容量比，并用 Greenshields 推断瓶颈处不可观测的超饱和需求。",
        "capacity_queue_or_oversaturation_based_function",
        "capacity_VOC_treatment; queue_spillback_oversaturation; fundamental_diagram; dynamic_adaptive_representation",
        "由实时入流修正的 Greenshields 需求估计供给 modified demand-delay LPF，从而表示瓶颈潜在需求。",
        "traditional BPR based on observed volume-to-capacity ratio",
        "D/qc replaces q/qc, with segmented estimation for nonlinear oversaturated conditions",
        "model derivation followed by corridor empirical validation",
        "oversaturated urban corridor bottlenecks",
        "West Third Ring Road in Beijing and I-405 in Los Angeles",
        "travel-time MAPE and R-squared against symmetric and quasi-density models",
        "comparison across two congestion contexts supports initial robustness",
        "聚焦瓶颈状态估计；在完整网络分配迭代中的性能仍需验证。",
        "超饱和 VDF 的关键是区分可观测出流与真实需求，并将排队约束纳入阻抗。",
        "L25-L29; L47-L65; L81-L83; L97-L105",
    ),
    "BPRVDFV2000568": item(
        "include_core_A_original_method", "medium",
        "论文把 EV 渗透对容量的修正及补能排队时间直接加入 BPR 时间阻抗，具有函数结构贡献，但实证支撑不足。",
        "capacity_queue_or_oversaturation_based_function",
        "connected_autonomous_traffic; capacity_VOC_treatment; queue_spillback_oversaturation; multiclass_adjustment",
        "混合 EV/GV 道路时间阻抗由容量修正后的 BPR 驾驶时间与补能节点排队时间之和构成。",
        "standard BPR road travel time",
        "EV penetration modifies capacity and charging/refuelling queuing time is appended to road impedance",
        "theoretical formulation and numerical scenario analysis",
        "mixed fuel/electric long-distance trips with replenishment nodes",
        "parameterised numerical scenarios rather than observed traffic data",
        "sensitivity to EV penetration, flow and distance",
        "not empirically validated across cities or facility types",
        "研究以 EV 应用为背景，且作者明确承认缺乏实际交通数据验证。",
        "新型车辆组成进入 VDF 时，应将基础道路延误和服务节点排队分开并用实测数据检验。",
        "L17-L19; L84-L90; L94-L175; L423-L431",
        "ev_application_with_direct_bpr_structure_but_no_empirical_validation",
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
        raise ValueError("Expected twelve unique batch-03 studies in the Core A working matrix.")
    if set(selected["review_record_id"]) != set(ANNOTATIONS):
        raise ValueError("Batch-03 annotations do not cover selected report IDs.")
    if not all(Path(path).exists() for path in selected["local_markdown_path"]):
        raise ValueError("Batch-03 requires existing Markdown full text for every record.")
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
        "# AI-assisted Core A Extraction Batch 03 Validation\n\n"
        f"- Generated: `{timestamp}`\n"
        f"- Packet rows: `{len(packet)}`; unique report IDs: `{packet['review_record_id'].nunique()}`.\n"
        "- Purpose: test boundary and data-driven studies against the strict Core A model-contribution rule.\n"
        "- Status: `ai_full_text_extraction_recommendation_unverified`; no formal decision or PRISMA count changed.\n"
        "- Lead-reviewer confirmation columns: blank by construction.\n"
        "- Formal evidence source CSV checksums: unchanged during generation.\n\n"
        "## Recommendation Distribution\n\n"
        f"{distribution}\n\n"
        "## Boundary Notes\n\n"
        "- Four records currently in the working Core A matrix are recommended for Core B reconsideration because their primary contribution is calibration or evidence rather than a new function structure.\n"
        "- `BPRVDFV2000065` proposes MARS and exponential alternatives, but assignment compatibility of the MARS form requires explicit confirmation.\n"
        "- `BPRVDFV2000568` directly modifies BPR and adds node queuing time, but is EV-focused and lacks empirical traffic validation.\n",
        encoding="utf-8",
    )
    lines = "\n".join(
        f"| {row.review_record_id} | {row.year} | `{row.ai_recommended_evidence_layer_after_full_text_read}` | "
        f"{row.proposed_primary_structural_family or '-'} | {row.scope_risk_flag or '-'} |"
        for row in packet.itertuples(index=False)
    )
    MEMO.write_text(
        "# Core A 模型演变提取 Batch 03：AI 辅助复核备忘\n\n"
        "本批针对原工作矩阵中的边界型和数据驱动论文，严格追问其是否真正提出了新的"
        " BPR/VDF/link performance/road impedance 模型结构。所有建议均等待 lead reviewer 确认。\n\n"
        "## 初步判断\n\n"
        "- 多车型/不对称交互、TTU 扩展、深度学习物理约束、EV 补能排队以及瓶颈潜在需求改写，存在直接结构贡献。\n"
        "- 反向分配、湿/干参数标定、London crowd-sourced 本地曲线和雨天 BPR 标定方法，更适合作为 Core B 方法证据。\n"
        "- 数据驱动模型进入主综合前，仍需确认其在交通分配中所需的单调性、连续性和可解释性。\n\n"
        "## 待确认记录\n\n"
        "| ID | Year | AI 建议证据层 | 建议结构家族 | 审计风险 |\n"
        "| --- | ---: | --- | --- | --- |\n"
        f"{lines}\n\n"
        "请在 Excel 的 `lead_reviewer_confirmed_*` 列确认；未确认前不更新正式 Core A 或最终 PRISMA 数量。\n",
        encoding="utf-8",
    )
    print(f"packet={PACKET};rows={len(packet)}")
    print(f"summary={SUMMARY}")
    print(f"validation={VALIDATION}")
    print(f"memo={MEMO}")


if __name__ == "__main__":
    main()
