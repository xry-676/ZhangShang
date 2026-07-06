from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any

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


def embedding_dim() -> int:
    return int(os.getenv("ZILLIZ_EMBEDDING_DIM", "1536"))


def to_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    text = str(value).strip()
    if not text or text in {"-", "--", "—", "暂无"}:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def to_text(value: Any, *, max_length: int | None = None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if max_length is not None:
        while len(text.encode("utf-8")) > max_length:
            text = text[:-1]
    return text


def extract_records(raw_json: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not isinstance(raw_json, dict):
        return []
    data = raw_json.get("data")
    if isinstance(data, dict) and isinstance(data.get("item"), list):
        return [item for item in data["item"] if isinstance(item, dict)]
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    return []


def request_body(raw_doc: dict[str, Any]) -> dict[str, Any]:
    metadata = raw_doc.get("metadata_json") or {}
    if not isinstance(metadata, dict):
        return {}
    body = metadata.get("body") or {}
    return body if isinstance(body, dict) else {}


def registry_context(raw_doc: dict[str, Any]) -> dict[str, Any]:
    metadata = raw_doc.get("metadata_json") or {}
    if not isinstance(metadata, dict):
        return {}
    context = metadata.get("registry_context") or {}
    return context if isinstance(context, dict) else {}


def context_key(*, province_id: int | None, year: int | None, subject_type_id: int | None, batch_id: int | None) -> tuple[int | None, int | None, int | None, int | None]:
    return province_id, year, subject_type_id, batch_id


def build_context_map(raw_docs: list[dict[str, Any]]) -> dict[tuple[int | None, int | None, int | None, int | None], dict[str, Any]]:
    context: dict[tuple[int | None, int | None, int | None, int | None], dict[str, Any]] = {}
    for raw_doc in raw_docs:
        if raw_doc.get("page_type") != "province_score_api":
            continue
        body = request_body(raw_doc)
        province_id = to_int(body.get("local_province_id"))
        subject_type_id = to_int(body.get("local_type_id"))
        year = to_int(body.get("year"))
        for record in extract_records(raw_doc.get("raw_json")):
            batch_id = to_int(record.get("local_batch_id"))
            key = context_key(
                province_id=province_id,
                year=year,
                subject_type_id=subject_type_id,
                batch_id=batch_id,
            )
            context[key] = {
                "province_name": to_text(record.get("local_province_name")),
                "subject_type_name": to_text(record.get("local_type_name")),
                "batch_name": to_text(record.get("local_batch_name")),
            }
    return context


def stable_fact_id(record_type: str, parts: dict[str, Any]) -> str:
    payload = json.dumps(parts, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha1(payload.encode("utf-8")).hexdigest()
    return f"{record_type}-{digest[:24]}"


def build_search_text(row: dict[str, Any]) -> str:
    labels = [
        row.get("school_name"),
        row.get("year"),
        row.get("province_name") or row.get("province_id"),
        row.get("subject_type_name") or row.get("subject_type_id"),
        row.get("batch_name") or row.get("batch_id"),
        row.get("admission_type"),
        row.get("score_group_name"),
        row.get("subject_requirement"),
        row.get("major_name"),
        row.get("major_remark"),
        f"记录类型 {row.get('record_type')}" if row.get("record_type") else None,
        f"最低分 {row.get('min_score')}" if row.get("min_score") is not None else None,
        f"平均分 {row.get('average_score')}" if row.get("average_score") is not None else None,
        f"最低位次 {row.get('min_rank')}" if row.get("min_rank") is not None else None,
        f"线差 {row.get('line_diff')}" if row.get("line_diff") is not None else None,
        f"录取人数 {row.get('admit_count')}" if row.get("admit_count") is not None else None,
    ]
    return to_text(
        " ".join(str(item) for item in labels if item not in (None, "")).strip(),
        max_length=8192,
    ) or ""


def base_fact(raw_doc: dict[str, Any], record_type: str, body: dict[str, Any]) -> dict[str, Any]:
    context = registry_context(raw_doc)
    return {
        "document_id": raw_doc["document_id"],
        "school_id": to_int(raw_doc.get("school_id")) or 0,
        "school_name": to_text(raw_doc.get("school_name"), max_length=128) or "",
        "record_type": record_type,
        "province_id": to_int(body.get("local_province_id")) or to_int(context.get("province_id")),
        "province_name": to_text(context.get("province_name"), max_length=64),
        "year": to_int(body.get("year")) or to_int(context.get("year")),
        "subject_type_id": to_int(body.get("local_type_id")) or to_int(context.get("subject_type_id")),
        "subject_type_name": to_text(context.get("subject_type_name"), max_length=64),
        "batch_id": to_int(body.get("local_batch_id")) or to_int(context.get("batch_id")),
        "batch_name": to_text(context.get("batch_name"), max_length=64),
        "admission_type": None,
        "score_group_name": None,
        "subject_requirement": None,
        "major_name": None,
        "major_remark": None,
        "min_score": None,
        "average_score": None,
        "min_rank": None,
        "line_diff": None,
        "recruit_count": None,
        "admit_count": None,
        "plan_count": None,
        "tuition": None,
        "study_years": None,
        "campus_name": None,
        "special_group": None,
        "school_special_id": None,
        "school_special_status": None,
        "source_uri": to_text(body.get("uri"), max_length=128),
        "ext_json": {},
    }


def normalize_province_line(raw_doc: dict[str, Any], record: dict[str, Any], index: int) -> dict[str, Any]:
    body = request_body(raw_doc)
    row = base_fact(raw_doc, "province_line", body)
    row.update(
        {
            "school_id": to_int(record.get("school_id")) or row["school_id"],
            "school_name": to_text(record.get("name"), max_length=128) or row["school_name"],
            "province_name": to_text(record.get("local_province_name"), max_length=64),
            "year": to_int(record.get("year")) or row["year"],
            "batch_id": to_int(record.get("local_batch_id")),
            "batch_name": to_text(record.get("local_batch_name"), max_length=64),
            "subject_type_name": to_text(record.get("local_type_name"), max_length=64),
            "admission_type": to_text(record.get("zslx_name"), max_length=64),
            "score_group_name": to_text(record.get("sg_name"), max_length=128),
            "subject_requirement": to_text(record.get("sg_info"), max_length=512),
            "min_score": to_int(record.get("min")),
            "min_rank": to_int(record.get("min_section")),
            "line_diff": to_int(record.get("diff")),
            "recruit_count": to_int(record.get("num")),
            "special_group": to_text(record.get("special_group"), max_length=128),
            "ext_json": {
                "raw_index": index,
                "raw_record": record,
                "source_url_id": raw_doc.get("url_id"),
            },
        }
    )
    key_parts = {
        "school_id": row["school_id"],
        "province_id": row["province_id"],
        "year": row["year"],
        "subject_type_id": row["subject_type_id"],
        "batch_id": row["batch_id"],
        "admission_type": row["admission_type"],
        "score_group_name": row["score_group_name"],
        "special_group": row["special_group"],
    }
    row["fact_id"] = stable_fact_id(row["record_type"], key_parts)
    row["search_text"] = build_search_text(row)
    row["dense_vector"] = [0.0] * embedding_dim()
    return row


def normalize_major_line(
    raw_doc: dict[str, Any],
    record: dict[str, Any],
    index: int,
    context: dict[tuple[int | None, int | None, int | None, int | None], dict[str, Any]],
) -> dict[str, Any]:
    body = request_body(raw_doc)
    row = base_fact(raw_doc, "major_line", body)
    key = context_key(
        province_id=row["province_id"],
        year=row["year"],
        subject_type_id=row["subject_type_id"],
        batch_id=row["batch_id"],
    )
    row.update(context.get(key, {}))
    row.update(
        {
            "admission_type": to_text(record.get("zslx_name"), max_length=64),
            "score_group_name": to_text(record.get("sg_name"), max_length=128),
            "subject_requirement": to_text(record.get("sg_info"), max_length=512),
            "major_name": to_text(record.get("sp_name"), max_length=256),
            "major_remark": to_text(record.get("remark"), max_length=4096),
            "min_score": to_int(record.get("min")),
            "average_score": to_int(record.get("average")),
            "min_rank": to_int(record.get("min_section")),
            "line_diff": to_int(record.get("diff")),
            "admit_count": to_int(record.get("lq_num")),
            "school_special_id": to_int(record.get("school_special_id")),
            "school_special_status": to_int(record.get("school_special_status")),
            "ext_json": {
                "raw_index": index,
                "raw_record": record,
                "source_url_id": raw_doc.get("url_id"),
            },
        }
    )
    key_parts = {
        "school_id": row["school_id"],
        "province_id": row["province_id"],
        "year": row["year"],
        "subject_type_id": row["subject_type_id"],
        "batch_id": row["batch_id"],
        "score_group_name": row["score_group_name"],
        "major_name": row["major_name"],
        "school_special_id": row["school_special_id"],
    }
    row["fact_id"] = stable_fact_id(row["record_type"], key_parts)
    row["search_text"] = build_search_text(row)
    row["dense_vector"] = [0.0] * embedding_dim()
    return row


def normalize_raw_docs(raw_docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    context = build_context_map(raw_docs)
    for raw_doc in raw_docs:
        page_type = raw_doc.get("page_type")
        records = extract_records(raw_doc.get("raw_json"))
        for index, record in enumerate(records):
            if page_type == "province_score_api":
                rows.append(normalize_province_line(raw_doc, record, index))
            elif page_type == "special_score_api":
                rows.append(normalize_major_line(raw_doc, record, index, context))

    deduped: dict[str, dict[str, Any]] = {}
    for row in rows:
        deduped[row["fact_id"]] = row
    return list(deduped.values())


def main() -> None:
    parser = argparse.ArgumentParser(description="把 gaokao_raw_document 标准化写入 gaokao_admission_fact")
    parser.add_argument("--url-id", action="append", required=True)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    quoted_url_ids = ", ".join(json.dumps(url_id, ensure_ascii=False) for url_id in args.url_id)
    client = create_client()
    raw_docs = client.query(
        collection_name="gaokao_raw_document",
        filter=f"url_id in [{quoted_url_ids}]",
        limit=args.limit,
        output_fields=[
            "document_id",
            "url_id",
            "school_id",
            "school_name",
            "page_type",
            "raw_json",
            "metadata_json",
        ],
    )
    rows = normalize_raw_docs(raw_docs)
    print(f"读取 raw_document: {len(raw_docs)} 条")
    print(f"生成 admission_fact: {len(rows)} 条")
    if rows:
        preview = [
            {
                key: value
                for key, value in row.items()
                if key not in {"dense_vector", "ext_json"}
            }
            for row in rows[:3]
        ]
        print("前 3 条预览:")
        print(json.dumps(preview, ensure_ascii=False, indent=2))

    if args.dry_run or not rows:
        return

    result = client.upsert(collection_name="gaokao_admission_fact", data=rows)
    print(f"已写入 gaokao_admission_fact: {result}")


if __name__ == "__main__":
    main()
