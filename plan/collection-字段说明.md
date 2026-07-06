# Collection 字段说明

这份文档用于统一记录当前实际使用的 Collection 字段中文含义。  

## 1. `gaokao_url_registry`

### 基础标识字段

- `url_id` // 这条链接记录的唯一标识
- `school_id` // 学校 ID
- `school_name` // 学校名称
- `source_name` // 数据来源名称

### 来源类型字段

- `page_type` // 页面或接口类型
- `source_kind` // 来源类别，例如网页、接口、静态文件；以 `_task` 结尾时表示可被同步脚本直接执行
- `url` // 实际访问的链接地址
- `http_method` // 请求方法，例如 GET 或 POST
- `content_format` // 返回内容格式，例如 html 或 json

### 请求参数字段

- `request_params_json` // 请求地址上的参数模板；可执行任务中应写入本次抓取需要的省份、年份、科类等参数
- `request_body_json` // 请求体参数模板；可执行任务中应写入本次抓取需要的接口参数
- `request_headers_json` // 请求头参数模板

### 业务范围字段

- `province_id` // 省份 ID
- `province_name` // 省份名称
- `year` // 年份
- `subject_type_id` // 科类或选科类型 ID
- `subject_type_name` // 科类或选科类型名称
- `batch_id` // 批次 ID
- `batch_name` // 批次名称
- `special_group` // 专业组标识
- `dict_name` // 字典名称或静态配置名称

### 调度状态字段

- `status` // 当前同步状态，例如 `template`、`pending`、`running`、`synced`、`no_data`、`error`
- `priority` // 同步优先级
- `last_seen_at` // 最近一次确认该链接仍有效的时间
- `last_synced_at` // 最近一次同步到数据库的时间
- `notes` // 人工备注说明

### 检索字段

- `search_text` // 用于检索的拼接文本
- `sparse_vector` // 由 `search_text` 生成的 BM25 稀疏向量

## 2. `gaokao_admission_fact`

### 基础标识字段

- `fact_id` // 这条招生事实记录的唯一标识
- `document_id` // 对应原始文档 ID
- `school_id` // 学校 ID
- `school_name` // 学校名称

### 分类字段

- `record_type` // 记录类型，例如分省线、专业分、招生计划
- `province_id` // 省份 ID
- `province_name` // 省份名称
- `year` // 年份
- `subject_type_id` // 科类或选科类型 ID
- `subject_type_name` // 科类或选科类型名称
- `batch_id` // 批次 ID
- `batch_name` // 批次名称
- `admission_type` // 招生类型
- `score_group_name` // 专业组名称
- `subject_requirement` // 选科要求

### 专业相关字段

- `major_name` // 专业名称
- `major_remark` // 专业备注说明
- `special_group` // 专业组标识
- `school_special_id` // 学校专业记录 ID
- `school_special_status` // 学校专业记录状态

### 分数与人数字段

- `min_score` // 最低分
- `average_score` // 平均分
- `min_rank` // 最低位次
- `line_diff` // 线差
- `recruit_count` // 招生人数或计划人数原始字段
- `admit_count` // 录取人数
- `plan_count` // 招生计划人数

### 其他业务字段

- `tuition` // 学费说明
- `study_years` // 学制说明
- `campus_name` // 校区名称
- `source_uri` // 原始接口标识
- `ext_json` // 暂未单独拆字段的扩展信息

### 检索字段

- `search_text` // 用于语义检索和关键词检索的拼接文本
- `dense_vector` // 由 `search_text` 生成的稠密向量
- `sparse_vector` // 由 `search_text` 生成的 BM25 稀疏向量

## 3. `gaokao_raw_document`

### 基础标识字段

- `document_id` // 原始文档记录的唯一标识
- `url_id` // 对应 URL 链接库中的来源 ID
- `school_id` // 学校 ID
- `school_name` // 学校名称

### 来源与抓取字段

- `page_type` // 这份原始文档对应的页面或接口类型
- `source_kind` // 来源类别，例如网页、接口、静态文件
- `source_url` // 实际抓取的来源地址
- `canonical_url` // 规范化后的标准地址
- `response_status` // 抓取返回的状态码
- `response_format` // 返回内容格式，例如 html 或 json
- `fetched_at` // 抓取发生的时间
- `content_sha256` // 原始内容的哈希值
- `title` // 页面标题或接口内容标题

### 原始内容字段

- `raw_json` // 原始 JSON 响应内容
- `raw_html` // 原始 HTML 页面内容
- `raw_text` // 从原始内容提取出的初步文本
- `clean_text` // 去噪清洗后的可读文本
- `metadata_json` // 其他原始元信息

### 检索字段

- `dense_vector` // 由 `clean_text` 生成的稠密向量
- `sparse_vector` // 由 `clean_text` 生成的 BM25 稀疏向量
