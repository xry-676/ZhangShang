# 输出格式参考

## 总体目标

- 链接库可维护
- 原始数据可追溯
- 结构化事实可筛选
- 文本内容可检索

## Zilliz Cloud 设计注意点

- 每个 Collection 都必须有主键
- 每个 Collection 至少要有一个向量字段
- 过滤条件尽量放在标量字段中
- 向量化输入必须是可读文本，不要直接使用整段 JSON

## Collection 说明

### `gaokao_url_registry`

用途：

- 维护 URL 链接库
- 作为增量同步入口
- 记录同步状态

关键字段：

- `url_id`
- `school_id`
- `school_name`
- `page_type`
- `source_kind`
- `url`
- `http_method`
- `request_params_json`
- `request_body_json`
- `province_id`
- `province_name`
- `year`
- `status`
- `priority`
- `last_synced_at`
- `notes`
- `search_text`

建议向量字段：

- `search_text`

### `gaokao_raw_document`

用途：

- 保存原始 HTML、原始 JSON、清洗文本和响应元数据

关键字段：

- `document_id`
- `url_id`
- `page_type`
- `source_kind`
- `source_url`
- `response_status`
- `response_format`
- `fetched_at`
- `content_sha256`
- `title`
- `raw_json`
- `raw_html`
- `raw_text`
- `clean_text`
- `metadata_json`

建议向量字段：

- `clean_text`

### `gaokao_admission_fact`

用途：

- 保存分省线
- 保存专业分
- 保存招生计划

关键字段：

- `fact_id`
- `document_id`
- `school_id`
- `school_name`
- `record_type`
- `province_id`
- `province_name`
- `year`
- `subject_type_id`
- `subject_type_name`
- `batch_id`
- `batch_name`
- `admission_type`
- `score_group_name`
- `subject_requirement`
- `major_name`
- `major_remark`
- `min_score`
- `average_score`
- `min_rank`
- `line_diff`
- `recruit_count`
- `admit_count`
- `plan_count`
- `special_group`
- `school_special_id`
- `source_uri`
- `ext_json`
- `search_text`

建议向量字段：

- `search_text`

字段约定：

- `record_type = province_line` 表示分省线
- `record_type = major_line` 表示专业分
- `record_type = major_plan` 表示招生计划

## 主键建议

- `url_id`：`source_kind + url + 请求签名` 哈希
- `document_id`：`url_id + 内容 checksum` 哈希
- `fact_id`：稳定业务键哈希
