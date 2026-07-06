# ZhangShang 掌上高考数据流水线

本仓库把掌上高考 `gaokao.cn` 中北京邮电大学本科招生数据整理成可同步到 Zilliz Cloud 的数据流水线。
本仓库目标是固化一套可复用的数据处理流程：后续只维护 URL 链接库，系统即可自动抓取新增内容、保存原始响应、标准化招生信息，并写入 Zilliz Cloud。

## 已完成成果

- 设计并落地 3 个 Zilliz Collection：
- `gaokao_url_registry`：URL 链接库和同步任务表
- `gaokao_raw_document`：原始响应快照表
- `gaokao_admission_fact`：结构化招生事实表
- 完成北邮 2021-2025 年掌上高考分省线与专业分任务生成、抓取、标准化和入库。
- 将处理流程固化为 Codex Skill：`.codex/skills/gaokao-zilliz-pipeline/`
- 提供云端任务进度检查脚本，用于确认 URL 任务同步状态。

## Zilliz 数据预览

当前 Zilliz Cloud 中使用的 Collection 为：

- `gaokao_raw_document`
- `gaokao_admission_fact`
- `gaokao_url_registry`

![Zilliz Cloud 中 gaokao_admission_fact 数据预览](docs/images/zilliz.png)

## 目录结构

```text
ZhangShang/
  .codex/skills/gaokao-zilliz-pipeline/  # 固化后的 Codex Skill
  infra/db/seed/                         # URL 链接库和生成任务
  plan/collection-字段说明.md              # Collection 字段中文说明
  scripts/                               # 建表、导入、抓取、标准化、检查脚本
  .env.example                           # 环境变量模板
  requirements.txt                       # Python 依赖
```

## 环境准备

建议使用独立 conda 环境：

```powershell
conda create -n youzhizhao python=3.11
conda activate youzhizhao
pip install -r requirements.txt
```

复制 `.env.example` 为 `.env`，并填写自己的 Zilliz Cloud 连接信息：

```text
ZILLIZ_URI=https://your-cluster.serverless.ali-cn-hangzhou.cloud.zilliz.com.cn
ZILLIZ_TOKEN=your-token-here
ZILLIZ_EMBEDDING_DIM=1536
```

不要把 `.env` 上传到 GitHub。

## 常用命令

生成 2021-2025 任务：

```powershell
python scripts/generate_registry_tasks.py --years 2021-2025
```

导入 URL 链接库：

```powershell
python scripts/import_url_registry.py
```

执行待处理任务：

```powershell
python scripts/run_pending_registry.py --limit 20 --request-delay-seconds 1.5 --delay-seconds 8 --jitter-seconds 4
```

查看任务进度：

```powershell
python scripts/check_registry_progress.py
```

## 数据抓取注意事项

- 掌上高考接口需要签名，请复用现有脚本，不要直接裸请求。
- 专业分 `special_score` 需要优先按 `special_group` 分组抓取，否则部分省份会误判为“暂无数据”。
- 抓取时保留请求间隔，不要取消限速参数。
- 脚本使用稳定主键 upsert，重复运行不会产生重复业务记录。

## Skill 使用方式

本项目已将流程固化为 Codex Skill：

```text
.codex/skills/gaokao-zilliz-pipeline/
```

在 Codex 中可以这样调用：

```text
使用 $gaokao-zilliz-pipeline 检查 URL 链接库，并同步新增 pending 任务到 Zilliz
```

Skill 会引导 Codex 优先读取：

- `references/output-schema.md`
- `references/workflow.md`
- `plan/collection-字段说明.md`
