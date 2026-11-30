# 工业包装余料供货检索的输入与排序

核对台账接入或结果异常时阅读。先固定 `as_of` 并运行主样例，再按候选 ID 核对台账条目和复核单。

## 查询单字段

`text` 保存自由检索文本，`as_of` 为必填带时区时间，`top_k` 为 1 至 30。下列字段放入 `criteria`。

| 字段 | 业务含义 | 类型 |
|---|---|---|
| `width` | 成品宽毫米 | `int` |
| `height` | 成品长毫米 | `int` |
| `units` | 成品张数 | `int` |
| `grade` | 最低耐压档 | `int` |
| `aligned` | 瓦楞必须沿成品宽 | `bool` |
| `deadline` | 到货小时 | `int` |

## 台账与有效版本

`sample_data/瓦楞板批次库存.json` 中的记录包含 `id`、`revision`、`published_at`、`effective_from`、`effective_to`、`status`、`title`、`index_text`、`group` 和 `facts`。业务事实字段为 `w`、`h`、`kerf`、`sheets`、`grade`、`grain`、`price`、`travel`、`damage`。

收录条件是快照时点已发布，且落在左闭右开的生效区间。区间内优先取修订号最大、发布时间最新的版本。同一修订和发布时间有冲突、或最新版本业务值不合法时隔离该标识。下架时不退回旧版。

## 召回与裁决

- 查询保留 NFKC 文本与原始字符区间映射。关键词通路与业务信号通路分别求秩，再使用归一化秩百分位融合。各通路得分含义不同，合并以同一通路下的候选相对顺序为准。
- 规格方向召回、瓦楞方向限制、整数下料和到货成本。具体筛选与排序证据见 `rejections[].evidence`、`results[].evidence`；所有失败原因同时保留。
- 纯关键词基线也使用同一套硬约束。批量评估使用人工 0–3 级标签，NDCG、召回和精确率仅对存在正例的单据求平均，无正例单独计数。

## 换版结论

换版时并排比较生产版与纯关键词基线版，二者共用同一批有效批次和同一本标注。

- **未标批次不打零分**。任一版本的单据得分只按已标批次计算 `nDCG`；未标批次以 `dcg_low`/`dcg_high` 给出区间（下界按 0 级、上界按最高 3 级），不参与点估计。区间跨零即判“待补标”。
- **先补哪批**。`priority` 按未标批次对两版 DCG 差值的影响排序：能把结论从胜出拉回持平或落败的批次标 `pivotal` 优先，其余按可摆动幅度 `impact` 降序。补标只需覆盖这些批次，不必等全部标齐。
- **晚到标注不回写**。标注记录按 `received_at` 折算：早于或等于当班结论时点（默认取各单据最晚 `as_of`）才进入标注本；晚到记录只在 `late_annotations` 审计。同一时刻的冲突等级丢弃该批并记入 `disputed_annotations`。
- **上游失效两版同删**。批次在单据 `as_of` 的快照中不可用时，从生产版与基线版的排名里同时剔除，也不计入正例；剔除后名次顺延，不留空位。失效批次记入 `invalidated`。
- **准换版的条件**。生产版对基线版的 DCG 差值区间严格为正（`delta_low>0`）才 `switch_permitted`，即未标批次无论怎么打分都不改变胜出。差值为零视为无增益、维持现版；任一单据待补标或基线胜出都否决换版。汇总结论见 `conclusion`。

```
python -m packloop.cli version --cutoff 5 --annotations 标注.json --decision-at 2026-11-29T11:00:00+08:00 --budget 2
python -m packloop.cli version --invalid S-8 --decision-at 2026-11-29T11:00:00+08:00
curl -s -X POST 'localhost:18204/api/v1/version_review?decision_at=2026-11-29T11:00:00%2B08:00&invalid=S-8' -H 'content-type: application/json' -d '[{"id":"S-8","grade":2,"received_at":"2026-11-29T09:00:00+08:00"}]'
```

`--budget` 只裁剪 `priority` 的长度，表示换班前能补的批次上限，不改变结论。

## 内置待验场景

- **顺纹纸箱片** · S-2、S-8
- **允许换方向** · S-5、S-2、S-8
- **大尺寸高耐压** · 核验无放行候选
