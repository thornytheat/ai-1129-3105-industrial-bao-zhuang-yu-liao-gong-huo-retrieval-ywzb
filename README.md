> 本地环境准备见 [RUNNING.md](RUNNING.md)。当前执行环境不提供 Docker，不要先尝试 `docker compose`。

# 工业包装余料供货检索

包装工程师通过箱片领料单核对候选。规格方向召回、瓦楞方向限制、整数下料和到货成本。

## 开始验证

```sh
docker compose up -d --build
docker compose exec -T app pytest -q
docker compose exec -T app python -m packloop.cli search primary
```

本地端口为 `18204`。查询接口为 `POST /api/v1/search`，接口清单位于 `/docs`。通过接口或 CLI 使用。

```sh
docker compose exec -T app python -m packloop.cli cases
docker compose exec -T app python -m packloop.cli search exception
docker compose exec -T app python -m packloop.cli evaluate --cutoff 5
docker compose exec -T app python -m packloop.cli version --cutoff 5
```

## 输入和复核

- 使用 `GET /api/v1/cases` 获取完整查询样例。将 `request` 对象发送到搜索接口，可修改业务条件进行复盘。
- 若需使用新台账，将文件挂载到容器并执行 `python -m packloop.cli inspect 请求.json --ledger 台账.json`。
- `results` 是放行且位于截位内的候选。`alternatives` 保留同一排序中的截位外项。`rejections` 带裁决理由和证据。
- 换版结论见 `POST /api/v1/version_review` 或 `python -m packloop.cli version`：未标批次按区间计分、晚到标注只审计、上游失效两版同删，生产版在未标批次任意打分下仍胜出才 `switch_permitted`。
- [字段及计算](docs/SPEC.md) · [模块与边界测试](docs/DEPTH.md)

| 业务模块 | 查询入口 |
|---|---|
| `blank_spec` | `/api/v1/blank_spec` |
| `stock_manifest` | `/api/v1/stock_manifest` |
| `sheet_neighbors` | `/api/v1/sheet_neighbors` |
| `flute_direction` | `/api/v1/flute_direction` |
| `cut_yield` | `/api/v1/cut_yield` |
| `material_receipt` | `/api/v1/material_receipt` |
