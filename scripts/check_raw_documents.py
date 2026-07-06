from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from pymilvus import MilvusClient


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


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


def find_first_list(value: object) -> list[object]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for key in ("item", "list", "data", "rows", "records"):
            if key in value:
                found = find_first_list(value[key])
                if found:
                    return found
        for child in value.values():
            found = find_first_list(child)
            if found:
                return found
    return []


def summarize_row(row: dict[str, object]) -> dict[str, object]:
    raw_json = row.get("raw_json")
    metadata = row.get("metadata_json")
    request_body = metadata.get("body", {}) if isinstance(metadata, dict) else {}
    records = find_first_list(raw_json)
    summary: dict[str, object] = {
        "document_id": row.get("document_id"),
        "url_id": row.get("url_id"),
        "response_status": row.get("response_status"),
        "title": row.get("title"),
        "request_body": request_body,
        "record_count_on_first_page": len(records),
    }
    if isinstance(raw_json, dict):
        summary["api_code"] = raw_json.get("code")
        summary["api_message"] = raw_json.get("message")
        summary["raw_json_keys"] = list(raw_json.keys())
        data = raw_json.get("data")
        if isinstance(data, dict):
            summary["data_keys"] = list(data.keys())
    if records:
        summary["first_record_preview"] = records[0]
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="查看 gaokao_raw_document 中的记录")
    parser.add_argument("--url-id", action="append", required=True)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--summary", action="store_true", help="只输出原始 JSON 的简要摘要")
    args = parser.parse_args()

    quoted_url_ids = ", ".join(json.dumps(url_id, ensure_ascii=False) for url_id in args.url_id)
    output_fields = [
        "document_id",
        "url_id",
        "page_type",
        "response_status",
        "response_format",
        "fetched_at",
        "title",
        "content_sha256",
        "metadata_json",
    ]
    if args.summary:
        output_fields.append("raw_json")

    rows = create_client().query(
        collection_name="gaokao_raw_document",
        filter=f"url_id in [{quoted_url_ids}]",
        limit=args.limit,
        output_fields=output_fields,
    )

    if args.summary:
        rows = [summarize_row(row) for row in rows]

    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
