# BPR/VDF PRISMA v2 Manuscript-Stage Protocol Addendum

## 研究对象与主综合边界

本稿件面向 *Transport Reviews*，综述对象限定为道路交通分配或路段阻抗建模语境下的 BPR function、volume-delay function (VDF)、link performance function (LPF) 与 road impedance function 的新模型或实质性结构改进。普通 travel-time prediction、ETA、应用型 traffic assignment、OD estimation、routing、planning、emissions 与 EV studies 不因使用 BPR/VDF 而构成主综合证据。

主 synthesis 仅由 `include_core_A_original_method` 建立。`include_core_B_method_evidence` 支持函数家族的比较、标定、验证、不确定性或可迁移性讨论；`structured_secondary` 支持道路环境、数据与指标对照；`contextual_background` 仅用于历史定位、manual/HCM 背景与引用追踪。

## 适配型 PICOS

| Element | Eligibility definition |
| --- | --- |
| Population / Context | Road links or road networks represented for traffic assignment, link impedance or assignment-compatible link travel-time modelling. |
| Intervention / Phenomenon | New or substantively modified BPR/VDF/link performance/road impedance function or function-development framework. |
| Comparator | Conventional BPR, alternative VDF families, calibrated baseline functions or theoretical benchmark models. |
| Outcomes | Function form, modified parameters or variables, capacity/VOC treatment, calibration and validation performance, applicability, transferability and limitations. |
| Study design | Original road-traffic modelling studies with function-development contribution; method-evidence studies and contextual sources are retained separately. |

## 全文登记口径

- 主数据库识别与去重数字沿用 PRISMA v2 日志：`2,367` 条 records identified，`1,005` 条 duplicates removed，`1,362` 条 unique main-database records screened。
- 根据 lead reviewer 的说明，原 `226` 条 `human_quick_decision` 被迁移为已在线阅读全文后的 `lead_reviewer_reported_full_text_decision`。迁移不覆盖原表。
- 本地保存并验证通过的 `92` 份 Markdown 仅是可直接提取的本地全文子集，不自动等同于最终 Core A corpus。
- 现有 Markdown 子集中不在上述 `226` 条登记内的记录另行加入待确认全文角色的 register。
- 在线阅读全文但未保存 PDF/Markdown 的英文 Core A 研究不得仅因文件不可得而排除；其证据位置与结构提取须在 lead reviewer 核验阶段补录。

## Protocol Adjudication

- 原始 lead-reviewer 决定保留在 `lead_reviewer_reported_full_text_decision`。
- 英文语言范围在 `protocol_adjudicated_evidence_layer` 中实施；非英文记录标记为 `excluded_language`，即使此前被判断为方法相关。
- 已确认 duplicate report copy 标记为 `duplicate_of_canonical_not_counted`，只保留 canonical study identity 进入计数和提取。
- 新加入但尚未获得 lead-reviewer 最终角色判断的本地 Markdown 标记为 `pending_lead_reviewer_full_text_decision`。
- 最终 Core A 数量不得预设，必须在全文登记、语言边界、重复合并与证据提取确认完成后生成。

## 结构分类与提取维度

每篇确认后的 Core A study 分配一个 primary structural family：

- `bpr_power_family`
- `alternative_static_analytic_vdf`
- `flow_speed_density_or_fd_derived_function`
- `capacity_queue_or_oversaturation_based_function`
- `stochastic_reliability_uncertainty_embedded_function`
- `dynamic_time_dependent_link_performance_function`
- `data_driven_or_hybrid_impedance_function`
- `other_structural_family_requires_adjudication`

提取字段必须覆盖：函数或方程证据、基准模型、修改机制、标定/估计方法、道路环境、数据来源、影响因素、评价指标、可迁移性/不确定性、局限和下一代函数启示。

## AI Assistance And Responsibility

AI-supported tools may assist workflow organisation, consistency checking, extraction preparation and manuscript drafting/language editing. AI recommendations are not recorded as human decisions. The final full-text roles, interpretation, evidence claims and submission responsibility require lead-reviewer confirmation. The manuscript/submission declaration must transparently describe material AI assistance.
