from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from pymilvus import MilvusClient


load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
REGISTRY_PATH = BASE_DIR / "infra" / "db" / "seed" / "gaokao_school_48_url_registry.json"
GENERATED_TASKS_PATH = BASE_DIR / "infra" / "db" / "seed" / "gaokao_school_48_generated_tasks.json"
COLLECTION_NAME = "gaokao_url_registry"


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


def seed_paths() -> list[Path]:
    paths = [REGISTRY_PATH]
    if GENERATED_TASKS_PATH.exists():
        paths.append(GENERATED_TASKS_PATH)
    return paths


def truncate_utf8(value: object, max_bytes: int) -> str | None:
    if value is None:
        return None
    text = str(value)
    while len(text.encode("utf-8")) > max_bytes:
        text = text[:-1]
    return text


def normalize_registry_item(item: dict) -> dict:
    return {
        "url_id": truncate_utf8(item["url_id"], 128),
        "school_id": item["school_id"],
        "school_name": truncate_utf8(item["school_name"], 128),
        "source_name": truncate_utf8(item.get("source_name", "gaokao.cn"), 64),
        "page_type": truncate_utf8(item["page_type"], 64),
        "source_kind": truncate_utf8(item["source_kind"], 32),
        "url": truncate_utf8(item["url"], 1024),
        "http_method": truncate_utf8(item.get("http_method", "GET"), 16),
        "request_params_json": item.get("request_params_json", {}),
        "request_body_json": item.get("request_body_json", {}),
        "request_headers_json": item.get("request_headers_json", {}),
        "content_format": truncate_utf8(item.get("content_format", ""), 32),
        "province_id": item.get("province_id"),
        "province_name": truncate_utf8(item.get("province_name"), 64),
        "year": item.get("year"),
        "subject_type_id": item.get("subject_type_id"),
        "subject_type_name": truncate_utf8(item.get("subject_type_name"), 64),
        "batch_id": item.get("batch_id"),
        "batch_name": truncate_utf8(item.get("batch_name"), 64),
        "special_group": truncate_utf8(item.get("special_group"), 128),
        "dict_name": truncate_utf8(item.get("dict_name"), 128),
        "status": truncate_utf8(item.get("status", "pending"), 32),
        "priority": item.get("priority", 0),
        "last_seen_at": truncate_utf8(item.get("last_seen_at"), 64),
        "last_synced_at": truncate_utf8(item.get("last_synced_at"), 64),
        "notes": truncate_utf8(item.get("notes", ""), 2048),
        "search_text": truncate_utf8(item.get("search_text", ""), 8192),
    }


def load_registry_rows() -> list[dict]:
    rows: list[dict] = []
    for path in seed_paths():
        payload = json.loads(path.read_text(encoding="utf-8"))
        rows.extend(normalize_registry_item(item) for item in payload)
    return list({row["url_id"]: row for row in rows}.values())


def preserve_remote_status(client: MilvusClient, rows: list[dict]) -> list[dict]:
    if not rows:
        return rows

    existing_rows: list[dict] = []
    chunk_size = 100
    for start in range(0, len(rows), chunk_size):
        chunk = rows[start : start + chunk_size]
        quoted_url_ids = ", ".join(json.dumps(row["url_id"], ensure_ascii=False) for row in chunk)
        existing_rows.extend(
            client.query(
                collection_name=COLLECTION_NAME,
                filter=f"url_id in [{quoted_url_ids}]",
                limit=len(chunk),
                output_fields=["url_id", "status", "last_seen_at", "last_synced_at", "notes"],
            )
        )
    existing_by_id = {row["url_id"]: row for row in existing_rows}
    merged_rows: list[dict] = []
    for row in rows:
        existing = existing_by_id.get(row["url_id"])
        if existing:
            row = dict(row)
            row["status"] = existing.get("status") or row.get("status")
            row["last_seen_at"] = existing.get("last_seen_at") or row.get("last_seen_at")
            row["last_synced_at"] = existing.get("last_synced_at") or row.get("last_synced_at")
            row["notes"] = existing.get("notes") or row.get("notes")
        merged_rows.append(row)
    return merged_rows


def main() -> None:
    parser = argparse.ArgumentParser(description="导入 gaokao_url_registry URL 链接库")
    parser.add_argument("--reset-status", action="store_true", help="使用 seed 中的状态覆盖云端运行状态")
    args = parser.parse_args()

    client = create_client()
    rows = load_registry_rows()
    if not args.reset_status:
        rows = preserve_remote_status(client, rows)
    result = client.upsert(collection_name=COLLECTION_NAME, data=rows)
    print(f"已导入 {len(rows)} 条 URL 链接记录。")
    print("导入来源:")
    for path in seed_paths():
        print(f"- {path}")
    print(f"upsert 返回: {result}")
    records = client.query(
        collection_name=COLLECTION_NAME,
        filter="school_id == 48",
        limit=1000,
        output_fields=["url_id", "page_type", "source_kind", "status", "priority"],
    )
    summary: dict[str, int] = {}
    for record in records:
        key = f"{record.get('source_kind')}|{record.get('status')}"
        summary[key] = summary.get(key, 0) + 1
    print("当前 school_id=48 的链接记录统计：")
    for key, count in sorted(summary.items()):
        print(f"- {key}: {count}")
    print("前 20 条记录：")
    for record in records[:20]:
        print(record)


if __name__ == "__main__":
    main()
