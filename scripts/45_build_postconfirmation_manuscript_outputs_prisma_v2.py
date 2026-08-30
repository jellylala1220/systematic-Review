#!/usr/bin/env python3
"""Build post-confirmation manuscript tables and figures from confirmed evidence.

This script is intentionally downstream of the lead-reviewer gate. It does not
alter screening decisions or the confirmation master. It creates synthesis
artifacts only from gate-emitted registers and the reconciled retrieval logs.
"""

from __future__ import annotations

import csv
import html
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
EXTRACTED = ROOT / "data" / "extracted" / "prisma_v2"
PROCESSED = ROOT / "data" / "processed" / "prisma_v2"
TABLES = ROOT / "outputs" / "tables" / "prisma_v2"
FIGURES = ROOT / "outputs" / "figures" / "prisma_v2"
LOGS = ROOT / "outputs" / "logs" / "prisma_v2"

CORE = EXTRACTED / "validated_core_A_extraction_matrix_lead_confirmed_prisma_v2.csv"
SUPPORT = EXTRACTED / "supporting_evidence_register_lead_confirmed_core_B_secondary_contextual_prisma_v2.csv"
REGISTER = EXTRACTED / "merged_full_text_assessment_register_lead_confirmed_prisma_v2.csv"
FINAL_COUNTS = TABLES / "prisma_full_text_final_counts_after_lead_confirmation_prisma_v2.csv"
NOT_RETRIEVED = PROCESSED / "reports_not_retrieved_prisma_v2.csv"
LANGUAGE = PROCESSED / "language_exclusions_prisma_v2.csv"
MANUAL_DEDUP = PROCESSED / "deduplicated_records_manual.csv"

FLOW_TABLE = TABLES / "figure1_prisma_flow_counts_lead_confirmed_prisma_v2.csv"
PICOS_TABLE = TABLES / "table1_adapted_picos_and_evidence_layers_prisma_v2.csv"
FAMILY_TABLE = TABLES / "table2_structural_taxonomy_lead_confirmed_prisma_v2.csv"
COMPARISON_TABLE = TABLES / "tableS2_environment_data_factor_metric_matrix_lead_confirmed_prisma_v2.csv"
TIMELINE_DATA = TABLES / "figure2_core_A_structural_evolution_timeline_data_prisma_v2.csv"
TAG_SUMMARY = TABLES / "core_A_cross_cutting_tag_summary_lead_confirmed_prisma_v2.csv"
SUPPLEMENTARY_CORE_A_TABLE = TABLES / "tableS1_confirmed_core_A_study_inventory_prisma_v2.csv"
TAG_MAPPING = LOGS / "core_A_cross_cutting_tag_standardisation_mapping_prisma_v2.csv"
VALIDATION = LOGS / "postconfirmation_manuscript_outputs_validation_prisma_v2.md"
FIGURE1 = FIGURES / "figure1_prisma_flow_final_lead_confirmed_prisma_v2.svg"
FIGURE2 = FIGURES / "figure2_core_A_structural_evolution_timeline_prisma_v2.svg"
FIGURE3 = FIGURES / "figure3_next_generation_bpr_vdf_framework_prisma_v2.svg"

CORE_A = "include_core_A_original_method"
FAMILY_ORDER = [
    "bpr_power_family",
    "alternative_static_analytic_vdf",
    "flow_speed_density_or_fd_derived_function",
    "capacity_queue_or_oversaturation_based_function",
    "stochastic_reliability_uncertainty_embedded_function",
    "dynamic_time_dependent_link_performance_function",
    "data_driven_or_hybrid_impedance_function",
]
FAMILY_SHORT = {
    "bpr_power_family": "BPR power modifications",
    "alternative_static_analytic_vdf": "Alternative static analytic VDF",
    "flow_speed_density_or_fd_derived_function": "Flow-speed-density / FD-derived",
    "capacity_queue_or_oversaturation_based_function": "Capacity / queue / oversaturation",
    "stochastic_reliability_uncertainty_embedded_function": "Stochastic / reliability / uncertainty",
    "dynamic_time_dependent_link_performance_function": "Dynamic / time-dependent",
    "data_driven_or_hybrid_impedance_function": "Data-driven / hybrid impedance",
}
FAMILY_COLOUR = {
    "bpr_power_family": "#145A7A",
    "alternative_static_analytic_vdf": "#C65D29",
    "flow_speed_density_or_fd_derived_function": "#2E7D5A",
    "capacity_queue_or_oversaturation_based_function": "#9B3F54",
    "stochastic_reliability_uncertainty_embedded_function": "#6B4C9A",
    "dynamic_time_dependent_link_performance_function": "#AF7A12",
    "data_driven_or_hybrid_impedance_function": "#317A88",
}


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def write_rows(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError(f"No rows supplied for {path}")
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def load_and_validate() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    core = pd.read_csv(CORE, keep_default_na=False)
    support = pd.read_csv(SUPPORT, keep_default_na=False)
    register = pd.read_csv(REGISTER, keep_default_na=False)
    final_counts = pd.read_csv(FINAL_COUNTS, keep_default_na=False)
    counted = register[register["count_in_unique_assessed_studies"] == "yes"]
    observed = dict(
        zip(
            final_counts["final_full_text_evidence_layer"],
            final_counts["unique_study_identities"],
        )
    )
    expected = {
        "include_core_A_original_method": 56,
        "include_core_B_method_evidence": 81,
        "structured_secondary": 11,
        "contextual_background": 19,
        "exclude_application_only": 31,
        "exclude_out_of_scope": 24,
        "excluded_language": 15,
    }
    if observed != expected:
        raise ValueError(f"Unexpected final evidence-layer counts: {observed}")
    if len(core) != 56 or len(support) != 111 or len(register) != 241 or len(counted) != 237:
        raise ValueError("Gate-emitted evidence artifacts do not match the confirmed manuscript basis.")
    if set(core["lead_reviewer_confirmed_primary_structural_family"]) - set(FAMILY_ORDER):
        raise ValueError("Core A includes an unresolved structural-family value.")
    if core["local_markdown_path"].str.strip().eq("").any():
        raise ValueError("Every confirmed Core A study must have a local Markdown evidence path.")
    missing_paths = [
        path for path in core["local_markdown_path"] if not Path(path).exists()
    ]
    if missing_paths:
        raise FileNotFoundError(f"Missing Core A Markdown evidence paths: {missing_paths[:3]}")
    return core, support, register, counted


def build_flow_table(register: pd.DataFrame, counted: pd.DataFrame) -> list[dict[str, object]]:
    main_assessed = int((register["identification_route"] == "main_database_search").sum())
    supp_assessed = int((register["identification_route"] == "supplementary_recovery").sum())
    not_retrieved = pd.read_csv(NOT_RETRIEVED, keep_default_na=False)
    manual = pd.read_csv(MANUAL_DEDUP, keep_default_na=False)
    assessed_ids = set(register["review_record_id"])
    remaining_not_retrieved = not_retrieved[
        ~not_retrieved["review_record_id"].isin(assessed_ids)
    ]
    main_ids = set(manual["review_record_id"])
    main_not_retrieved = int(remaining_not_retrieved["review_record_id"].isin(main_ids).sum())
    supp_not_retrieved = len(remaining_not_retrieved) - main_not_retrieved
    language = pd.read_csv(LANGUAGE, keep_default_na=False)
    pre_assessment_language = language[~language["review_record_id"].isin(assessed_ids)]
    pre_assessment_language_main = int(pre_assessment_language["review_record_id"].isin(main_ids).sum())
    pre_assessment_language_supp = len(pre_assessment_language) - pre_assessment_language_main
    main_reports_sought = main_assessed + main_not_retrieved
    main_screen_excluded = 1362 - main_reports_sought
    supp_reports_sought = supp_assessed + supp_not_retrieved
    rows = [
        {
            "prisma_stage": "records_identified_main_databases",
            "main_database_route": 2367,
            "supplementary_route": "",
            "combined_if_applicable": "",
            "interpretation": "Twenty formal query exports from five databases; search completed 21 May 2026.",
        },
        {
            "prisma_stage": "duplicate_records_removed_main_databases",
            "main_database_route": 1005,
            "supplementary_route": "",
            "combined_if_applicable": "",
            "interpretation": "DOI-first and normalised title-year deduplication.",
        },
        {
            "prisma_stage": "records_screened_main_databases",
            "main_database_route": 1362,
            "supplementary_route": "",
            "combined_if_applicable": "",
            "interpretation": "Unique main-database records screened against the BPR/VDF model-contribution boundary.",
        },
        {
            "prisma_stage": "records_excluded_before_report_retrieval_main",
            "main_database_route": main_screen_excluded,
            "supplementary_route": "",
            "combined_if_applicable": "",
            "interpretation": "Records not advanced to requested full-text report retrieval.",
        },
        {
            "prisma_stage": "reports_sought_for_retrieval",
            "main_database_route": main_reports_sought,
            "supplementary_route": supp_reports_sought,
            "combined_if_applicable": main_reports_sought + supp_reports_sought,
            "interpretation": "Supplementary recovery remains separate; the known non-English record outside assessment was already present in the main deduplicated set.",
        },
        {
            "prisma_stage": "reports_not_retrieved",
            "main_database_route": main_not_retrieved,
            "supplementary_route": supp_not_retrieved,
            "combined_if_applicable": len(remaining_not_retrieved),
            "interpretation": "Previously missing local files read online are not counted here; only unsuperseded retrieval failures remain.",
        },
        {
            "prisma_stage": "known_non_english_record_excluded_before_full_text_assessment_within_main_screen_exclusions",
            "main_database_route": pre_assessment_language_main,
            "supplementary_route": pre_assessment_language_supp,
            "combined_if_applicable": len(pre_assessment_language),
            "interpretation": "Reason subset within main pre-retrieval exclusions; recorded for transparency and not additive to full-text study identities.",
        },
        {
            "prisma_stage": "reports_assessed_for_eligibility",
            "main_database_route": main_assessed,
            "supplementary_route": supp_assessed,
            "combined_if_applicable": len(register),
            "interpretation": "Lead-reviewer online/local full-text assessed report records.",
        },
        {
            "prisma_stage": "duplicate_report_copies_not_counted_as_studies",
            "main_database_route": int(
                (
                    (register["identification_route"] == "main_database_search")
                    & (register["count_in_unique_assessed_studies"] != "yes")
                ).sum()
            ),
            "supplementary_route": int(
                (
                    (register["identification_route"] == "supplementary_recovery")
                    & (register["count_in_unique_assessed_studies"] != "yes")
                ).sum()
            ),
            "combined_if_applicable": len(register) - len(counted),
            "interpretation": "Confirmed copies retained in the audit trail only.",
        },
        {
            "prisma_stage": "unique_full_text_study_identities_classified",
            "main_database_route": int(
                ((counted["identification_route"] == "main_database_search")).sum()
            ),
            "supplementary_route": int(
                ((counted["identification_route"] == "supplementary_recovery")).sum()
            ),
            "combined_if_applicable": len(counted),
            "interpretation": "Unique study identities after report-level duplicate handling.",
        },
    ]
    layers = [
        ("include_core_A_original_method", "Primary model-evolution synthesis."),
        ("include_core_B_method_evidence", "Retained supporting method evidence; not counted as new model origin."),
        ("structured_secondary", "Retained descriptive evidence; not primary synthesis."),
        ("contextual_background", "Retained for history and positioning only."),
        ("exclude_application_only", "Excluded: existing function used without model-development contribution."),
        ("exclude_out_of_scope", "Excluded: no qualifying assignment-compatible model development."),
        ("excluded_language", "Excluded under the English-language protocol boundary."),
    ]
    for layer, interpretation in layers:
        r = counted[counted["protocol_adjudicated_evidence_layer"] == layer]
        rows.append(
            {
                "prisma_stage": layer,
                "main_database_route": int((r["identification_route"] == "main_database_search").sum()),
                "supplementary_route": int((r["identification_route"] == "supplementary_recovery").sum()),
                "combined_if_applicable": len(r),
                "interpretation": interpretation,
            }
        )
    return rows


def build_family_table(core: pd.DataFrame) -> list[dict[str, object]]:
    narrative = {
        "bpr_power_family": (
            "Retains a BPR-type power relation while modifying parameters or variables.",
            "Vehicle composition, facility type, geometry, interrupted-flow factors and road condition enter the BPR representation.",
            "Counts/speeds, GPS, simulation-assisted fitting and facility observations.",
            "Most direct route for planning implementation, but often calibrated within limited facility contexts.",
            "Provide an interpretable context layer above the baseline impedance kernel.",
        ),
        "alternative_static_analytic_vdf": (
            "Replaces or reformulates the static analytic curve while preserving assignment use.",
            "Conical/Davidson-type shapes and signalised-link variants address steepness, capacity-region behaviour or interrupted flow.",
            "Analytic properties, implementation comparison and selected corridor calibration.",
            "Analytic properties are explicit; transfer beyond the demonstrated facility or corridor remains uneven.",
            "Retain well-behaved analytic kernels as transparent benchmarks for richer functions.",
        ),
        "flow_speed_density_or_fd_derived_function": (
            "Derives impedance from traffic-flow relations rather than adopting fixed BPR volume terms.",
            "Density, speed-volume or fundamental-diagram state information defines congestion and capacity response.",
            "Road-class observations, detectors, simulation and two-corridor comparisons.",
            "Improves traffic-state interpretation but needs cross-facility calibration and assignment-property checking.",
            "Represent state explicitly where a fixed V/C denominator cannot describe congestion.",
        ),
        "capacity_queue_or_oversaturation_based_function": (
            "Represents binding capacity, residual queues, spillback or oversaturated demand.",
            "Travel time is generated from queuing, bottleneck discharge or demand-delay mechanisms beyond conventional V/C.",
            "Bottleneck observations, detector data, scenario testing and analytical networks.",
            "Targets a central BPR weakness; network propagation and practical calibration remain demanding.",
            "Distinguish demand, discharge and residual queue in oversaturated assignment.",
        ),
        "stochastic_reliability_uncertainty_embedded_function": (
            "Embeds supply, demand, travel-time or environmental uncertainty into impedance.",
            "Weather-scaled capacity, reliability terms, travel-time uncertainty or probabilistic capacity modifies cost.",
            "Weather/event classes, floating-car observations, scenarios and likelihood or nonlinear fitting.",
            "Addresses variability directly but depends on sufficient observations and defensible probability assumptions.",
            "Attach an interpretable uncertainty layer to state- and context-responsive cost.",
        ),
        "dynamic_time_dependent_link_performance_function": (
            "Updates link impedance by time period or traffic state.",
            "Kinematic-wave, rolling-horizon or adaptive representations track congestion development.",
            "Analytical derivation, corridor time series and simulation-supported calibration.",
            "Suitable for temporally changing operations, with limited evidence on scalable network-wide deployment.",
            "Evaluate time-consistent impedance within stable network loading procedures.",
        ),
        "data_driven_or_hybrid_impedance_function": (
            "Uses rich data or learning methods while retaining an interpretable link-cost layer.",
            "Trajectories, neural capacity modules or flexible fitted forms augment or approximate BPR/LPF structure.",
            "Trajectory data, simulation training sets and field-based flexible regression.",
            "Offers contextual responsiveness, but assignment-compatible shape and external validation require scrutiny.",
            "Use data-supported estimation subject to monotonicity, transfer and convergence constraints.",
        ),
    }
    examples = {
        "bpr_power_family": "BPRVDFV2001016; BPRVDFV2000545; BPRVDFV2000431; BPRVDFV2000256",
        "alternative_static_analytic_vdf": "BPRVDFV2000479; EXTBPR0003; BPRVDFV2000006; BPRVDFV2000253",
        "flow_speed_density_or_fd_derived_function": "BPRVDFV2000826; BPRVDFV2000239; BPRVDFV2000257",
        "capacity_queue_or_oversaturation_based_function": "BPRVDFV2001230; BPRVDFV2000817; BPRVDFV2000451; EXTBPR0007",
        "stochastic_reliability_uncertainty_embedded_function": "BPRVDFV2001043; BPRVDFV2000447; BPRVDFV2000292; EXTBPR0006",
        "dynamic_time_dependent_link_performance_function": "SUPP000686; BPRVDFV2000443; BPRVDFV2000453",
        "data_driven_or_hybrid_impedance_function": "BPRVDFV2000422; BPRVDFV2000375; BPRVDFV2000065",
    }
    rows = []
    for family in FAMILY_ORDER:
        g = core[core["lead_reviewer_confirmed_primary_structural_family"] == family]
        issue, mechanism, evidence, constraint, implication = narrative[family]
        rows.append(
            {
                "structural_family": family,
                "display_label": FAMILY_SHORT[family],
                "confirmed_core_A_studies": len(g),
                "year_range": f"{int(g['year'].min())}-{int(g['year'].max())}",
                "core_mechanism": issue,
                "what_changes_relative_to_baseline_bpr": mechanism,
                "typical_evidence": evidence,
                "main_limitation": constraint,
                "implication_for_next_generation_vdf": implication,
                "illustrative_confirmed_study_ids": examples[family],
            }
        )
    return rows


def build_picos_table(flow_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    flow = {row["prisma_stage"]: row for row in flow_rows}
    main_identified = flow["records_identified_main_databases"]["main_database_route"]
    duplicate_removed = flow["duplicate_records_removed_main_databases"]["main_database_route"]
    screened = flow["records_screened_main_databases"]["main_database_route"]
    reports_assessed = flow["reports_assessed_for_eligibility"]["combined_if_applicable"]
    main_assessed = flow["reports_assessed_for_eligibility"]["main_database_route"]
    supp_assessed = flow["reports_assessed_for_eligibility"]["supplementary_route"]
    duplicate_reports = flow["duplicate_report_copies_not_counted_as_studies"]["combined_if_applicable"]
    identities = flow["unique_full_text_study_identities_classified"]["combined_if_applicable"]
    core_a = flow[CORE_A]["combined_if_applicable"]
    return [
        {
            "element": "Population / Context",
            "operational_definition": "Road links or road networks used for traffic assignment, link impedance or assignment-compatible link travel-time modelling.",
        },
        {
            "element": "Intervention / Phenomenon",
            "operational_definition": "New or substantively modified BPR/VDF/link performance/road impedance function or modelling framework.",
        },
        {
            "element": "Comparator",
            "operational_definition": "Conventional BPR, alternative VDF families, baseline calibrated functions or theoretical benchmark models.",
        },
        {
            "element": "Outcomes",
            "operational_definition": "Function form, parameters/variables, capacity or VOC treatment, validation, transferability, environmental applicability and limitations.",
        },
        {
            "element": "Study design",
            "operational_definition": "Original road-traffic function-development studies; supporting method evidence and contextual sources retained separately.",
        },
        {
            "element": "Primary synthesis",
            "operational_definition": "Confirmed include_core_A_original_method studies only.",
        },
        {
            "element": "Supporting layers",
            "operational_definition": "Core B for validation/comparison; structured secondary for descriptive comparison; contextual sources for history only.",
        },
        {
            "element": "PRISMA main identification",
            "operational_definition": f"Formal database search on 21 May 2026 identified {main_identified} records from five databases.",
        },
        {
            "element": "PRISMA main screening",
            "operational_definition": f"After {duplicate_removed} duplicates were removed, {screened} unique main-database records were screened.",
        },
        {
            "element": "PRISMA report assessment",
            "operational_definition": f"{reports_assessed} full-text reports were assessed: {main_assessed} through the main-database route and {supp_assessed} through documented supplementary recovery.",
        },
        {
            "element": "PRISMA study identity resolution",
            "operational_definition": f"{duplicate_reports} duplicate report copies were retained for audit but not counted separately, leaving {identities} unique study identities classified.",
        },
        {
            "element": "PRISMA primary synthesis",
            "operational_definition": f"Lead-reviewer-confirmed Core A original/model-development studies n={core_a}; supporting evidence retained separately.",
        },
    ]


def build_comparison_table(core: pd.DataFrame) -> list[dict[str, object]]:
    dimensions = {
        "bpr_power_family": (
            "Freeways, arterials, HOV lanes, rural two-lane roads and mixed urban links",
            "Field counts/travel times, GPS, microsimulation and facility observations",
            "Vehicle class/truck proportion; geometry; signals; non-motorised interaction",
            "Regression, local BPR fitting and simulation-assisted calibration",
            "Fit statistics and limited within-facility validation",
        ),
        "alternative_static_analytic_vdf": (
            "Static assignment networks, motorways and signalised arterials",
            "Analytic derivation, ideal-type manual data and corridor observations",
            "Curve shape, steepness, capacity-region and signalised-link V/C",
            "Property checking and least-squares calibration",
            "Convergence/properties, RMSE and R-squared; corridor transfer remains limited",
        ),
        "flow_speed_density_or_fd_derived_function": (
            "Highways, mixed urban roads and congested freeway corridors",
            "HPMS/HCM sources, observations, simulation and corridor detector data",
            "Density, FD state, vehicle-class flow and capacity treatment",
            "Road-class fitting or practical FD calibration",
            "Fit/MAPE/RMSE and two-corridor comparisons",
        ),
        "capacity_queue_or_oversaturation_based_function": (
            "Bottlenecks, oversaturated corridors, disrupted arterials and mixed traffic",
            "Counts/speeds, detector data, simulation and analytical networks",
            "Queues, spillback, discharge, blockage and residual demand",
            "Queue derivation, bottleneck calibration and scenario testing",
            "Travel-time fit/state reproduction; network propagation remains limited",
        ),
        "stochastic_reliability_uncertainty_embedded_function": (
            "Adverse weather, disruptions, heterogeneous urban flow and reliability settings",
            "Observed/simulated travel times, rainfall/snow categories and network scenarios",
            "Random capacity, TTU, weather severity, failure risk and coordination",
            "Stochastic formulation, nonlinear fitting or maximum likelihood",
            "Reliability/fit/sensitivity evidence; transfer and sample adequacy remain concerns",
        ),
        "dynamic_time_dependent_link_performance_function": (
            "Dynamic loading, oversaturated bottlenecks and connected-vehicle routing",
            "Analytical links, corridor observations and simulation",
            "Time-dependent demand/discharge, queues and adaptive traffic states",
            "Recursive, rolling-horizon or simulation-supported calibration",
            "Dynamic fit and scenario results; network-wide external validation limited",
        ),
        "data_driven_or_hybrid_impedance_function": (
            "Urban signalised roads, capacity inference and operational routing settings",
            "Trajectories, simulated training sets and field observations",
            "Learned capacity/parameters, flexible splines and trajectory queue terms",
            "Learning or flexible regression constrained by an impedance representation",
            "Prediction/fit metrics; monotonicity and transfer are not consistently tested",
        ),
    }
    rows = []
    for family in FAMILY_ORDER:
        g = core[core["lead_reviewer_confirmed_primary_structural_family"] == family]
        vals = dimensions[family]
        rows.append(
            {
                "structural_family": FAMILY_SHORT[family],
                "n_core_A": len(g),
                "road_environment_or_regime": vals[0],
                "data_application": vals[1],
                "modified_factors": vals[2],
                "calibration_or_estimation": vals[3],
                "evaluation_and_transferability": vals[4],
                "confirmed_study_ids": "; ".join(g.sort_values("year")["review_record_id"]),
            }
        )
    return rows


TAG_NORMALISATION = {
    "HGV_truck_multiclass_adjustment": "vehicle_class_or_HGV_adjustment",
    "multiclass_adjustment": "vehicle_class_or_HGV_adjustment",
    "capacity_treatment": "capacity_VOC_treatment",
    "facility_specific_calibration": "road_class_facility_specific_calibration",
    "weather_or_road_condition_adjustment": "weather_road_condition_adjustment",
    "road_condition_adjustment": "weather_road_condition_adjustment",
    "weather_or_disruption_proxy": "weather_road_condition_adjustment",
    "data_driven_calibration": "data_driven_hybrid_estimation",
}


def build_tags(core: pd.DataFrame) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    count = Counter()
    mapping_rows = []
    for _, row in core.iterrows():
        raw_tags = [
            tag.strip()
            for tag in str(row["lead_reviewer_confirmed_cross_cutting_tags"]).split(";")
            if tag.strip()
        ]
        standard_tags = set()
        for raw in raw_tags:
            standard = TAG_NORMALISATION.get(raw, raw)
            standard_tags.add(standard)
            mapping_rows.append(
                {
                    "review_record_id": row["review_record_id"],
                    "raw_confirmed_tag": raw,
                    "standardised_synthesis_tag": standard,
                    "mapping_basis": "synonym_normalisation_only_no_evidence_layer_change",
                }
            )
        count.update(standard_tags)
    summary = [
        {"standardised_cross_cutting_tag": tag, "core_A_study_count": n}
        for tag, n in count.most_common()
    ]
    return summary, mapping_rows


def build_supplementary_core_a_inventory(core: pd.DataFrame) -> list[dict[str, object]]:
    rows = []
    ordered = core.sort_values(["year", "review_record_id"]).reset_index(drop=True)
    for position, (_, row) in enumerate(ordered.iterrows(), start=1):
        rows.append(
            {
                "table_s1_order": position,
                "review_record_id": row["review_record_id"],
                "authors": row["authors"],
                "year": row["year"],
                "title": row["title"],
                "venue": row["venue"],
                "doi": row["doi"],
                "identification_route": row["identification_route"],
                "primary_structural_family": row["lead_reviewer_confirmed_primary_structural_family"],
                "confirmed_cross_cutting_tags": row["lead_reviewer_confirmed_cross_cutting_tags"],
                "lead_reviewer_evidence_layer": row["lead_reviewer_final_evidence_layer"],
                "full_text_access_mode": row["full_text_access_mode"],
                "evidence_audit_record": row["review_record_id"],
                "confirmation_status": row["confirmation_status"],
            }
        )
    return rows


def build_timeline(core: pd.DataFrame) -> list[dict[str, object]]:
    rows = []
    for _, row in core.sort_values(["year", "review_record_id"]).iterrows():
        rows.append(
            {
                "year": row["year"],
                "review_record_id": row["review_record_id"],
                "title": row["title"],
                "structural_family": row["lead_reviewer_confirmed_primary_structural_family"],
                "display_family": FAMILY_SHORT[row["lead_reviewer_confirmed_primary_structural_family"]],
                "identification_route": row["identification_route"],
                "lineage_disposition": row["lead_reviewer_overlap_or_duplicate_disposition"],
                "markdown_evidence_path": row["local_markdown_path"],
            }
        )
    return rows


def box(
    x: int,
    y: int,
    w: int,
    h: int,
    text: list[str],
    fill: str = "#FFFFFF",
    stroke: str = "#111111",
    dash: str = "",
) -> str:
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="1.15"{dash_attr}/>']
    start = y + 22
    for i, line in enumerate(text):
        weight = "700" if i == 0 else "400"
        size = "13" if i == 0 else "12"
        out.append(f'<text x="{x + w/2}" y="{start + i*18}" text-anchor="middle" font-size="{size}" font-weight="{weight}" fill="#111111">{esc(line)}</text>')
    return "\n".join(out)


def arrow(x1: int, y1: int, x2: int, y2: int) -> str:
    return f'<path d="M {x1} {y1} L {x2} {y2}" fill="none" stroke="#111111" stroke-width="1.15" marker-end="url(#arrow)"/>'


def svg_wrap(width: int, height: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">\n'
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#FFFFFF"/>\n'
        '<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto"><path d="M0,0 L0,6 L7,3 z" fill="#111111"/></marker></defs>\n'
        '<style>text { font-family: "Times New Roman", Times, serif; letter-spacing: 0; fill: #111111; }</style>\n'
        f'{body}\n</svg>\n'
    )


def render_prisma() -> None:
    parts = [
        '<text x="650" y="28" text-anchor="middle" font-size="21" font-weight="700">PRISMA flow for the BPR/VDF model-development review</text>',
        '<text x="650" y="49" text-anchor="middle" font-size="12">Primary synthesis restricted to lead-reviewer-confirmed Core A model-origin studies</text>',
        box(48, 74, 430, 66, ["Main database identification", "Records identified: n = 2,367", "Five databases searched 21 May 2026"]),
        box(48, 166, 430, 58, ["Duplicate records removed before screening", "n = 1,005"]),
        box(48, 258, 430, 58, ["Title/abstract screening", "Records screened: n = 1,362"]),
        box(530, 258, 350, 58, ["Records excluded", "Title/abstract screening: n = 1,149"], "#F6F6F6", "#111111"),
        box(48, 350, 430, 66, ["Main-route reports sought for retrieval", "n = 213", "Reports not retrieved: n = 4"]),
        box(48, 448, 430, 58, ["Main-route reports assessed for eligibility", "n = 209"]),
        box(824, 350, 430, 66, ["Supplementary recovery", "Reports sought for retrieval: n = 33", "Reports not retrieved: n = 1"], "#FFFFFF", "#111111", "5,3"),
        box(824, 448, 430, 58, ["Supplementary reports assessed for eligibility", "n = 32"], "#FFFFFF", "#111111", "5,3"),
        box(430, 550, 440, 66, ["Full-text reports assessed", "n = 241 (209 main; 32 supplementary)", "Confirmed duplicate report copies: n = 4"]),
        box(430, 650, 440, 58, ["Unique study identities classified", "n = 237"]),
        box(30, 756, 390, 86, ["Primary model-development synthesis", "Core A model-origin studies: n = 56", "Main route: 52; supplementary: 4"], "#F1F1F1"),
        box(455, 756, 390, 86, ["Supporting evidence retained", "Core B: n = 81; secondary: n = 11", "Contextual: n = 19 (not model origins)"], "#FFFFFF", "#111111", "5,3"),
        box(880, 756, 390, 86, ["Excluded from synthesis", "Application-only: n = 31; out of scope: n = 24", "Language: n = 15; total: n = 70"], "#FFFFFF"),
        arrow(263, 140, 263, 166),
        arrow(263, 224, 263, 258),
        arrow(478, 287, 530, 287),
        arrow(263, 316, 263, 350),
        arrow(263, 416, 263, 448),
        arrow(1039, 416, 1039, 448),
        arrow(263, 506, 480, 550),
        arrow(1039, 506, 820, 550),
        arrow(650, 616, 650, 650),
        arrow(650, 708, 225, 756),
        arrow(650, 708, 650, 756),
        arrow(650, 708, 1075, 756),
    ]
    FIGURE1.write_text(svg_wrap(1300, 870, "\n".join(parts)), encoding="utf-8")


def render_timeline(core: pd.DataFrame) -> None:
    width, height = 1500, 720
    family_examples = {
        "bpr_power_family": [
            ("BPRVDFV2001016", "Kim & Mahmassani (1987)"),
            ("BPRVDFV2000545", "Yun et al. (2005)"),
            ("BPRVDFV2000256", "Saric et al. (2021)"),
        ],
        "alternative_static_analytic_vdf": [
            ("BPRVDFV2000479", "Spiess (1990)"),
            ("EXTBPR0003", "Akcelik (1991)"),
            ("BPRVDFV2000253", "So et al. (2017)"),
        ],
        "flow_speed_density_or_fd_derived_function": [
            ("BPRVDFV2000826", "Shieh & Walton (1986)"),
            ("BPRVDFV2000239", "Chen et al. (2012)"),
            ("BPRVDFV2000257", "Pan et al. (2023)"),
        ],
        "capacity_queue_or_oversaturation_based_function": [
            ("BPRVDFV2000214", "Cottrell (2001)"),
            ("BPRVDFV2001230", "Brederode et al. (2010)"),
            ("EXTBPR0007", "Shi et al. (2025)"),
        ],
        "stochastic_reliability_uncertainty_embedded_function": [
            ("BPRVDFV2001043", "Lam et al. (2008)"),
            ("BPRVDFV2000447", "Gore et al. (2023)"),
            ("BPRVDFV2000292", "Kato et al. (2025)"),
        ],
        "dynamic_time_dependent_link_performance_function": [
            ("SUPP000686", "Li (2003)"),
            ("BPRVDFV2000443", "Pan et al. (2022)"),
            ("BPRVDFV2000453", "Fu et al. (2025)"),
        ],
        "data_driven_or_hybrid_impedance_function": [
            ("BPRVDFV2000422", "Liang et al. (2019)"),
            ("BPRVDFV2000375", "Huo et al. (2022)"),
            ("BPRVDFV2000065", "Al-Haydari & Asmael (2025)"),
        ],
    }
    family_order = [
        "bpr_power_family",
        "alternative_static_analytic_vdf",
        "flow_speed_density_or_fd_derived_function",
        "capacity_queue_or_oversaturation_based_function",
        "stochastic_reliability_uncertainty_embedded_function",
        "dynamic_time_dependent_link_performance_function",
        "data_driven_or_hybrid_impedance_function",
    ]
    ids = set(core["review_record_id"])
    years = core.set_index("review_record_id")["year"].astype(int).to_dict()
    families = core.set_index("review_record_id")["lead_reviewer_confirmed_primary_structural_family"].to_dict()
    for family, examples in family_examples.items():
        for record_id, _ in examples:
            assert record_id in ids and families[record_id] == family, f"Timeline label is not confirmed in family: {record_id}"

    def x_for_year(year: int) -> float:
        return 370 + (year - 1985) / (2026 - 1985) * 1040

    body = [
        '<text x="750" y="28" text-anchor="middle" font-size="21" font-weight="700">Structural evolution of Core A BPR/VDF model-development studies</text>',
        '<text x="750" y="50" text-anchor="middle" font-size="12">Seven structural families (n = 56); labels show representative model-development reports, not implementation prevalence or superiority.</text>',
        '<text x="26" y="78" font-size="12" font-weight="700">Structural family</text>',
        '<text x="330" y="78" text-anchor="end" font-size="12" font-weight="700">Core A n</text>',
    ]
    for tick in [1985, 1990, 2000, 2010, 2020, 2026]:
        x = x_for_year(tick)
        body.append(f'<line x1="{x:.1f}" y1="88" x2="{x:.1f}" y2="632" stroke="#D0D0D0" stroke-width="0.8"/>')
        body.append(f'<text x="{x:.1f}" y="78" text-anchor="middle" font-size="11">{tick}</text>')
    counts = core["lead_reviewer_confirmed_primary_structural_family"].value_counts().to_dict()
    for index, family in enumerate(family_order):
        y = 116 + index * 72
        label = FAMILY_SHORT[family]
        body.append(f'<text x="26" y="{y+6}" font-size="12" font-weight="700">{esc(label)}</text>')
        body.append(f'<text x="330" y="{y+6}" text-anchor="end" font-size="12">{counts[family]}</text>')
        body.append(f'<line x1="370" y1="{y}" x2="1410" y2="{y}" stroke="#777777" stroke-width="0.8"/>')
        for example_index, (record_id, display) in enumerate(family_examples[family]):
            x = x_for_year(years[record_id])
            align = "start" if example_index == 0 else ("middle" if example_index == 1 else "end")
            offset = 5 if align == "start" else (-5 if align == "end" else 0)
            label_y = [y - 10, y + 22, y + 38][example_index]
            body.append(f'<circle cx="{x:.1f}" cy="{y}" r="4" fill="#111111"/>')
            body.append(f'<text x="{x + offset:.1f}" y="{label_y}" text-anchor="{align}" font-size="10.5">{esc(display)}</text>')
    body.extend([
        '<text x="26" y="654" font-size="11">Representative labels are selected from the lead-confirmed Core A matrix; the complete 56-study inventory is provided in Supplementary Table S1.</text>',
        '<text x="1410" y="681" text-anchor="end" font-size="11">Source: lead-confirmed Core A extraction matrix</text>',
    ])
    FIGURE2.write_text(svg_wrap(width, height, "\n".join(body)), encoding="utf-8")


def render_framework() -> None:
    parts = [
        '<text x="700" y="28" text-anchor="middle" font-size="21" font-weight="700">From curve replacement to layered impedance design</text>',
        '<text x="700" y="49" text-anchor="middle" font-size="12">Design requirements for assignment-compatible functions; not a proposed or validated new equation.</text>',
        box(390, 78, 620, 62, ["Observed or assigned loading", "Flow or demand, vehicle composition and operating observations"]),
        box(390, 162, 620, 68, ["Interpretable base impedance kernel", "BPR, conical or FD-derived baseline with auditable cost behaviour"], "#F2F2F2"),
        box(390, 252, 620, 68, ["Traffic-state representation", "V/C, density, binding capacity, queue, discharge and residual demand"]),
        box(390, 342, 620, 68, ["Context adjustment", "HGV share, signals, geometry, weather or road condition and time"]),
        box(390, 432, 620, 68, ["Uncertainty and reliability layer", "Stochastic capacity, travel-time distribution and reliability cost"]),
        box(390, 522, 620, 72, ["Planning and assignment use", "Network stability, convergence, transferability and interpretation"], "#F2F2F2"),
        box(24, 256, 268, 112, ["Evidence pressure", "Capacity/VOC changes:", "32 Core A studies", "State, context and uncertainty", "motivate added layers."]),
        box(1108, 256, 268, 112, ["Validation obligation", "Baseline comparison", "Cross-setting validation", "Convergence and uncertainty", "Data requirements"]),
        '<path d="M 350 162 L 322 162 L 322 594 L 350 594" fill="none" stroke="#111111" stroke-width="1.15"/>',
        '<path d="M 1050 162 L 1078 162 L 1078 594 L 1050 594" fill="none" stroke="#111111" stroke-width="1.15"/>',
        '<line x1="292" y1="312" x2="322" y2="312" stroke="#111111" stroke-width="1.15"/>',
        '<line x1="1078" y1="312" x2="1108" y2="312" stroke="#111111" stroke-width="1.15"/>',
    ]
    for y1, y2 in [(140, 162), (230, 252), (320, 342), (410, 432), (500, 522)]:
        parts.append(arrow(700, y1, 700, y2))
    parts.append('<text x="700" y="628" text-anchor="middle" font-size="11">Source: synthesis of recurring mechanisms and limitations in the confirmed Core A extraction matrix.</text>')
    FIGURE3.write_text(svg_wrap(1400, 650, "\n".join(parts)), encoding="utf-8")


def main() -> None:
    core, support, register, counted = load_and_validate()
    flow_rows = build_flow_table(register, counted)
    picos_rows = build_picos_table(flow_rows)
    family_rows = build_family_table(core)
    comparison_rows = build_comparison_table(core)
    tag_summary, tag_mapping = build_tags(core)
    supplementary_core_a_rows = build_supplementary_core_a_inventory(core)
    timeline_rows = build_timeline(core)
    write_rows(FLOW_TABLE, flow_rows)
    write_rows(PICOS_TABLE, picos_rows)
    write_rows(FAMILY_TABLE, family_rows)
    write_rows(COMPARISON_TABLE, comparison_rows)
    write_rows(TAG_SUMMARY, tag_summary)
    write_rows(SUPPLEMENTARY_CORE_A_TABLE, supplementary_core_a_rows)
    write_rows(TAG_MAPPING, tag_mapping)
    write_rows(TIMELINE_DATA, timeline_rows)
    render_prisma()
    render_timeline(core)
    render_framework()
    family_counts = core["lead_reviewer_confirmed_primary_structural_family"].value_counts()
    timestamp = datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds")
    VALIDATION.write_text(
        "# Post-Confirmation Manuscript Outputs Validation\n\n"
        f"- Generated: `{timestamp}`\n"
        "- Stage: `post_confirmation`; the approved lead-reviewer master passed the final gate before synthesis outputs were built.\n"
        "- Inputs: gate-emitted confirmed register, confirmed Core A matrix and supporting register only, plus retrieval logs for PRISMA report accounting.\n"
        f"- Full-text report records assessed: `{len(register)}`; unique study identities after confirmed duplicate handling: `{len(counted)}`.\n"
        f"- Confirmed primary Core A studies: `{len(core)}`; retained supporting records: `{len(support)}`.\n"
        f"- Confirmed Core A studies with readable local Markdown evidence path: `{core['local_markdown_path'].str.strip().ne('').sum()}`.\n"
        f"- Reader-facing Supplementary Table S1 source CSV records: `{len(supplementary_core_a_rows)}`; all are confirmed Core A identities. The formatted workbook is exported separately from this CSV.\n"
        f"- Family-count check: `{int(family_counts.sum())}` equals Core A total.\n"
        "- Table 3 evidence-maturity results are not generated by this structural-output script; they require the separate study-level maturity audit and lead-reviewer confirmation workflow.\n"
        "- Tag normalisation is synthesis-only; raw lead-reviewer tags and evidence layers were not rewritten.\n"
        "- Figure 1 uses reconciled retrieval status: only five unsuperseded reports remain not retrieved; fifteen earlier missing-file rows were superseded by recorded online full-text assessment.\n"
        "- The 92 local Markdown reports are an archived extraction subset and are not reported as final included studies.\n",
        encoding="utf-8",
    )
    print(f"core_A={len(core)} supporting={len(support)} assessed_reports={len(register)} unique_studies={len(counted)}")
    print(f"family_sum={int(family_counts.sum())} figures=3 structural_main_tables=2 supplementary_tables=2")
    print(f"validation={VALIDATION}")


if __name__ == "__main__":
    main()
