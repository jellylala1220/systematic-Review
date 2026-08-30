# BPR/VDF 系统综述 PRISMA v2 协议

## 研究边界

本综述以 BPR/VDF/link performance/road impedance function 的方法演变为核心，关注函数结构、参数含义、容量处理、VOC 或 volume-delay 表达、校准逻辑、适用道路环境、数据来源和评价指标。

`travel time function` 不能单独进入核心。只有当其明确用于 traffic assignment、link impedance、road impedance、BPR、VDF、link performance 或 volume-delay modelling 时，才可作为核心候选。普通 travel time prediction、ETA 或 ML forecasting 不进入核心。

## 主检索来源

正式 PRISMA 主库只使用 `data/manual_exports/` 中的人工重新导出结果：

- Engineering Village / Compendex: Q1-Q6
- TRID: Q1-Q6
- Scopus: Q1-Q3
- Web of Science: Q1-Q3
- IEEE Xplore: Q1-Q2

旧 Travel Time Modeling/Estimation 数据库不作为主检索库，只用于 supplementary recovery 和 seed recall。

## 筛选标签

### include_core_A_original_method

提出新的 BPR/VDF/link performance/road impedance function；修改 BPR 函数形式、参数结构、容量处理、VOC 表达或 density/fundamental diagram 基础；提出 stochastic、dynamic、uncertainty-aware、HGV/truck-adjusted、weather-adjusted、signal-aware、oversaturation-aware 或 road-class/facility-specific 的 formulation。

### include_core_B_method_evidence

提供有方法意义的 calibration、estimation、validation、comparison、transferability、uncertainty 或 parameter-validity 证据；比较多个 VDF 家族；必须超过一次性地方应用，能够支持方法认识或适用性判断。

### structured_secondary

地方性 calibration 或 validation 研究，对 road environment、data source、evaluation metric 或 function family 有用，但没有新函数或可泛化的方法贡献。可进入描述性表格，不作为主方法演变论证核心。

### contextual_background

Review paper、manual、HCM、BPR origin、historical standard 和 survey paper。保留用于 introduction、history、citation chasing 和 positioning，不进入核心方法 synthesis。

### exclude_application_only

只把 BPR/VDF 作为默认 assignment、routing 或 planning input，没有修改、校准、验证、比较、参数讨论或理论函数贡献。

### exclude_out_of_scope

普通 travel time prediction、ETA、routing、pricing、emissions、EV、transit、public transport、railway、air、maritime、AGV 或 network design。除非这些研究明确有 BPR/VDF 方法贡献，否则排除。

### maybe_full_text_required

Metadata 不足，必须看全文才能判断。

## PRISMA v2 流程

1. 读取并标准化 manual exports，保留 database、query_no、source_file、source_row_id 和 query_string。
2. DOI 优先去重，normalized title-year 作为 fallback，并保留 provenance。
3. 进行 title/abstract metadata 预筛选，生成七类标签作为人工筛选 worklist。
4. 对 core A、core B、structured secondary 和 maybe 记录进行 full-text eligibility。
5. 使用旧 broad travel time 数据库和旧 BPR exploratory 候选库做 supplementary recovery。补充记录必须不在 manual-export 去重主库中，满足新 BPR/VDF eligibility，有助于 seed recall 或 method-family saturation，并标记为 `previous_broad_review_recovery`。
6. 最终纳入分层：core synthesis 使用 core A + core B；辅助结构化证据使用 structured secondary；contextual background 只用于背景、历史和滚雪球。

## 审计要求

- Source audit: 每个 query 文件的 raw rows、parsed rows、parse warnings、missing/zero-query 状态必须记录。Compendex 异常 CSV 行保留 warning；WoS `.xls` 通过 `xlrd` 解析。
- Seed recall audit: 关键 BPR/VDF seed paper 若不在主库中，必须分类为 `not_indexed_in_selected_databases`、`missing_due_to_query_limitation`、`present_but_failed_matching` 或 `recoverable_through_supplementary_search`。
- Method-family saturation audit: 最终语料必须覆盖或解释未覆盖 original/static BPR、calibrated BPR、Conical/Akcelik/Davidson/alternative VDF、road-class/facility-specific calibration、interrupted vs uninterrupted flow、HGV/truck/multi-class adjustment、stochastic capacity/reliability、parameter uncertainty、FD/density-based VDF、dynamic/adaptive BPR、road impedance/link performance function。
- PRISMA audit: 论文中的所有 PRISMA 数字只能引用 `outputs/tables/prisma_v2/` 和 `outputs/logs/prisma_v2/` 中的自动生成结果。
