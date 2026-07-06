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


def build_filter(args: argparse.Namespace) -> str:
    parts = ["school_id == 48"]
    if args.record_type:
        parts.append(f"record_type == {json.dumps(args.record_type, ensure_ascii=False)}")
    if args.province_id is not None:
        parts.append(f"province_id == {args.province_id}")
    if args.year is not None:
        parts.append(f"year == {args.year}")
    return " and ".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description="查看 gaokao_admission_fact 中的标准化招生事实")
    parser.add_argument("--record-type", choices=["province_line", "major_line", "major_plan"])
    parser.add_argument("--province-id", type=int)
    parser.add_argument("--year", type=int)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--count-only", action="store_true", help="只输出符合条件的记录数")
    args = parser.parse_args()

    rows = create_client().query(
        collection_name="gaokao_admission_fact",
        filter=build_filter(args),
        limit=args.limit,
        output_fields=[
            "fact_id",
            "document_id",
            "record_type",
            "school_name",
            "province_name",
            "year",
            "subject_type_name",
            "batch_name",
            "admission_type",
            "score_group_name",
            "subject_requirement",
            "major_name",
            "min_score",
            "average_score",
            "min_rank",
            "line_diff",
            "admit_count",
            "source_uri",
            "search_text",
        ],
    )
    if args.count_only:
        print(len(rows))
        return
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
