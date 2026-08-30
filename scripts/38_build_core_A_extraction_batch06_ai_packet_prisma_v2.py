#!/usr/bin/env python3
"""Build unverified AI-assisted extraction recommendations for batch 06.

This final local batch targets the remaining signal, mixed-mode, reliability,
route-planning and road-impedance reports in the current Core A working set.
No formal eligibility decision or PRISMA count is changed.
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
PACKET = EXTRACTED / "ai_assisted_core_A_extraction_batch06_model_evolution_prisma_v2.csv"
SUMMARY = TABLES / "ai_assisted_core_A_extraction_batch06_recommendation_summary_prisma_v2.csv"
VALIDATION = LOGS / "ai_assisted_core_A_extraction_batch06_validation_prisma_v2.md"
MEMO = DRAFTS / "core_A_extraction_batch06_ai_memo_zh.md"
ALLOWED = {
    "include_core_A_original_method", "include_core_B_method_evidence",
    "structured_secondary", "contextual_background",
    "exclude_application_only", "exclude_out_of_scope", "maybe_full_text_required",
}
ORDER = [
    "SUPP002544", "BPRVDFV2000006", "BPRVDFV2000253", "BPRVDFV2000520",
    "BPRVDFV2000572", "BPRVDFV2000135", "BPRVDFV2000210", "BPRVDFV2000343",
    "BPRVDFV2000440", "BPRVDFV2000441", "BPRVDFV2000562", "BPRVDFV2000561",
    "BPRVDFV2000310", "BPRVDFV2000345", "BPRVDFV2000453",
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
    "SUPP002544": item(
        "structured_secondary", "high",
        "论文将 BPR 参数和通行能力按道路养护水平/IRI 调整，用于排放和养护优化；提供路况因素证据，但未给出可泛化的新 VDF 结构。",
        "", "weather_or_road_condition_adjustment; parameter_recalibration; assignment_application",
        "在用户均衡分配中按路面状况改变既有 BPR 参数和容量。",
        "BPR function with HCM-updated parameters", "maintenance level and IRI alter BPR parameters/capacity",
        "OD estimation and scenario-based highway maintenance optimisation",
        "Bangladesh highway maintenance conditions",
        "traffic counts, IRI and emissions calculation case study",
        "user-cost and environmental-emission saving scenarios",
        "useful road-condition factor evidence without transfer test of a new function",
        "中心贡献为养护和排放优化；函数形式未作为独立模型提出或验证。",
        "作为 secondary evidence 支持道路状况应进入 VDF 校准变量，而不增加模型演变节点。",
        "L34-L45; L82-L85; L170-L200", "parameter_adjustment_inside_maintenance_application",
    ),
    "BPRVDFV2000006": item(
        "include_core_A_original_method", "high",
        "研究在 11 种既有 VDF 之外推导新 VDF，使用实测 V/C-旅行时间数据标定并以新增数据验证，明确构成新函数贡献。",
        "alternative_static_analytic_vdf",
        "signal_intersection_interrupted_flow; parameter_recalibration; capacity_VOC_treatment",
        "针对信号化路段上下游交叉口间旅行时间和下游通过流向 V/C 的指数型新 VDF。",
        "BPR, Conical, Akcelik and eight other conventional VDFs",
        "new exponential VDF whose exponent multiplier reflects maximum observed V/C",
        "MATLAB least-squares curve fitting and hold-out day validation",
        "urban signalised arterial approaches",
        "ACYCLICA travel times, signal timings and CCTV counts on four Florida segments",
        "R-squared and RMSE for calibration and validation",
        "validation on additional days; transfer to other corridors not tested",
        "新 VDF 对 BPR 仅有小幅改善，且易受停车、行人、公交和下游溢出影响。",
        "信号化 VDF 需显式处理交叉口干扰与溢出，并在外部走廊验证。",
        "L15-L17; L69; L195-L220; L277-L318; L422-L432",
        "possible_related_report_with_so_stevanovic_2017",
    ),
    "BPRVDFV2000253": item(
        "include_core_A_original_method", "high",
        "文章明确命名并推导 So-Stevanovic VDF，与十一种传统 VDF 比较、按 Spiess 七项条件检验并用新数据验证。",
        "alternative_static_analytic_vdf",
        "signal_intersection_interrupted_flow; parameter_recalibration; capacity_VOC_treatment",
        "以可观测最大 V/C 取代抽象指数参数的信号化路段旅行时间函数。",
        "calibrated BPR, Conical, Akcelik and alternative conventional VDFs",
        "one-parameter So-Stevanovic VDF using maximum field-observed V/C in exponent",
        "MATLAB nonlinear/least-squares fitting and validation dataset",
        "signalised arterial road sections and approach V/C estimation",
        "ACYCLICA, ATMS.now and CCTV data on Glades Road, Florida",
        "RMSE, R-squared and Spiess well-behaved-congestion-function requirements",
        "additional-day validation but no out-of-corridor validation",
        "研究范围为单一走廊；与 2016 论文可能为同一函数研究的关联报告。",
        "可解释参数的 VDF 仍须验证跨设施可迁移性和连续路段溢出行为。",
        "L374-L418; L420-L438", "possible_related_report_with_2016_new_vdf",
    ),
    "BPRVDFV2000520": item(
        "include_core_A_original_method", "medium",
        "虽然场景是 AMoD routing，文章为保留 BPR 拥堵响应并支持凸优化，提出了分段仿射 BPR 近似这一可复用阻抗结构。",
        "data_driven_or_hybrid_impedance_function",
        "assignment_compatibility; dynamic_adaptive_representation; capacity_VOC_treatment",
        "以分段仿射函数和凸上界近似四次 BPR，使车队系统最优路由可实时求解。",
        "canonical BPR and threshold congestion model",
        "piecewise-affine convex approximation of BPR link travel time/cost",
        "analytical approximation followed by Manhattan optimisation case study",
        "urban road network with centrally controlled AMoD fleets",
        "Manhattan network and exogenous traffic/base-load assumptions",
        "global cost, travel time and approximation error comparison",
        "computational transfer rationale; no field calibration",
        "贡献与 AMoD 优化耦合，未证明近似可作为一般 assignment VDF 的标定模型。",
        "下一代 VDF 应兼顾行为真实性和大规模优化所需的可解性。",
        "L5; L18-L28; L99-L124; L162-L173", "function_developed_for_specific_optimization_framework",
    ),
    "BPRVDFV2000572": item(
        "include_core_A_original_method", "high",
        "文章开发车辆与电动自行车的 modified BPR link time functions，将相互占道干扰和物理分隔状态直接写入流量和容量项。",
        "bpr_power_family",
        "HGV_truck_multiclass_adjustment; capacity_VOC_treatment; assignment_compatibility",
        "对有/无物理分隔分别定义多类别 BPR；无分隔时用交互参数修正各模式流量和容量。",
        "single-class BPR link travel-time function",
        "mode-specific interacting flows and capacity adjustment parameters gamma/theta",
        "analytical uniqueness proof and numerical network demonstrations",
        "urban mixed motor-vehicle/e-bike links",
        "synthetic networks under lane-separation scenarios",
        "equilibrium feasibility, system travel time and parameter sensitivity",
        "explicitly requests real-link data calibration in future work",
        "无实测标定，且电动自行车是否在主 road traffic scope 中需由 lead reviewer 确认。",
        "多类别 VDF 需要表现不同车辆/慢行流之间的容量占用和干扰机制。",
        "L20; L42-L46; L174-L204; L495-L507", "mixed_motorised_ebike_scope_boundary",
    ),
    "BPRVDFV2000135": item(
        "include_core_A_original_method", "medium",
        "论文声明并构建基于 BPR 的新道路阻抗函数，将旅行费用与网络供给不确定性引入路段阻抗；虽主要用于 BRUE 分配，函数为显式贡献。",
        "stochastic_reliability_uncertainty_embedded_function",
        "stochasticity_reliability_uncertainty; road_condition_adjustment; assignment_compatibility",
        "路段阻抗将 BPR 旅行时间扩展为受运输成本和路段失效/供给风险影响的广义阻抗。",
        "traditional BPR road impedance function",
        "generalised travel cost and uncertain network-supply terms",
        "parameter investigation by road grade and BRUE numerical case analysis",
        "mountain highway network subject to disruptions",
        "Sichuan-Tibet road planning/operation case data",
        "assignment equilibrium and parameter sensitivity analysis",
        "addresses network-supply uncertainty; no isolated function validation",
        "函数贡献嵌套在行为均衡模型中；与同作者 TRR 论文可能为高度重叠报告。",
        "风险响应阻抗需要将供给中断影响与旅行者决策层分离验证。",
        "L39-L63; L596-L604; L682-L688", "possible_companion_overlap_with_bprvdfv2000440",
    ),
    "BPRVDFV2000210": item(
        "exclude_out_of_scope", "high",
        "文章的 extended link performance function 计算信号协调偏移下车队停车延误，不是 BPR/VDF 或可用于网络分配的 flow-travel-time impedance function。",
        "", "signal_intersection_interrupted_flow; connected_vehicle_control",
        "几何分布车队扩散和延误函数嵌入 MPC 信号协调。",
        "signal offset/link delay performance model",
        "platoon-arrival delay expression for offset optimisation, not VDF form",
        "software-in-loop SUMO evaluation",
        "connected-vehicle signalised corridor",
        "ACTIVE CV testbed simulation scenarios",
        "average delay across demand and penetration scenarios",
        "not tested as an assignment impedance function",
        "LPF 名称构成检索命中，但功能对象为 offset control delay 而非 volume-delay model。",
        "可在讨论中说明 signal-control delay 与 assignment VDF 的边界，不纳入模型演变证据。",
        "L36-L68; L201-L249; L389-L401", "link_performance_term_not_assignment_compatible_vdf",
    ),
    "BPRVDFV2000343": item(
        "include_core_A_original_method", "medium",
        "论文以 BPR 为基础将城市拥堵影响因素线性加入阻抗结构，并用上海出租车 GPS 数据重新标定和比较，符合结构修改定义。",
        "bpr_power_family",
        "parameter_recalibration; weather_or_road_condition_adjustment; data_driven_hybrid_estimation",
        "在 BPR 风格阻抗中加入交通密度、停留时间和周边设施等 AHP/Fuzzy 因素权重。",
        "original and recalibrated BPR functions",
        "additional urban-factor weighted terms and unit-distance travel-time expression",
        "Fuzzy-DEMATEL/AHP weighting with SPSS calibration",
        "congested urban roads",
        "Shanghai taxi GPS data",
        "visual/function-fit comparison against original/recalibrated BPR",
        "no external validation or transferability test reported",
        "出版和数据描述存在不清晰处，且预测用途可能弱化 assignment-compatible 解释。",
        "城市 VDF 应将可测设施/拥堵因素纳入结构，但需外部数据和清晰评价指标验证。",
        "L13-L21; L241-L281; L289-L324", "methodological_quality_and_assignment_scope_requires_confirmation",
    ),
    "BPRVDFV2000440": item(
        "include_core_A_original_method", "medium",
        "文章明确提出基于传统 BPR、加入广义旅行成本和网络结构不确定性的 improved traffic impedance function。",
        "stochastic_reliability_uncertainty_embedded_function",
        "stochasticity_reliability_uncertainty; road_condition_adjustment; assignment_compatibility",
        "道路阻抗与累计前景理论分配结合，以表达中断情境下的成本和风险。",
        "traditional BPR road impedance function",
        "generalised cost and network-structure uncertainty components",
        "case analysis, sensitivity testing and algorithm comparison",
        "disruption-prone highway network",
        "Sichuan-Tibet highway network data",
        "assignment equilibrium and sensitivity outputs",
        "context-specific natural-disaster setting; external validation absent",
        "与 `BPRVDFV2000135` 的作者、场景、模型和结论高度接近，需判断为关联报告还是两项独立模型证据。",
        "中断敏感阻抗结构需要去除重复传播并验证跨网络适用性。",
        "L23-L38; L118 onward; L510-L525", "possible_companion_overlap_with_bprvdfv2000135",
    ),
    "BPRVDFV2000441": item(
        "include_core_B_method_evidence", "high",
        "研究以 HCM freeway facility core methodology 取代简化 LPF 进行网络可靠性分析，提供设施敏感性证据，但没有提出新 VDF/LPF 函数。",
        "", "capacity_VOC_treatment; stochasticity_reliability_uncertainty; assignment_validation",
        "将 HCM 设施计算嵌入 UE/MSA，生成需求、天气、事故和工区情景的可靠性结果。",
        "BPR-type simplified link performance functions",
        "replacement by HCM facility method rather than newly formulated function",
        "scenario-generation and MSA network assignment software method",
        "freeway networks with facility segments and disruptive events",
        "network scenarios implemented in software tool",
        "network/facility/OD travel-time reliability distributions",
        "explicitly identifies facility heterogeneity omitted by simple LPFs",
        "HCM core procedure非显式可微 LPF，不能作为新的 assignment function 结构节点。",
        "Core B 支持下一代 VDF 必须反映 merge/diverge/weaving 等设施差异。",
        "L29-L31; L49-L73; L182-L195", "hcm_procedure_replaces_lpf_not_new_vdf",
    ),
    "BPRVDFV2000562": item(
        "include_core_A_original_method", "high",
        "研究在 BPR/VDF 中新增坡度和电动车速度-能耗权重，并据此建立新 VDF 网络，属于明确的环境/车辆适配函数修改。",
        "bpr_power_family",
        "weather_or_road_condition_adjustment; HGV_truck_multiclass_adjustment; assignment_compatibility",
        "坡度长度、自由速度和电动车能耗权重修正路段旅行时间函数。",
        "standard BPR VDF and shortest-distance routing",
        "slope-related speed-reduction/energy-weight variable inserted in BPR form",
        "3D terrain extraction, derived weight table and route assignment comparison",
        "mountainous road network for electric vehicles",
        "Gangwon-do elevation/spatial information and route examples",
        "travel time, distance and energy-efficiency comparisons",
        "vehicle-specific terrain transfer requires additional road and vehicle types",
        "函数针对电动车能耗路由，需确认作为一般 road impedance model 的可迁移范围。",
        "下一代 VDF 可将坡度和车辆动力特性作为可解释外生因素。",
        "L21-L29; L87-L113; L150-L185", "ev_specific_function_but_explicit_new_vdf",
    ),
    "BPRVDFV2000561": item(
        "include_core_A_original_method", "medium",
        "文章给出以 BPR 为基础、按车辆类型乘积修正的阻抗函数，并用 PSO-RBFNN 校正旅行时间误差，构成 hybrid impedance model。",
        "data_driven_or_hybrid_impedance_function",
        "HGV_truck_multiclass_adjustment; data_driven_hybrid_estimation; parameter_recalibration",
        "总流量、中型车和大型车分别进入 BPR 型乘积项，再以 RBFNN/PSO 进行误差修正。",
        "traditional BPR and nonlinear-regression calibrated impedance function",
        "vehicle-class-specific multiplicative terms plus PSO-RBFNN correction",
        "field calibration and train/validation prediction comparison",
        "mixed urban road traffic",
        "five-minute camera observations on Yan'an East Road, Huai'an",
        "mean relative error comparisons",
        "only one road segment and limited time period",
        "摘要中的 MRE 改善表述存在歧义，且模型泛化证据不足。",
        "混合车辆 VDF 与数据驱动校正应使用清晰的外部验证和可解释误差报告。",
        "L14-L18; L41-L43; L87-L159; L165-L169", "performance_reporting_clarity_requires_check",
    ),
    "BPRVDFV2000310": item(
        "include_core_A_original_method", "medium",
        "尽管最终应用为绿色物流路径优化，正文单设阻抗函数研发部分，组合 roadway 与 intersection impedance 并与 BPR/既有修正比较实测旅行时间。",
        "capacity_queue_or_oversaturation_based_function",
        "signal_intersection_interrupted_flow; capacity_VOC_treatment; assignment_application",
        "城市阻抗函数由改进的 roadway BPR 部分和交叉口延误部分组成，并表达为交通密度函数。",
        "BPR and Wang improved link performance formulation",
        "combined roadway and intersection impedance with density basis",
        "comparative travel-time validation before EV logistics application",
        "urban roads with intersections and congestion",
        "real-time traffic/road attribute information used for urban route case",
        "calculated versus actual driving-time comparison",
        "primary application is logistics; general transfer not documented",
        "部分结构取自引用方法，原创组合程度和与既有 Pan/Wang 模型重叠需确认。",
        "城市路段 VDF 可将节点延误与路段阻抗联立，但应追溯原始模型来源。",
        "L21-L23; L79-L189; L204; L529-L535", "originality_overlap_with_cited_impedance_models",
    ),
    "BPRVDFV2000345": item(
        "include_core_A_original_method", "high",
        "文章提出并命名 VC-BPR，通过车辆协调程度函数修正容量，在突发事件条件下标定并用于可靠性评价。",
        "stochastic_reliability_uncertainty_embedded_function",
        "connected_autonomous_traffic; capacity_VOC_treatment; stochasticity_reliability_uncertainty",
        "协调程度 `p` 的修正函数 `f(p)` 进入 BPR 容量项，以表现反应时间/协调能力改变实际容量。",
        "traditional BPR function",
        "vehicle-coordination-dependent capacity modifier under unexpected events",
        "traffic simulation, linear capacity fit and regression calibration",
        "urban roads under incidents and cooperative vehicles",
        "simulated Beijing urban network section and Monte Carlo scenarios",
        "capacity fit, calibrated travel time and reliability outcomes",
        "vehicle-coordination transfer across facilities not established",
        "依据仿真标定，尚缺实测联网车辆和突发事件数据。",
        "联网车辆时代的 BPR 需要把协调/自动化对容量的作用显式参数化并实地验证。",
        "L11-L23; L68-L100; L102-L155", "",
    ),
    "BPRVDFV2000453": item(
        "include_core_A_original_method", "medium",
        "论文为低速城市联网车辆提出 IBPR expected travel time function，按实时速度状态分段调整 BPR 旅行时间，函数改变是路由算法的组成贡献。",
        "dynamic_time_dependent_link_performance_function",
        "dynamic_adaptive_representation; connected_autonomous_traffic; data_driven_hybrid_estimation",
        "以等待时间/平均速度划分高、中、低速状态，使 BPR 预期旅行时间对实时道路状态自适应。",
        "classical BPR and BPR-Q-learning",
        "speed-state staged IBPR plus predictive travel coefficient in reward model",
        "SUMO simulation and QL/BPR-QL/IBPR-QL comparisons",
        "connected-vehicle urban routing scenarios",
        "OpenStreetMap-based networks from four Chinese cities",
        "convergence reward and travel-time reduction",
        "multi-city simulated testing but no independent field calibration",
        "IBPR 与 reinforcement learning reward 深度绑定；需确认可独立复用为 assignment-compatible VDF。",
        "动态 BPR 应保留可解释状态修正，同时与控制算法外的旅行时间数据独立验证。",
        "L31-L37; L119-L160; L251-L298; L389-L405",
        "route_planning_coupled_dynamic_function_scope_boundary",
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
        raise ValueError("Expected fifteen unique batch-06 studies in the Core A working matrix.")
    if set(selected["review_record_id"]) != set(ANNOTATIONS):
        raise ValueError("Batch-06 annotations do not cover selected report IDs.")
    if not all(Path(path).exists() for path in selected["local_markdown_path"]):
        raise ValueError("Batch-06 requires existing Markdown full text for every record.")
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
        "# AI-assisted Core A Extraction Batch 06 Validation\n\n"
        f"- Generated: `{timestamp}`\n"
        f"- Packet rows: `{len(packet)}`; unique report IDs: `{packet['review_record_id'].nunique()}`.\n"
        "- Purpose: assess the remaining local Core A working-set reports, including signal, mixed-mode, dynamic-routing and impedance boundary records.\n"
        "- Status: `ai_full_text_extraction_recommendation_unverified`; no formal decision or PRISMA count changed.\n"
        "- Lead-reviewer confirmation columns: blank by construction.\n"
        "- Formal evidence source CSV checksums: unchanged during generation.\n\n"
        "## Recommendation Distribution\n\n"
        f"{distribution}\n\n"
        "## Boundary Notes\n\n"
        "- `BPRVDFV2000006` and `BPRVDFV2000253` appear to report closely related development of a signalised-corridor VDF/So-Stevanovic VDF and require report-linking before final model counts.\n"
        "- `BPRVDFV2000135` and `BPRVDFV2000440` contain closely aligned Sichuan-Tibet impedance/assignment contributions and require overlap adjudication.\n"
        "- `BPRVDFV2000210` uses the phrase link performance function for signal-offset delay optimisation, not an assignment-compatible VDF; it is therefore recommended outside the primary model scope.\n"
        "- Route-application reports were retained as Core A recommendations only where the text explicitly formulated a modified BPR/VDF/road-impedance function.\n",
        encoding="utf-8",
    )
    table_rows = "\n".join(
        f"| {row.review_record_id} | {row.year} | `{row.ai_recommended_evidence_layer_after_full_text_read}` | "
        f"{row.proposed_primary_structural_family or '-'} | {row.scope_risk_flag or '-'} |"
        for row in packet.itertuples(index=False)
    )
    MEMO.write_text(
        "# Core A 模型演变提取 Batch 06：AI 辅助复核备忘\n\n"
        "本批为当前本地 Core A 工作集的最后一批 Markdown 全文。筛选原则仍为：只有提出或实质改变"
        " BPR/VDF/link performance/road impedance 函数结构的报告，才可建议进入 Core A；"
        "仅在应用中调用既有函数的研究不能因标题出现 BPR 而进入主 synthesis。\n\n"
        "## 重点判断\n\n"
        "- `So-Stevanovic VDF`、信号化路段新 VDF、混合车辆/电动自行车 modified BPR、坡度修正 VDF、`VC-BPR` 与动态 `IBPR` 均有正文结构证据。\n"
        "- 两组可能重复传播或关联报告需要你在 study identity 层面确认，避免 timeline 重复计算同一模型。\n"
        "- 信号协调的 extended LPF 若仅表达 offset-delay，而不表达 assignment-compatible VDF，应保持在主范围之外。\n\n"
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
