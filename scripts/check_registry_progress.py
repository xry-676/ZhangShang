from __future__ import annotations

import json
import os
from collections import Counter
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


def main() -> None:
    rows = create_client().query(
        collection_name="gaokao_url_registry",
        filter='source_kind in ["api_task", "page_task", "static_json_task"]',
        limit=1000,
        output_fields=["url_id", "page_type", "source_kind", "status", "year"],
    )

    by_status = Counter(str(row.get("status")) for row in rows)
    by_type_status = Counter(
        f"{row.get('page_type')}|{row.get('status')}" for row in rows
    )
    by_year_status = Counter(
        f"{row.get('year')}|{row.get('status')}" for row in rows
    )

    print(
        json.dumps(
            {
                "total_tasks": len(rows),
                "by_status": dict(sorted(by_status.items())),
                "by_type_status": dict(sorted(by_type_status.items())),
                "by_year_status": dict(sorted(by_year_status.items(), reverse=True)),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
