# 业务模块与边界测试

领域 `AI/ML` · 子方向 `搜索与推荐`。

## 功能模块

| 编号 | 业务子包 | 职责 | 核心文件 | 测试 |
|---|---|---|---|---|
| M1 | blank_spec | 箱片领料单约束与归一化 | `src/packloop/blank_spec/parsing.py` | `tests/test_blank_spec.py` |
| M2 | stock_manifest | 按查询时间重建版本与隔离脏行 | `src/packloop/stock_manifest/mapping.py` | `tests/test_stock_manifest.py` |
| M3 | sheet_neighbors | 关键词和业务结构多路检索 | `src/packloop/sheet_neighbors/matching.py` | `tests/test_sheet_neighbors.py` |
| M4 | flute_direction | 业务硬约束与裁决理由 | `src/packloop/flute_direction/rules.py` | `tests/test_flute_direction.py` |
| M5 | cut_yield | 业务价值重排和结果摘要 | `src/packloop/cut_yield/scoring.py` | `tests/test_cut_yield.py` |
| M6 | material_receipt | 批内守恒、基线对比与结果复核 | `src/packloop/material_receipt/metrics.py` | `tests/test_material_receipt.py` |

## 风险与验证

| 编号 | 业务风险 | 处理位置 | 测试 |
|---|---|---|---|
| TRAP-45 | 全角、组合字符使查询证据偏移 | `src/packloop/blank_spec/parsing.py` | `tests/test_blank_spec.py::test_original_offsets` |
| TRAP-42 | 未来版本污染索引 | `src/packloop/sheet_neighbors/matching.py` | `tests/test_sheet_neighbors.py::test_session_uses_historical_index` |
| TRAP-25 | 同一版本冲突时任取一条 | `src/packloop/stock_manifest/mapping.py` | `tests/test_stock_manifest.py::test_conflicting_revisions_are_isolated` |
| TRAP-23 | 生效窗口端点双算 | `src/packloop/stock_manifest/mapping.py` | `tests/test_stock_manifest.py::test_exact_effective_end_belongs_to_next_window` |
| TRAP-50 | 把关键词与业务原始得分直接相加 | `src/packloop/sheet_neighbors/matching.py` | `tests/test_sheet_neighbors.py::test_rank_fusion_is_scale_invariant` |
| TRAP-43 | 无正例单据评估除零 | `src/packloop/material_receipt/metrics.py` | `tests/test_material_receipt.py::test_empty_truth_kept_as_separate_slice` |
| TRAP-53 | 回放顺序改变单据得分 | `src/packloop/material_receipt/metrics.py` | `tests/test_material_receipt.py::test_batch_does_not_change_short_request` |
| TRAP-56 | 未标批次按零分计入，压低新版得分 | `src/packloop/material_receipt/metrics.py` | `tests/test_material_receipt.py::test_unjudged_never_scored_as_zero` |
| TRAP-57 | 晚到标注回写当班结论 | `src/packloop/material_receipt/metrics.py` | `tests/test_material_receipt.py::test_late_annotation_does_not_rewrite_verdict` |
| TRAP-58 | 上游失效批次仍在两版排名或正例中 | `src/packloop/material_receipt/metrics.py` | `tests/test_material_receipt.py::test_invalidated_batch_dropped_from_both_versions_and_positives` |
| TRAP-59 | 未标批次可翻转胜负却仍判换版 | `src/packloop/material_receipt/metrics.py` | `tests/test_material_receipt.py::test_switch_blocked_while_unknown_can_flip` |
