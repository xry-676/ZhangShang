# 处理流程参考

## 1. 先维护 URL 链接库

把 `ZhangShang/infra/db/seed/gaokao_school_48_url_registry.json` 视为人工维护入口。

每新增一个来源，至少补齐：

- 页面类型
- 请求方式
- 请求参数模板
- 省份或年份范围
- 同步状态
- 备注

## 2. 再确认抓取方式

优先复用现有项目代码：

- `data/gaokao_capture.py`：抓浏览器请求
- `data/gaokao_client.py`：调用带签名的掌上高考接口
- `data/data_store.py`：参考当前标准化输出格式

如果发现新的接口：

1. 先写进 URL 链接库
2. 保存请求模板
3. 保存原始响应

## 3. 标准化分层

- 原始快照层：`gaokao_raw_document`
- 招生事实层：`gaokao_admission_fact`
- URL 任务层：`gaokao_url_registry`

## 4. 向量化规则

不要向量化：

- 原始 HTML
- 原始 JSON 大对象
- 纯内部 ID

优先向量化：

- 清洗后的正文
- `search_text`

## 5. Zilliz 入库规则

推荐使用混合检索：

- 稠密向量：负责语义召回
- BM25 稀疏向量：负责关键词召回

结构化事实表上尽量保留这些过滤字段：

- `school_id`
- `province_id`
- `year`
- `record_type`
- `page_type`
- `major_name`
- `batch_name`

## 6. 增量同步方式

建议按下面的顺序执行：

1. 在 URL 链接库中新增可执行任务，`source_kind` 使用 `api_task`、`page_task` 或 `static_json_task`
2. 补齐任务参数，例如 `province_id`、`year`、`subject_type_id`、`batch_id`
3. 将任务状态设为 `pending`
4. 执行总控脚本 `run_pending_registry.py`
5. 脚本自动抓取原始数据、写入 `gaokao_raw_document`、标准化写入 `gaokao_admission_fact`
6. 成功后任务状态更新为 `synced`
7. 接口明确返回“暂无数据”则任务状态更新为 `no_data`
8. 其他失败则任务状态更新为 `error`，错误原因写入 `notes`

## 7. 当前已跑通的命令

建议先进入 `youzhizhao` conda 环境：

```powershell
conda activate youzhizhao
```

导入 URL 链接库：

```powershell
python ZhangShang\scripts\import_url_registry.py
```

默认导入会保留云端已有任务的运行状态，例如 `synced`、`error`、`last_synced_at`。  
如果确实要用本地 seed 里的状态覆盖云端状态，可以显式执行：

```powershell
python ZhangShang\scripts\import_url_registry.py --reset-status
```

生成近五年全部可执行任务：

```powershell
python ZhangShang\scripts\generate_registry_tasks.py --years 2021-2025
```

这会根据 `data/meta/bupt_meta.json` 中真实存在的省份、年份、科类、批次组合，生成：

- `province_score_api` 任务
- `special_score_api` 任务

生成结果会写入：

```text
ZhangShang\infra\db\seed\gaokao_school_48_generated_tasks.json
```

生成后再次执行导入命令，即可把这些任务同步到 `gaokao_url_registry`。

抓取北京 2025 综合类分省线接口，并写入 `gaokao_raw_document`：

```powershell
python ZhangShang\scripts\fetch_registry_item_to_raw.py --url-id school-48-province-score-api --province-id 11 --year 2025 --type-id 3 --page 1 --size 20 --all-pages
```

抓取北京 2025 综合类本科批专业分接口，并写入 `gaokao_raw_document`：

```powershell
python ZhangShang\scripts\fetch_registry_item_to_raw.py --url-id school-48-special-score-api --province-id 11 --year 2025 --type-id 3 --batch-id 14 --page 1 --size 20 --all-pages
```

注意：`special_score` 接口可能出现第一页返回 `numFound` 大于实际 `item` 数，但直接翻第 2 页失败的情况。当前脚本在 `--all-pages` 下会复用现有项目里的补全策略，通过 `special_plan` 和专业名搜索补齐专业分。

另一个关键点：部分年份/省份的专业分不能直接用空 `special_group` 请求，否则接口会返回“暂无数据”。当前脚本会读取 `data/meta/bupt_meta.json` 里的专业组信息，优先按 `special_group` 分组抓取，再合并去重。

查看 raw 层是否写入成功：

```powershell
python ZhangShang\scripts\check_raw_documents.py --url-id school-48-province-score-api --url-id school-48-special-score-api --summary
```

把 raw 层标准化写入 `gaokao_admission_fact`：

```powershell
python ZhangShang\scripts\normalize_raw_to_admission_fact.py --url-id school-48-province-score-api --url-id school-48-special-score-api
```

查看标准化结果：

```powershell
python ZhangShang\scripts\check_admission_facts.py --record-type major_line --province-id 11 --year 2025 --limit 5
```

真正的增量同步入口是总控脚本：

```powershell
python ZhangShang\scripts\run_pending_registry.py
```

该脚本只会处理 `gaokao_url_registry` 中 `status=pending` 且 `source_kind` 以 `_task` 结尾的记录。  
例如当前北京 2025 综合类样例中，URL 链接库包含两条可执行任务：

- `school-48-province-score-api-2025-beijing-zonghe`
- `school-48-special-score-api-2025-beijing-zonghe-bk`

执行后会自动写入：

- `gaokao_raw_document`
- `gaokao_admission_fact`

并把对应 URL 任务状态更新为 `synced`。

为了避免抓取过于频繁，总控脚本默认会：

- 每个任务之间等待 `2-3` 秒
- 任务失败后等待约 `10` 秒
- 每处理 `20` 条任务额外冷却 `60` 秒

小批量验证建议：

```powershell
python ZhangShang\scripts\run_pending_registry.py --limit 10
```

全量同步建议显式放大任务数量，并保留默认限速：

```powershell
python ZhangShang\scripts\run_pending_registry.py --limit 1000
```

如果接口出现频繁失败，应调慢：

```powershell
python ZhangShang\scripts\run_pending_registry.py --limit 100 --delay-seconds 5 --jitter-seconds 3 --request-delay-seconds 1.5 --cooldown-every 20 --cooldown-seconds 120
```

如果只想重跑某一年某类任务，例如恢复 2024 年专业分中被标记为 `no_data` 的任务：

```powershell
python ZhangShang\scripts\run_pending_registry.py --status no_data --year 2024 --page-type special_score_api --limit 3 --request-delay-seconds 1.5 --delay-seconds 8 --jitter-seconds 4
```

当前 `gaokao_admission_fact` 的 `dense_vector` 先使用全 0 向量占位，目的是先跑通结构化入库。后续接入 embedding 模型后，需要按 `search_text` 批量回填真实稠密向量。

## 8. 质量检查

每次同步完成前至少检查：

- 每条记录是否带来源信息
- 每条向量化文本是否非空
- 数值字段是否仍是数值，不是字符串化 JSON
- 结构化事实是否继承了关键过滤字段
- 重复运行时是否会产生重复业务记录