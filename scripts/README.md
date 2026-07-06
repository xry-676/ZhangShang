# scripts 目录说明

本目录保存掌上高考到 Zilliz Cloud 数据流水线的可执行脚本。  
建议在 `ZhangShang/` 目录下运行命令。

## 推荐运行环境

```powershell
conda activate youzhizhao
pip install -r requirements.txt
```

## 主流程脚本

### `create_core_collections.py`

功能：在 Zilliz Cloud 中创建核心 Collection。

当前核心 Collection：

- `gaokao_url_registry`
- `gaokao_raw_document`
- `gaokao_admission_fact`

使用方式：

```powershell
python scripts/create_core_collections.py
```

### `generate_registry_tasks.py`

功能：根据 `data/meta/bupt_meta.json` 生成 2021-2025 年可执行 URL 任务。

输出文件：

```text
infra/db/seed/gaokao_school_48_generated_tasks.json
```

使用方式：

```powershell
python scripts/generate_registry_tasks.py --years 2021-2025
```

### `import_url_registry.py`

功能：把 URL 链接库和生成任务导入 Zilliz 的 `gaokao_url_registry`。

默认会保留云端已有任务状态，避免覆盖已经完成的 `synced` 状态。

使用方式：

```powershell
python scripts/import_url_registry.py
```

如果确实需要用本地 seed 覆盖云端状态：

```powershell
python scripts/import_url_registry.py --reset-status
```

### `run_pending_registry.py`

功能：流水线总控脚本。读取 `gaokao_url_registry` 中的待处理任务，自动抓取原始数据、写入 `gaokao_raw_document`，并标准化写入 `gaokao_admission_fact`。

常用方式：

```powershell
python scripts/run_pending_registry.py --limit 20 --request-delay-seconds 1.5 --delay-seconds 8 --jitter-seconds 4
```

只跑某一年某类任务：

```powershell
python scripts/run_pending_registry.py --status pending --year 2024 --page-type special_score_api --limit 3 --request-delay-seconds 1.5 --delay-seconds 8 --jitter-seconds 4
```

说明：

- `--request-delay-seconds` 控制同一个任务内部多次掌上高考 API 请求之间的间隔。
- `--delay-seconds` 和 `--jitter-seconds` 控制任务之间的等待。
- 不建议取消限速，避免接口短时间请求过多导致查不到信息。

## 单步调试脚本

### `fetch_registry_item_to_raw.py`

功能：从 `gaokao_url_registry` 中选择一条 URL 任务，抓取后写入 `gaokao_raw_document`。适合调试单条 URL 或排查接口请求。

使用方式：

```powershell
python scripts/fetch_registry_item_to_raw.py --url-id school-48-special-score-api-2025-beijing-t3-b14 --all-pages --request-delay-seconds 1.5
```

说明：

- `special_score_api` 会优先读取 `data/meta/bupt_meta.json` 中的 `special_group`，按专业组分组抓取。
- 这是避免专业分接口误判为“暂无数据”的关键逻辑。

### `normalize_raw_to_admission_fact.py`

功能：把已有 raw 文档标准化为 `gaokao_admission_fact`。通常由 `run_pending_registry.py` 自动调用，只有调试 raw 层时才需要手动执行。

使用方式：

```powershell
python scripts/normalize_raw_to_admission_fact.py --url-id school-48-special-score-api-2025-beijing-t3-b14
```

## 检查脚本

### `check_registry_progress.py`

功能：查看 URL 任务整体同步状态。

使用方式：

```powershell
python scripts/check_registry_progress.py
```

### `check_raw_documents.py`

功能：查看 raw 层是否已写入指定 URL 的抓取结果。

使用方式：

```powershell
python scripts/check_raw_documents.py --url-id school-48-special-score-api-2025-beijing-t3-b14 --summary
```

### `check_admission_facts.py`

功能：查看或统计 `gaokao_admission_fact` 中的结构化招生事实。

统计专业分数量：

```powershell
python scripts/check_admission_facts.py --record-type major_line --limit 10000 --count-only
```

查看某省某年样例：

```powershell
python scripts/check_admission_facts.py --record-type major_line --province-id 11 --year 2025 --limit 5
```
