# PRISMA v2 AI-Assisted Title/Abstract Screening Workflow

## 原则

本流程只生成 AI first-pass screening recommendation，不生成最终 title/abstract screening 决定，不生成最终 included counts。AI 不标记为 human reviewer。

最终 title/abstract screening 只使用 `decision_status = human_verified` 或 `decision_status = human_overridden` 的记录。`decision_status = ai_first_pass_unverified` 的记录只能作为人工复核前的建议。

## 输入

- 主筛选来源：`data/processed/prisma_v2/screening_worklist_manual.csv`
- 补充回收来源：`data/processed/prisma_v2/supplementary_recovery_candidates.csv`
- Seed audit 来源：`outputs/logs/prisma_v2/seed_recall_audit.csv`

主 master 文件只覆盖 1,362 条 manual deduplicated records。Supplementary recovery records 不混入主库 master，只进入 AI decision log 和 human verification queue。

## 输出

- `data/processed/prisma_v2/master_title_abstract_screening_prisma_v2.csv`
- `data/processed/prisma_v2/ai_screening_decisions_prisma_v2.csv`
- `data/processed/prisma_v2/final_title_abstract_decisions_prisma_v2.csv`
- `data/processed/prisma_v2/human_verification_queue_prisma_v2.csv`
- `outputs/tables/prisma_v2/screening_priority_summary.csv`
- `outputs/logs/prisma_v2/likely_false_positive_audit.csv`
- `outputs/logs/prisma_v2/seed_recall_audit_updated.csv`
- `outputs/logs/prisma_v2/ai_screening_workflow_validation.md`

## AI 决策字段

AI first-pass decision log 使用以下字段：

- `review_record_id`
- `ai_recommended_decision`
- `ai_reason`
- `ai_confidence`
- `needs_full_text_ai`
- `evidence_used`
- `evidence_quote_or_terms`
- `audit_flag`
- `screened_by`
- `ai_model_or_tool`
- `screened_at`
- `decision_status`
- `human_verified_decision`
- `human_reason`
- `human_verified_by`
- `human_verified_at`
- `human_override_notes`

固定值：

- `screened_by = ai_screening_assistant`
- `ai_model_or_tool = codex`
- `decision_status = ai_first_pass_unverified`
- `evidence_used = title_abstract_keywords_venue_provenance`

## 人工复核规则

必须进入人工复核队列：

- P1 high-priority core candidate
- P5 manual-check-required record
- AI 推荐 core A 或 core B
- Seed paper
- Supplementary recovery candidate
- Low-confidence AI recommendation
- Maybe full text required
- Metadata insufficient

P3/P4 记录使用 deterministic 15% audit sample，不用随机数，保证结果可复现。
