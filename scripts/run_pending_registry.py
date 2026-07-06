from __future__ import annotations

import argparse
import json
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from dotenv import load_dotenv
from pymilvus import MilvusClient

from fetch_registry_item_to_raw import (
    build_document_row,
    fetch_all_api_via_existing_pipeline,
    fetch_via_registry,
)
from normalize_raw_to_admission_fact import normalize_raw_docs


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

URL_COLLECTION = "gaokao_url_registry"
RAW_COLLECTION = "gaokao_raw_document"
FACT_COLLECTION = "gaokao_admission_fact"
TASK_SOURCE_KINDS = {"api_task", "page_task", "static_json_task"}
FACT_PAGE_TYPES = {"province_score_api", "special_score_api"}

REGISTRY_OUTPUT_FIELDS = [
    "url_id",
    "school_id",
    "school_name",
    "source_name",
    "page_type",
    "source_kind",
    "url",
    "http_method",
    "request_params_json",
    "request_body_json",
    "request_headers_json",
    "content_format",
    "province_id",
    "province_name",
    "year",
    "subject_type_id",
    "subject_type_name",
    "batch_id",
    "batch_name",
    "special_group",
    "dict_name",
    "status",
    "priority",
    "last_seen_at",
    "last_synced_at",
    "notes",
    "search_text",
]


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"缺少环境变量: {name}")
    return value


def create_client() -> MilvusClient:
    return MilvusClient(
        uri=required_env("ZILLIZ_URI"),
        token=required_env("ZILLIZ_TOKEN"),
    )


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def to_int(value: Any, default: int | None = None) -> int | None:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def first_present(*values: Any) -> Any:
    for value in values:
        if value is not None and value != "":
            return value
    return None


def build_filter(args: argparse.Namespace) -> str:
    if args.url_id:
        quoted = ", ".join(json.dumps(url_id, ensure_ascii=False) for url_id in args.url_id)
        return f"url_id in [{quoted}]"
    quoted_source_kinds = ", ".join(json.dumps(kind, ensure_ascii=False) for kind in sorted(TASK_SOURCE_KINDS))
    filters = [
        f"status == {json.dumps(args.status, ensure_ascii=False)}",
        f"source_kind in [{quoted_source_kinds}]",
    ]
    if args.year is not None:
        filters.append(f"year == {args.year}")
    if args.page_type:
        filters.append(f"page_type == {json.dumps(args.page_type, ensure_ascii=False)}")
    return " and ".join(filters)


def load_tasks(client: MilvusClient, args: argparse.Namespace) -> list[dict[str, Any]]:
    rows = client.query(
        collection_name=URL_COLLECTION,
        filter=build_filter(args),
        limit=args.limit if args.url_id else args.scan_limit,
        output_fields=REGISTRY_OUTPUT_FIELDS,
    )
    tasks = [row for row in rows if row.get("source_kind") in TASK_SOURCE_KINDS]
    tasks.sort(key=lambda row: int(row.get("priority") or 0), reverse=True)
    return tasks[: args.limit]


def append_note(existing: str | None, message: str) -> str:
    text = f"{existing or ''}\n{message}".strip()
    if len(text) <= 2048:
        return text
    return text[-2048:]


def update_task_status(
    client: MilvusClient,
    task: dict[str, Any],
    *,
    status: str,
    message: str,
    now: str,
) -> None:
    updated = dict(task)
    updated["status"] = status
    updated["last_seen_at"] = now
    if status in {"synced", "no_data"}:
        updated["last_synced_at"] = now
    updated["notes"] = append_note(task.get("notes"), f"[{now}] {message}")
    client.upsert(collection_name=URL_COLLECTION, data=[updated])


def registry_context(task: dict[str, Any]) -> dict[str, Any]:
    return {
        "url_id": task.get("url_id"),
        "province_id": task.get("province_id"),
        "province_name": task.get("province_name"),
        "year": task.get("year"),
        "subject_type_id": task.get("subject_type_id"),
        "subject_type_name": task.get("subject_type_name"),
        "batch_id": task.get("batch_id"),
        "batch_name": task.get("batch_name"),
        "special_group": task.get("special_group"),
        "dict_name": task.get("dict_name"),
    }


def attach_registry_context(fetched: dict[str, Any], task: dict[str, Any]) -> dict[str, Any]:
    metadata = dict(fetched.get("metadata_json") or {})
    metadata["registry_context"] = registry_context(task)
    fetched["metadata_json"] = metadata
    return fetched


def build_task_args(task: dict[str, Any], args: argparse.Namespace) -> SimpleNamespace:
    body = task.get("request_body_json") or {}
    return SimpleNamespace(
        url_id=task["url_id"],
        province_id=to_int(first_present(task.get("province_id"), body.get("local_province_id"))),
        year=to_int(first_present(task.get("year"), body.get("year"))),
        type_id=to_int(first_present(task.get("subject_type_id"), body.get("local_type_id"))),
        batch_id=to_int(first_present(task.get("batch_id"), body.get("local_batch_id"))),
        page=to_int(body.get("page"), 1) or 1,
        size=to_int(body.get("size"), args.page_size) or args.page_size,
        special_group=first_present(task.get("special_group"), body.get("special_group"), "") or "",
        like_spname=first_present(body.get("like_spname"), "") or "",
        sg_xuanke=first_present(body.get("sg_xuanke"), "") or "",
        all_pages=not args.single_page,
        max_pages=args.max_pages,
        request_delay_seconds=args.request_delay_seconds,
    )


def fetch_task(task: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    task_args = build_task_args(task, args)
    if task_args.all_pages and "api-gaokao.zjzw.cn/apidata/web" in task["url"]:
        fetched = fetch_all_api_via_existing_pipeline(task, task_args)
    else:
        fetched = fetch_via_registry(task, task_args)
    return attach_registry_context(fetched, task)


def process_task(client: MilvusClient, task: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    now = utc_now()
    if not args.dry_run:
        update_task_status(client, task, status="running", message="开始同步", now=now)

    fetched = fetch_task(task, args)
    raw_row = build_document_row(task, fetched)
    fact_rows: list[dict[str, Any]] = []

    if not args.dry_run:
        client.upsert(collection_name=RAW_COLLECTION, data=[raw_row])

    if not args.no_normalize and task.get("page_type") in FACT_PAGE_TYPES:
        fact_rows = normalize_raw_docs([raw_row])
        if fact_rows and not args.dry_run:
            client.upsert(collection_name=FACT_COLLECTION, data=fact_rows)

    if not args.dry_run:
        update_task_status(
            client,
            task,
            status="synced",
            message=f"同步成功 raw_document={raw_row['document_id']} admission_fact={len(fact_rows)}",
            now=utc_now(),
        )

    return {
        "url_id": task["url_id"],
        "raw_document_id": raw_row["document_id"],
        "fact_count": len(fact_rows),
    }


def sleep_after_task(index: int, total: int, args: argparse.Namespace, *, failed: bool) -> None:
    if index >= total - 1:
        return

    delay = args.error_delay_seconds if failed else args.delay_seconds
    if args.jitter_seconds > 0:
        delay += random.uniform(0, args.jitter_seconds)
    if delay <= 0:
        return

    print(f"等待 {delay:.1f} 秒后继续下一条任务...")
    time.sleep(delay)

    completed = index + 1
    if args.cooldown_every > 0 and completed % args.cooldown_every == 0:
        cooldown = args.cooldown_seconds
        if cooldown > 0:
            print(f"已连续处理 {completed} 条任务，冷却 {cooldown:.1f} 秒...")
            time.sleep(cooldown)


def is_no_data_error(exc: Exception) -> bool:
    message = str(exc)
    return "1010006" in message and "暂无数据" in message


def main() -> None:
    parser = argparse.ArgumentParser(description="执行 gaokao_url_registry 中的 pending 任务")
    parser.add_argument("--status", default="pending", help="默认处理 status=pending 的任务")
    parser.add_argument("--url-id", action="append", help="只处理指定 URL 任务；可重复传入")
    parser.add_argument("--year", type=int, help="只处理指定年份的任务")
    parser.add_argument("--page-type", help="只处理指定 page_type 的任务")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--scan-limit", type=int, default=1000, help="按状态扫描的最大任务数，排序后再取 limit")
    parser.add_argument("--page-size", type=int, default=20)
    parser.add_argument("--max-pages", type=int, default=50)
    parser.add_argument("--single-page", action="store_true", help="不做全量分页/补全，只抓单页")
    parser.add_argument("--no-normalize", action="store_true", help="只写 raw_document，不写 admission_fact")
    parser.add_argument("--request-delay-seconds", type=float, default=0.8, help="掌上高考 API 内部请求间隔秒数")
    parser.add_argument("--delay-seconds", type=float, default=2.0, help="每个任务之间的基础等待秒数")
    parser.add_argument("--jitter-seconds", type=float, default=1.0, help="每个任务之间额外随机等待秒数")
    parser.add_argument("--error-delay-seconds", type=float, default=10.0, help="任务失败后的等待秒数")
    parser.add_argument("--cooldown-every", type=int, default=20, help="每处理多少个任务后额外冷却一次")
    parser.add_argument("--cooldown-seconds", type=float, default=60.0, help="批量冷却秒数")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    client = create_client()
    tasks = load_tasks(client, args)
    print(f"待处理任务数: {len(tasks)}")
    if args.dry_run:
        for task in tasks:
            print(f"- {task['url_id']} | {task.get('page_type')} | {task.get('status')}")
        return

    results: list[dict[str, Any]] = []
    for index, task in enumerate(tasks):
        failed = False
        print(f"开始处理: {task['url_id']}")
        try:
            result = process_task(client, task, args)
            results.append(result)
            print(
                f"同步成功: {result['url_id']} | "
                f"raw={result['raw_document_id']} | facts={result['fact_count']}"
            )
        except Exception as exc:  # noqa: BLE001
            failed = True
            if is_no_data_error(exc):
                message = f"接口暂无数据: {type(exc).__name__}: {exc}"
                update_task_status(client, task, status="no_data", message=message, now=utc_now())
                print(f"{task['url_id']} {message}")
            else:
                message = f"同步失败: {type(exc).__name__}: {exc}"
                update_task_status(client, task, status="error", message=message, now=utc_now())
                print(f"{task['url_id']} {message}")
        sleep_after_task(index, len(tasks), args, failed=failed)

    print("同步汇总:")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
