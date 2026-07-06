from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent
META_PATH = PROJECT_ROOT / "data" / "meta" / "bupt_meta.json"
BASE_REGISTRY_PATH = BASE_DIR / "infra" / "db" / "seed" / "gaokao_school_48_url_registry.json"
OUTPUT_PATH = BASE_DIR / "infra" / "db" / "seed" / "gaokao_school_48_generated_tasks.json"
GAOKAO_API_URL = "https://api-gaokao.zjzw.cn/apidata/web"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_years(value: str | None, meta: dict[str, Any]) -> list[int]:
    if value:
        if "-" in value:
            start, end = value.split("-", 1)
            return list(range(int(start), int(end) + 1))
        return sorted({int(item.strip()) for item in value.split(",") if item.strip()}, reverse=True)

    all_years: set[int] = set()
    for years in meta["province_score"]["province_years"].values():
        all_years.update(int(year) for year in years)
    for years in meta["special_score"]["province_years"].values():
        all_years.update(int(year) for year in years)
    return sorted(all_years, reverse=True)[:5]


def lookup_name(lookup: dict[str, Any], value: int, fallback: str) -> str:
    found = lookup.get(str(value)) or lookup.get(value)
    if isinstance(found, dict):
        return str(found.get("name") or fallback)
    return fallback


def province_info(meta: dict[str, Any], province_id: int) -> dict[str, str]:
    found = meta["province_code_map"].get(str(province_id), {})
    return {
        "name": str(found.get("name") or province_id),
        "slug": str(found.get("slug") or f"p{province_id}"),
    }


def make_search_text(*parts: Any) -> str:
    return " ".join(str(part) for part in parts if part not in (None, ""))[:8192]


def build_province_score_task(
    *,
    meta: dict[str, Any],
    province_id: int,
    year: int,
    type_id: int,
    status: str,
) -> dict[str, Any]:
    school_id = int(meta["school_id"])
    school_name = meta["school_name"]
    province = province_info(meta, province_id)
    type_name = lookup_name(meta["lookup"]["type_by_id"], type_id, f"科类{type_id}")
    body = {
        "school_id": str(school_id),
        "uri": "v1/school/province_score",
        "platform": "2",
        "local_province_id": str(province_id),
        "local_type_id": str(type_id),
        "year": str(year),
        "page": 1,
        "size": 20,
    }
    return {
        "url_id": f"school-{school_id}-province-score-api-{year}-{province['slug']}-t{type_id}",
        "school_id": school_id,
        "school_name": school_name,
        "source_name": "gaokao.cn",
        "page_type": "province_score_api",
        "source_kind": "api_task",
        "url": GAOKAO_API_URL,
        "http_method": "POST",
        "request_params_json": body,
        "request_body_json": body,
        "request_headers_json": {},
        "content_format": "json",
        "province_id": province_id,
        "province_name": province["name"],
        "year": year,
        "subject_type_id": type_id,
        "subject_type_name": type_name,
        "status": status,
        "priority": 300 + (year % 100),
        "discovered_from": "data/meta/bupt_meta.json",
        "notes": f"自动生成任务：{province['name']} {year} {type_name} 分省线，全量分页抓取。",
        "search_text": make_search_text(school_name, province["name"], year, type_name, "分省线", "province_score", "api_task"),
    }


def build_special_score_task(
    *,
    meta: dict[str, Any],
    province_id: int,
    year: int,
    type_id: int,
    batch_id: int,
    status: str,
) -> dict[str, Any]:
    school_id = int(meta["school_id"])
    school_name = meta["school_name"]
    province = province_info(meta, province_id)
    type_name = lookup_name(meta["lookup"]["type_by_id"], type_id, f"科类{type_id}")
    batch_name = lookup_name(meta["lookup"]["batch_by_id"], batch_id, f"批次{batch_id}")
    body = {
        "school_id": str(school_id),
        "uri": "v1/school/special_score",
        "platform": "2",
        "local_province_id": str(province_id),
        "local_type_id": str(type_id),
        "local_batch_id": str(batch_id),
        "year": str(year),
        "page": 1,
        "size": 20,
        "like_spname": "",
        "sg_xuanke": "",
        "special_group": "",
    }
    return {
        "url_id": f"school-{school_id}-special-score-api-{year}-{province['slug']}-t{type_id}-b{batch_id}",
        "school_id": school_id,
        "school_name": school_name,
        "source_name": "gaokao.cn",
        "page_type": "special_score_api",
        "source_kind": "api_task",
        "url": GAOKAO_API_URL,
        "http_method": "POST",
        "request_params_json": body,
        "request_body_json": body,
        "request_headers_json": {},
        "content_format": "json",
        "province_id": province_id,
        "province_name": province["name"],
        "year": year,
        "subject_type_id": type_id,
        "subject_type_name": type_name,
        "batch_id": batch_id,
        "batch_name": batch_name,
        "status": status,
        "priority": 200 + (year % 100),
        "discovered_from": "data/meta/bupt_meta.json",
        "notes": f"自动生成任务：{province['name']} {year} {type_name} {batch_name} 专业分；全量抓取时会用 special_plan 和专业名搜索补全。",
        "search_text": make_search_text(school_name, province["name"], year, type_name, batch_name, "专业分", "special_score", "api_task"),
    }


def generate_tasks(meta: dict[str, Any], years: list[int], status: str) -> list[dict[str, Any]]:
    allowed_years = set(years)
    tasks: list[dict[str, Any]] = []

    for key, type_ids in meta["province_score"]["province_year_types"].items():
        province_id_text, year_text = key.split("_")
        province_id = int(province_id_text)
        year = int(year_text)
        if year not in allowed_years:
            continue
        for type_id in type_ids:
            tasks.append(
                build_province_score_task(
                    meta=meta,
                    province_id=province_id,
                    year=year,
                    type_id=int(type_id),
                    status=status,
                )
            )

    for key, batch_ids in meta["special_score"]["province_year_batches"].items():
        province_id_text, year_text, type_id_text = key.split("_")
        province_id = int(province_id_text)
        year = int(year_text)
        type_id = int(type_id_text)
        if year not in allowed_years:
            continue
        for batch_id in batch_ids:
            tasks.append(
                build_special_score_task(
                    meta=meta,
                    province_id=province_id,
                    year=year,
                    type_id=type_id,
                    batch_id=int(batch_id),
                    status=status,
                )
            )

    tasks.sort(key=lambda item: (int(item["year"]), int(item.get("priority", 0)), item["url_id"]), reverse=True)
    return tasks


def task_business_key(task: dict[str, Any]) -> tuple[Any, ...]:
    return (
        task.get("page_type"),
        task.get("province_id"),
        task.get("year"),
        task.get("subject_type_id"),
        task.get("batch_id"),
    )


def existing_seed_task_keys() -> set[tuple[Any, ...]]:
    if not BASE_REGISTRY_PATH.exists():
        return set()
    payload = read_json(BASE_REGISTRY_PATH)
    return {
        task_business_key(item)
        for item in payload
        if str(item.get("source_kind", "")).endswith("_task")
    }


def remove_existing_seed_tasks(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    existing_keys = existing_seed_task_keys()
    if not existing_keys:
        return tasks
    return [task for task in tasks if task_business_key(task) not in existing_keys]


def summarize(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    by_type: dict[str, int] = {}
    by_year: dict[str, int] = {}
    for task in tasks:
        by_type[task["page_type"]] = by_type.get(task["page_type"], 0) + 1
        by_year[str(task["year"])] = by_year.get(str(task["year"]), 0) + 1
    return {
        "total": len(tasks),
        "by_type": dict(sorted(by_type.items())),
        "by_year": dict(sorted(by_year.items(), reverse=True)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="根据本地掌上高考元数据生成可执行 URL registry 任务")
    parser.add_argument("--years", help="年份范围，例如 2021-2025；不传则取元数据中最近 5 年")
    parser.add_argument("--status", default="pending")
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    parser.add_argument("--include-existing-seed-tasks", action="store_true", help="不跳过基础 seed 中已经存在的 api_task")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    meta = read_json(META_PATH)
    years = parse_years(args.years, meta)
    tasks = generate_tasks(meta, years, args.status)
    if not args.include_existing_seed_tasks:
        tasks = remove_existing_seed_tasks(tasks)
    print("生成任务统计:")
    print(json.dumps(summarize(tasks), ensure_ascii=False, indent=2))
    print("前 5 条任务:")
    print(json.dumps(tasks[:5], ensure_ascii=False, indent=2))

    if args.dry_run:
        return

    write_json(args.output, tasks)
    print(f"已写入: {args.output}")


if __name__ == "__main__":
    main()
