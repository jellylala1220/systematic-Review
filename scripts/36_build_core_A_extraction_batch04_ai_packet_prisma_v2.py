#!/usr/bin/env python3
"""Build unverified AI-assisted extraction recommendations for batch 04.

This batch covers facility-specific, multiclass and speed/queue-based
impedance models already present in the working Core A matrix. It does not
modify lead-reviewer decisions or PRISMA counts.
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
PACKET = EXTRACTED / "ai_assisted_core_A_extraction_batch04_model_evolution_prisma_v2.csv"
SUMMARY = TABLES / "ai_assisted_core_A_extraction_batch04_recommendation_summary_prisma_v2.csv"
VALIDATION = LOGS / "ai_assisted_core_A_extraction_batch04_validation_prisma_v2.md"
MEMO = DRAFTS / "core_A_extraction_batch04_ai_memo_zh.md"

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
    "BPRVDFV2000130",
    "BPRVDFV2000131",
    "BPRVDFV2000132",
    "BPRVDFV2000251",
    "BPRVDFV2000004",
    "BPRVDFV2000252",
    "BPRVDFV2000259",
    "BPRVDFV2000352",
    "BPRVDFV2000588",
    "BPRVDFV2000422",
    "BPRVDFV2000817",
    "BPRVDFV2000398",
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
    "BPRVDFV2000130": item(
        "include_core_A_original_method", "medium",
        "文章明确称构建 improved BPR road impedance function，并在模型中加入交叉口密度、公交站密度与饱和度；但报告的分道路最终式主要表现为本地化 BPR 参数。",
        "bpr_power_family",
        "parameter_recalibration; road_class_facility_specific_calibration; signal_intersection_interrupted_flow",
        "以城市道路属性影响自由流时间，再保留 BPR 的 Q/C 幂项描述拥堵增量。",
        "standard BPR function for continuous-flow highway links",
        "intersection density and bus-stop density enter the free-flow component together with saturation-based BPR delay",
        "SPSS nonlinear calibration on observed urban road data",
        "urban expressway and trunk roads with interrupted flow in Dalian",
        "video-derived traffic volume and travel time from three Dalian roads",
        "correlation coefficients and significance of included factors",
        "authors claim adaptability, but no out-of-city validation is shown",
        "最终列出的道路函数压缩为不同 t0/alpha/beta 的 BPR 形式，新增因素是否可泛化需确认。",
        "城市阻抗函数需要显式表达节点和公交站影响，并区分结构扩展与单纯地方标定。",
        "L21-L29; L47-L51; L110-L178",
        "proposed_factor_extension_collapses_to_local_bpr_in_results",
    ),
    "BPRVDFV2000131": item(
        "include_core_A_original_method", "medium",
        "文章以 BPR 形式为 HOV lane 建立设施特定函数；初始模型含相邻主线 V/C，虽最终统计删去该变量，仍提出并验证了 HOV lane 专用形式。",
        "bpr_power_family",
        "road_class_facility_specific_calibration; HGV_truck_multiclass_adjustment; capacity_VOC_treatment",
        "HOV lane 旅行时间以自身及相邻主线流量-通行能力比表示，校准后得到 HOV 特定 BPR 曲线。",
        "generic freeway BPR function",
        "facility-specific HOV-lane formulation initially includes adjacent-mainline V/C interaction",
        "SPSS stepwise regression with independent-day prediction test",
        "freeway HOV lane contiguous with general-purpose lanes",
        "Caltrans PeMS five-minute HOV and mainline observations",
        "significance tests and average prediction error versus standard BPR",
        "single California site only; adjacent-flow variable removed after collinearity test",
        "最终模型近似为 HOV 本地标定 BPR；是否视作结构新模型需结合 facility-specific 纳入口径确认。",
        "专用车道函数需能够识别相邻车道干扰，并在多地点检验其可迁移性。",
        "L19-L27; L118-L156; L200-L284",
        "final_equation_reduces_to_facility_calibrated_bpr",
    ),
    "BPRVDFV2000132": item(
        "include_core_A_original_method", "high",
        "研究为混合交通三车道无分隔城市道路提出分车型、分方向 speed-volume 函数，并明确可用于 link travel time 与 traffic assignment。",
        "flow_speed_density_or_fd_derived_function",
        "HGV_truck_multiclass_adjustment; road_class_facility_specific_calibration; asymmetric_interactions",
        "各车型速度由同向和对向多车型流量共同解释，比较线性与 BPR 形式并选择最适结构。",
        "single-class total-volume and PCU/BPR speed-flow functions",
        "vehicle-class and directional volumes replace aggregate total flow",
        "field-data fitting and MAPE comparison across linear and BPR formulations",
        "three-lane two-way undivided urban road under heterogeneous traffic",
        "video and sampled travel times on a Chennai road section",
        "MAPE, R-squared and sum of squared errors",
        "local mixed traffic composition; no external facility validation",
        "最佳表现多为线性而非 BPR 形式，因此应按 assignment-compatible alternative LPF 而非 modified BPR 解释。",
        "下一代函数应把车型及对向干扰作为显式变量，而非依赖 PCU 汇总。",
        "L23-L25; L46-L62; L72-L122; L130-L167",
    ),
    "BPRVDFV2000251": item(
        "include_core_A_original_method", "high",
        "文章为城市不连续流提出 improved BPR，加入道路属性、节点阻抗和严重拥堵处理，属于对适用环境和结构的改写。",
        "capacity_queue_or_oversaturation_based_function",
        "road_class_facility_specific_calibration; signal_intersection_interrupted_flow; capacity_VOC_treatment; queue_spillback_oversaturation",
        "在城市道路 BPR 阻抗中纳入车道、限速、交叉口和公交站特征，并对严重拥堵段使用修正表达。",
        "traditional highway-based BPR function",
        "urban interrupted-flow variables and congested-state treatment added to BPR impedance",
        "case calibration and comparison with traditional BPR",
        "urban road network with interrupted and congested conditions",
        "Dalian urban road case-study observations",
        "comparison against traditional BPR and fitted impedance values",
        "authors discuss daily conversion; broader transfer not demonstrated",
        "可能与同一研究团队的 2013 factor-extension work 存在机制重叠，需核对独立贡献。",
        "城市 VDF 需在连续流幂函数之外表达节点延误和超饱和状态。",
        "L10-L12; L34-L36; L48-L66; L120-L126",
        "potential_same_research_stream_overlap_with_factor_extension",
    ),
    "BPRVDFV2000004": item(
        "include_core_A_original_method", "high",
        "论文把重型货车占比专属项分别加入 BPR 与 Akcelik 旅行时间方程，并展示明显拟合改善，是明确的车辆组成结构扩展。",
        "bpr_power_family",
        "HGV_truck_multiclass_adjustment; parameter_recalibration; capacity_VOC_treatment; simulation_based_calibration",
        "传统 BPR 和 Akcelik 旅行时间函数附加 heavy-truck percentage 非线性项，用以表示 PCE 无法覆盖的干扰。",
        "standard BPR and Akcelik time-dependent travel-time equations",
        "exclusive heavy-truck proportion term added after baseline parameter calibration",
        "AIMSUN calibrated to I-80 trajectories followed by nonlinear regression",
        "freeway heavy traffic at level of service E",
        "NGSIM I-80 trajectories and AIMSUN scenarios with heavy trucks up to 30 percent",
        "adjusted R-squared improvement and parameter significance",
        "tests BPR limitation under congestion and repeats modification on Akcelik form",
        "结构通过微观模拟扩展高货车比例场景，实地高占比验证不足。",
        "车辆组成不能仅由 PCE 折算，VDF 需要显式的重型车辆影响项。",
        "L16-L18; L38-L40; L286-L389; L467-L486",
    ),
    "BPRVDFV2000252": item(
        "include_core_A_original_method", "high",
        "文章虽以 freight OD estimation 为应用背景，但提出将货运流与客运背景流分别写入乘法 BPR 项的新阻抗函数，并比较传统 BPR。",
        "bpr_power_family",
        "HGV_truck_multiclass_adjustment; capacity_VOC_treatment; road_class_facility_specific_calibration",
        "货车旅行时间为货运 V/C 幂项与客车背景流 V/C 幂项的乘积，以表达不同车辆相互阻抗。",
        "aggregate-vehicle BPR function",
        "separate freight-flow and passenger-background-flow BPR multipliers with distinct parameters",
        "least-squares/SPSS calibration and road-class case comparison",
        "urban expressway, trunk and secondary roads carrying freight and passenger traffic",
        "road-flow, speed and capacity data used in numerical urban freight example",
        "calibrated parameter comparison with traditional BPR",
        "different road-type parameter sets reported, but practical deployment requires further study",
        "案例假设忽略交叉口延误并以货运 OD 为目的；核心身份只来自独立函数式而非应用场景。",
        "多类别 VDF 应明确区分背景客流与目标货流的阻抗贡献。",
        "L10-L12; L58-L76; L86-L126; L169-L225",
    ),
    "BPRVDFV2000259": item(
        "include_core_B_method_evidence", "high",
        "论文的 volume-delay function 直接采用先前研究给定参数的 revised BPR；新开发部分是信号转向延误函数，不是新的 BPR/VDF 链路形式。",
        "",
        "signal_intersection_interrupted_flow; assignment_validation; parameter_reuse",
        "既有 revised BPR 用于路段，uniform/random/overflow 模型新建 turn-penalty functions 以校准网络分配。",
        "previously calibrated revised BPR function",
        "turn-penalty functions are developed; link VDF structure and alpha/beta are reused",
        "traffic assignment calibration using surveyed intersection flow and signal phasing",
        "small urban road network with fourteen signalised intersections in Malaysia",
        "morning/evening observed turning and link volumes",
        "R-squared and assigned-volume prediction accuracy",
        "turn penalties demonstrate local intersection value but do not validate a new link VDF family",
        "标题覆盖 delay functions，但不能将节点函数贡献误计为 BPR/VDF 新模型。",
        "阻抗综合可联合 link VDF 与 node delay，但主演变证据应区分二者来源。",
        "L46-L70; L84-L122; L144-L197",
        "new_turn_penalty_but_reused_link_vdf",
    ),
    "BPRVDFV2000352": item(
        "include_core_A_original_method", "high",
        "研究提出 dual traffic network，并明确将行人密度和车道宽度因子加入 IBPR link-delay model，同时构造与转向匹配的 IHCM。",
        "bpr_power_family",
        "signal_intersection_interrupted_flow; road_class_facility_specific_calibration; pedestrian_or_nonmotorised_adjustment",
        "IBPR 以限速、路段长度、行人密度和车道宽度修正路段延误，DTN/IHCM 另表达节点转向延误。",
        "original BPR plus HCM intersection-delay model",
        "pedestrian and lane-width adjustment factors in BPR link delay with separate turning-case intersection component",
        "comparison with original delay models and Changzhou experiment",
        "urban network with links, intersections and pedestrian effects",
        "field/source data and urban district application in Changzhou",
        "error comparison, especially at higher saturation",
        "authors claim portability, but omit parking, non-motor traffic and unsignalised intersections",
        "整套框架含 travel time estimation 应用，但 IBPR 本身提供了明确路段函数结构贡献。",
        "下一代城市阻抗函数应模块化连接路段拥堵、节点转向和侧向干扰。",
        "L8-L10; L24-L32; L50-L131; L196-L259",
    ),
    "BPRVDFV2000588": item(
        "include_core_A_original_method", "high",
        "研究提出三种面向相邻 HOV lane 与一般车道交互的 link performance functions，以独立数据验证并优于传统 BPR。",
        "bpr_power_family",
        "road_class_facility_specific_calibration; HGV_truck_multiclass_adjustment; capacity_VOC_treatment",
        "HOV 和相邻主线的 V/C 以乘法或加法进入 BPR 型旅行时间/速度函数，其中非线性加法式表现最好。",
        "traditional BPR for generic motor lanes",
        "HOV-specific and mainline-interaction V/C terms added through alternative functional forms",
        "linear regression and sequential quadratic programming with held-out site evaluation",
        "contiguous freeway HOV lanes adjacent to general motor lanes",
        "Caltrans PeMS observations across seven sites",
        "adjusted R-squared, statistical tests and held-out mean estimation error",
        "held-out sites give initial transfer evidence within the same facility type",
        "设施类型局限于无隔离连续 HOV lane；事故、地形与天气尚未进入模型。",
        "设施专用 VDF 可通过相邻交通交互结构提升解释与预测性能。",
        "L19-L21; L38-L40; L185-L231; L335-L383",
    ),
    "BPRVDFV2000422": item(
        "include_core_A_original_method", "medium",
        "文章提出 SIF，把 BPR 的流量项替换为速度信息并将交叉口排队延误叠加到路段阻抗；函数结构明确，但不再是严格 VDF。",
        "data_driven_or_hybrid_impedance_function",
        "signal_intersection_interrupted_flow; queue_spillback_oversaturation; data_driven_hybrid_estimation",
        "道路分为自由驾驶和交叉口排队部分，自由段采用速度比 BPR 变形，排队段由轨迹 stay point 估计。",
        "flow-based BPR function and theoretical intersection-delay model",
        "speed ratio replaces q/c and queue-length/signal-delay component is appended",
        "trajectory-based stay-point detection with train/test prediction",
        "urban roads with downstream signal queues",
        "Shanghai taxi GPS trajectories across ten roads",
        "MAE, RMSE, R-squared and prediction accuracy threshold",
        "cross-road test design considered, but no direct benchmark with flow VDF",
        "模型明确独立于 traffic flow，是否满足交通分配中的 VDF 数学条件需要人工确认。",
        "数据可得性推动速度/排队型阻抗，但必须检验其 assignment compatibility。",
        "L31-L34; L75-L96; L126-L196; L198-L228",
        "speed_based_impedance_not_strict_volume_delay_function",
    ),
    "BPRVDFV2000817": item(
        "include_core_A_original_method", "high",
        "博士论文明确以交通分配 VDF 为目标，提出基于累积车辆到达、点队列和 Newell 多项式的拥堵旅行时间函数，并验证其 VDF 条件。",
        "capacity_queue_or_oversaturation_based_function",
        "queue_spillback_oversaturation; capacity_VOC_treatment; dynamic_adaptive_representation; fundamental_diagram",
        "由瓶颈队列形成和消散边界导出二次多项式旅行时间函数，以描述 BPR 不能捕捉的超饱和队列演化。",
        "BPR volume-delay function",
        "queue-based polynomial relation replaces static average V/C delay under congested bottlenecks",
        "Newell-based traffic-state and queue derivation with Phoenix field-data calibration/validation",
        "freeway corridor bottlenecks under oversaturation",
        "year-round Phoenix loop-detector speed and count data",
        "field/BPR/new-method travel time comparison and R-squared validation",
        "designed for incorporation in assignment and tests VDF requirements",
        "论文形式为 dissertation，模型的独立同行评议传播和更广路网验证仍需记录。",
        "超饱和 VDF 应从排队动力学与可观测数据推导，而非延伸静态 BPR 曲线。",
        "L40-L46; L352-L360; L386-L418; L452-L506",
    ),
    "BPRVDFV2000398": item(
        "include_core_A_original_method", "medium",
        "文章提出 FTD，将速度比 BPR 变形与事故/施工/信号排队时间合并；其机制与 2019 SIF 高度相近，独立模型贡献需确认。",
        "data_driven_or_hybrid_impedance_function",
        "signal_intersection_interrupted_flow; queue_spillback_oversaturation; data_driven_hybrid_estimation; road_condition_adjustment",
        "自由流段由基站轨迹时间戳和速度比 BPR 项表示，拥堵段由缺陷与信号排队概率项累计。",
        "traditional flow-based BPR function",
        "flow-independent velocity/trajectory representation plus congestion-cause queuing components",
        "trajectory tracking formulation and simulation illustration",
        "urban road segments affected by signals, accidents or maintenance",
        "mobile-phone signalling/base-station trajectories and simulated road illustration",
        "graphical simulation check; no robust comparative performance statistic reported",
        "not directly benchmarked against flow VDF and assignment properties not evaluated",
        "函数内容与 `BPRVDFV2000422` 的 SIF 模型近似衍生关系明显，不能未审计即视为新的演变节点。",
        "下一代混合阻抗函数应报告原创机制、对比基线及均衡分配兼容性。",
        "L16-L28; L35-L65; L82-L133; L135-L162",
        "possible_derivative_of_2019_sif_and_assignment_compatibility_unconfirmed",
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
        raise ValueError("Expected twelve unique batch-04 studies in the Core A working matrix.")
    if set(selected["review_record_id"]) != set(ANNOTATIONS):
        raise ValueError("Batch-04 annotations do not cover selected report IDs.")
    if not all(Path(path).exists() for path in selected["local_markdown_path"]):
        raise ValueError("Batch-04 requires existing Markdown full text for every record.")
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
        "# AI-assisted Core A Extraction Batch 04 Validation\n\n"
        f"- Generated: `{timestamp}`\n"
        f"- Packet rows: `{len(packet)}`; unique report IDs: `{packet['review_record_id'].nunique()}`.\n"
        "- Purpose: evaluate facility-specific, multiclass and speed/queue-based impedance reports under the strict Core A rule.\n"
        "- Status: `ai_full_text_extraction_recommendation_unverified`; no formal decision or PRISMA count changed.\n"
        "- Lead-reviewer confirmation columns: blank by construction.\n"
        "- Formal evidence source CSV checksums: unchanged during generation.\n\n"
        "## Recommendation Distribution\n\n"
        f"{distribution}\n\n"
        "## Boundary Notes\n\n"
        "- `BPRVDFV2000259` uses an existing revised BPR for link VDF; its new work is intersection turn-penalty modelling, so it is not recommended as primary model-evolution evidence.\n"
        "- `BPRVDFV2000130` and `BPRVDFV2000131` propose facility/context adjustments but partly collapse to locally calibrated BPR equations; retain Core A only if this level of structural extension meets the lead reviewer's rule.\n"
        "- `BPRVDFV2000422` and `BPRVDFV2000398` replace traffic-flow input with speed/trajectory-based queue terms; they require assignment-compatibility and derivative-method audit.\n",
        encoding="utf-8",
    )
    lines = "\n".join(
        f"| {row.review_record_id} | {row.year} | `{row.ai_recommended_evidence_layer_after_full_text_read}` | "
        f"{row.proposed_primary_structural_family or '-'} | {row.scope_risk_flag or '-'} |"
        for row in packet.itertuples(index=False)
    )
    MEMO.write_text(
        "# Core A 模型演变提取 Batch 04：AI 辅助复核备忘\n\n"
        "本批处理设施适配、多车型与速度/排队型阻抗全文。判定原则仍是：只有提出或实质改写"
        " assignment-compatible BPR/VDF/link performance/road impedance 函数的研究，才支持主演变叙述。所有建议等待 lead reviewer 确认。\n\n"
        "## 初步判断\n\n"
        "- HOV 专用函数、车型交互/货客分离函数和 IBPR 城市路段模型给出了可识别的结构扩展。\n"
        "- 既有 VDF 配合新 turn-penalty 的网络分配论文不应自动留在 Core A。\n"
        "- SIF/FTD 代表由流量型 VDF 转向轨迹和排队型阻抗的可能方向，但需要确认交通分配兼容性以及二者是否为独立贡献。\n\n"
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
