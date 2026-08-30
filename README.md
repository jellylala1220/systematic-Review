# BPR/VDF Systematic Review - PRISMA v2

Independent systematic review workspace for the methodological development of
BPR functions, volume-delay functions (VDFs), link performance functions and
assignment-compatible road impedance functions. This is not a broad
travel-time prediction review.

## Current Stage

The project is in **post-confirmation manuscript drafting** for *Transport
Reviews*. The lead-reviewer confirmation gate has passed and emitted the
authorised evidence artifacts. The primary model-evolution synthesis is now
locked to confirmed `include_core_A_original_method` studies.

| PRISMA / synthesis item | Confirmed count |
| --- | ---: |
| Formal main-database records identified | 2,367 |
| Duplicates removed | 1,005 |
| Unique main-database records screened | 1,362 |
| Full-text reports assessed, main / supplementary route | 209 / 32 |
| Full-text report records assessed in total | 241 |
| Confirmed duplicate report copies not counted as studies | 4 |
| Unique full-text study identities classified | 237 |
| Primary synthesis: Core A original/model-development studies | 56 |
| Supporting Core B method-evidence studies | 81 |
| Structured secondary evidence | 11 |
| Contextual background sources | 19 |
| Excluded application-only / out-of-scope / language | 31 / 24 / 15 |

The formal database search date is **21 May 2026**. The `92` validated local
Markdown reports are an extraction-support subset only; they are not reported
as the final primary included-study count.

## Public Git boundary

This repository versions source code, configuration, tests and the small
lead-confirmed extraction dataset. Full-text corpora, generated drafts,
submission packages, large TIFF/PDF assets, logs and workbooks remain local.
Their authority and SHA-256 values are represented by sanitized records under
`outputs/manifests/`; ignored outputs must never be force-added.

## Local entry points

- Final English working manuscript:
  `outputs/drafts/transport_reviews/bpr_vdf_systematic_review_manuscript_v04_maturity_architecture_revision.md`
- Search strategy appendix:
  `outputs/drafts/transport_reviews/supplementary_search_strategies_prisma_v2.md`
- PRISMA checklist and AI disclosure:
  `outputs/drafts/transport_reviews/prisma_2020_reporting_checklist_working.md`;
  `outputs/drafts/transport_reviews/ai_use_disclosure_statement_working.md`
- Confirmed full-text register:
  `data/extracted/prisma_v2/merged_full_text_assessment_register_lead_confirmed_prisma_v2.csv`
- Confirmed primary Core A matrix:
  `data/extracted/prisma_v2/validated_core_A_extraction_matrix_lead_confirmed_prisma_v2.csv`
- Confirmed supporting evidence register:
  `data/extracted/prisma_v2/supporting_evidence_register_lead_confirmed_core_B_secondary_contextual_prisma_v2.csv`
- Final counts and manuscript tables:
  `outputs/tables/prisma_v2/prisma_full_text_final_counts_after_lead_confirmation_prisma_v2.csv`;
  `outputs/tables/prisma_v2/table1_adapted_picos_and_evidence_layers_prisma_v2.csv`;
  `outputs/tables/prisma_v2/table2_structural_taxonomy_lead_confirmed_prisma_v2.csv`;
  `outputs/tables/prisma_v2/table3_evidence_maturity_matrix_v04_ai_assisted_pending_confirmation_prisma_v2.csv`;
  `outputs/tables/prisma_v2/tableS1_confirmed_core_A_study_inventory_prisma_v2.xlsx`;
  `outputs/tables/prisma_v2/tableS2_environment_data_factor_metric_matrix_lead_confirmed_prisma_v2.csv`;
  `data/extracted/prisma_v2/core_A_evidence_maturity_audit_v04_ai_assisted_pending_confirmation_prisma_v2.xlsx`;
  `data/extracted/prisma_v2/core_A_reference_completion_audit_v04_pending_bibliographic_confirmation_prisma_v2.xlsx`
- Main figures:
  `outputs/figures/prisma_v2/figure1_prisma_flow_final_lead_confirmed_prisma_v2.svg`;
  `outputs/figures/prisma_v2/figure2_core_A_structural_evolution_timeline_prisma_v2.svg`;
  `outputs/figures/prisma_v2/figure3_next_generation_bpr_vdf_framework_prisma_v2.svg`
- Manuscript audits:
  `outputs/logs/prisma_v2/manuscript_stage_gate_status_postconfirmation_prisma_v2.md`;
  `outputs/logs/prisma_v2/manuscript_claim_evidence_ledger_v04_maturity_architecture_prisma_v2.md`;
  `outputs/logs/prisma_v2/manuscript_v04_maturity_architecture_final_audit_prisma_v2.md`;
  `outputs/logs/prisma_v2/manuscript_v04_reference_internal_consistency_audit_prisma_v2.md`;
  `outputs/logs/prisma_v2/final_figure_visual_review_v04_maturity_architecture_prisma_v2.md`;
  `outputs/logs/prisma_v2/submission_readiness_register_v04_prisma_v2.md`

## Evidence Boundary

- Core A (`n = 56`) alone establishes model origins, substantive model
  modifications, structural families and the principal evolution narrative.
- Core B, structured secondary and contextual evidence may support validation,
  environment/data comparison or historical positioning, but cannot enlarge
  the primary new-model count.
- Application-only, out-of-scope and non-English records remain documented in
  the confirmed register and are excluded from the primary synthesis.
- AI-assisted tools supported organisation, extraction preparation, consistency
  checking and drafting. Final evidence-layer decisions and interpretation
  were confirmed by the lead reviewer.
- The evidence-maturity appraisal introduced for manuscript v04 has been
  prepared as a 56-study audit workbook and still requires lead-reviewer
  confirmation before submission.
- The final bibliography-completion register has been prepared: the current
  narrative reference section represents `23/56` Core A studies, so all `56`
  require final bibliographic confirmation before submission; this does not
  change the locked evidence-layer decisions.

## Reproduction

The final evidence gate and manuscript synthesis outputs can be reproduced
locally from the approved completed confirmation master. Always use a separate
output workspace when auditing a frozen submission package:

```bash
python3 scripts/41_gate_final_core_A_and_prisma_after_lead_confirmation_prisma_v2.py \
  --input data/extracted/prisma_v2/lead_reviewer_final_evidence_confirmation_master_completed_prisma_v2.csv
python3 scripts/45_build_postconfirmation_manuscript_outputs_prisma_v2.py
node scripts/48_export_supplementary_core_A_study_inventory_prisma_v2.mjs
python3 scripts/50_build_core_A_evidence_maturity_audit_v04_prisma_v2.py
node scripts/51_export_core_A_evidence_maturity_audit_v04_prisma_v2.mjs
python3 scripts/52_build_core_A_reference_completion_audit_v04_prisma_v2.py
node scripts/53_export_core_A_reference_completion_audit_v04_prisma_v2.mjs
node scripts/49_render_final_figure_previews_v04.mjs
python3 scripts/46_audit_postconfirmation_manuscript_prisma_v2.py
python3 scripts/47_audit_submission_references_and_visuals_prisma_v2.py
```

## Retained Earlier Artifacts

The original user-edited screening and retrieval workbooks, confirmation
backup, preconfirmation manuscript, local Markdown corpus and prior logs are
retained for audit. Exploratory V1 outputs remain in
`archive/exploratory_v1/`, and pre-human provisional synthesis remains in
`archive/pre_human_synthesis/`; neither provides final manuscript evidence.
