---
name: gaokao-zilliz-pipeline
description: "用于维护和执行北邮掌上高考 gaokao.cn 到 Zilliz Cloud 的数据同步流水线；当需要更新 URL 链接库、生成任务、抓取 province_score/special_score、写入 gaokao_raw_document/gaokao_admission_fact、检查同步进度或继续扩展掌上高考数据源时使用。"
---

# 掌上高考 Zilliz 流水线

这个 Skill 把 `ZhangShang/` 里的掌上高考数据处理流程固定下来：后续只维护 URL 链接库，再运行统一脚本，就能把新增内容同步到 Zilliz Cloud。

## 使用前判断

先确认当前工作目录：

- 如果当前目录是 `YouZhiZhao-main`，命令使用 `ZhangShang\scripts\...`
- 如果当前目录是 `YouZhiZhao-main\ZhangShang`，命令使用 `scripts\...`

默认 Python 环境是 conda 环境 `youzhizhao`。先激活环境，再使用通用 `python` 命令：

```powershell
conda activate youzhizhao
python --version
```

Zilliz 连接信息必须放在 `ZhangShang/.env`，不要把 Token 写进文档或提交到 Git。

## 必读资料

按任务需要读取：

- 设计表结构或字段时，读 [references/output-schema.md](references/output-schema.md)
- 执行抓取、入库、检查同步状态时，读 [references/workflow.md](references/workflow.md)
- 解释字段给用户看时，优先读 `ZhangShang/plan/collection-字段说明.md`

## 固定原则

- 只把 URL 链接库作为人工维护入口。
- 所有可执行任务都写入 `gaokao_url_registry`，状态使用 `pending`、`running`、`synced`、`no_data`、`error`。
- 抓取结果先写入 `gaokao_raw_document`，再标准化写入 `gaokao_admission_fact`。
- 当前已稳定跑通 `province_score_api` 和 `special_score_api`；已落地 Collection 为 `gaokao_url_registry`、`gaokao_raw_document`、`gaokao_admission_fact`。
- 专业分必须优先按 `special_group` 分组抓取，再合并去重，否则部分年份/省份会被误判为“暂无数据”。
- 执行抓取时保留限速：任务间隔、随机抖动、失败后等待、批量冷却都不要随意取消。
- 重复运行必须使用稳定主键 upsert，不能产生重复业务记录。

## 常用入口

生成近五年任务：

```powershell
python ZhangShang\scripts\generate_registry_tasks.py --years 2021-2025
```

导入 URL 链接库：

```powershell
python ZhangShang\scripts\import_url_registry.py
```

执行待处理任务：

```powershell
python ZhangShang\scripts\run_pending_registry.py --limit 20 --request-delay-seconds 1.5 --delay-seconds 8 --jitter-seconds 4
```

查看总体进度：

```powershell
python ZhangShang\scripts\check_registry_progress.py
```

## 汇报

每次使用本 Skill 完成同步后，向用户汇报：

- URL 任务总数、`synced`、`pending`、`no_data`、`error`
- 本轮新增或恢复的年份、任务数、事实记录数
- `gaokao_admission_fact` 中 `province_line` 和 `major_line` 的数量
- 如果没跑完，说明剩余任务范围和推荐下一步
