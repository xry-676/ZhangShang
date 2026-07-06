from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from pymilvus import MilvusClient


load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent
MAX_TEXT_LENGTH = 30000
MAX_JSON_PREVIEW_LENGTH = 20000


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


def get_registry_item(client: MilvusClient, url_id: str) -> dict[str, Any]:
    rows = client.query(
        collection_name="gaokao_url_registry",
        filter=f'url_id == "{url_id}"',
        limit=1,
        output_fields=[
            "url_id",
            "school_id",
            "school_name",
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
        ],
    )
    if not rows:
        raise RuntimeError(f"未找到 url_id={url_id} 的链接记录")
    return rows[0]


def clean_html_text(html: str) -> str:
    text = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.IGNORECASE)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_title(html: str) -> str:
    match = re.search(r"<title>(.*?)</title>", html, flags=re.IGNORECASE | re.DOTALL)
    if not match:
        return ""
    return re.sub(r"\s+", " ", match.group(1)).strip()


def truncate_text(value: str | None, limit: int = MAX_TEXT_LENGTH) -> str | None:
    if value is None:
        return None
    if len(value) <= limit:
        return value
    return value[:limit] + "\n[TRUNCATED]"


def prepare_json_field(value: Any) -> tuple[Any, bool]:
    if value is None:
        return None, False
    serialized = json.dumps(value, ensure_ascii=False)
    if len(serialized) <= MAX_JSON_PREVIEW_LENGTH:
        return value, False
    return {
        "_truncated": True,
        "preview_text": serialized[:MAX_JSON_PREVIEW_LENGTH],
    }, True


def require_arg(value: Any, arg_name: str, uri: str) -> Any:
    if value is None:
        raise RuntimeError(f"{uri} 需要参数 {arg_name}")
    return value


def first_present(*values: Any) -> Any:
    for value in values:
        if value is not None and value != "":
            return value
    return None


def load_existing_meta_bundle() -> dict[str, Any]:
    meta_path = PROJECT_ROOT / "data" / "meta" / "bupt_meta.json"
    if not meta_path.exists():
        return {}
    return json.loads(meta_path.read_text(encoding="utf-8"))


def create_rate_limited_gaokao_client(base_client_class: type, delay_seconds: float) -> Any:
    class RateLimitedGaokaoClient(base_client_class):  # type: ignore[misc, valid-type]
        def __init__(self) -> None:
            super().__init__()
            self._request_delay_seconds = max(float(delay_seconds or 0), 0.0)
            self._last_request_finished_at = 0.0

        def call_school_api(self, payload: dict[str, Any]) -> dict[str, Any]:
            if self._request_delay_seconds > 0 and self._last_request_finished_at > 0:
                elapsed = time.monotonic() - self._last_request_finished_at
                wait_seconds = self._request_delay_seconds - elapsed
                if wait_seconds > 0:
                    time.sleep(wait_seconds)
            try:
                return super().call_school_api(payload)
            finally:
                self._last_request_finished_at = time.monotonic()

    return RateLimitedGaokaoClient()


def build_api_body(item: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    body = dict(item.get("request_body_json") or {})
    uri = body.get("uri", "")
    body.setdefault("platform", "2")
    body.setdefault("school_id", str(item["school_id"]))
    body.setdefault("autosign", "")
    province_id = first_present(args.province_id, item.get("province_id"), body.get("local_province_id"))
    type_id = first_present(args.type_id, item.get("subject_type_id"), body.get("local_type_id"))
    batch_id = first_present(args.batch_id, item.get("batch_id"), body.get("local_batch_id"))
    year = first_present(args.year, item.get("year"), body.get("year"))

    if uri == "v1/school/province_score":
        body.update(
            {
                "local_province_id": str(require_arg(province_id, "--province-id", uri)),
                "local_type_id": str(require_arg(type_id, "--type-id", uri)),
                "page": args.page,
                "size": args.size,
                "year": str(require_arg(year, "--year", uri)),
            }
        )
        return body

    if uri in {"v1/school/special_score", "v1/school/special_plan"}:
        body.update(
            {
                "like_spname": first_present(args.like_spname, body.get("like_spname"), ""),
                "local_batch_id": str(require_arg(batch_id, "--batch-id", uri)),
                "local_province_id": str(require_arg(province_id, "--province-id", uri)),
                "local_type_id": str(require_arg(type_id, "--type-id", uri)),
                "page": args.page,
                "size": args.size,
                "special_group": first_present(args.special_group, item.get("special_group"), body.get("special_group"), ""),
                "year": str(require_arg(year, "--year", uri)),
            }
        )
        if uri == "v1/school/special_score":
            body["sg_xuanke"] = first_present(args.sg_xuanke, body.get("sg_xuanke"), "")
        return body

    return body


def build_api_fetched(
    item: dict[str, Any],
    method: str,
    params: dict[str, Any],
    body: dict[str, Any],
    headers: dict[str, Any],
    response_json: dict[str, Any],
    *,
    metadata_extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    raw_text = json.dumps(response_json, ensure_ascii=False, indent=2)
    metadata_json = {
        "request_method": method,
        "params": params,
        "body": body,
        "headers": headers,
    }
    if metadata_extra:
        metadata_json.update(metadata_extra)
    return {
        "response_status": 200,
        "response_format": "json",
        "canonical_url": item["url"],
        "title": body.get("uri", ""),
        "raw_json": response_json,
        "raw_html": None,
        "raw_text": raw_text,
        "clean_text": raw_text,
        "metadata_json": metadata_json,
        "content_bytes": raw_text.encode("utf-8"),
    }


def fetch_all_api_via_existing_pipeline(item: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    import sys

    data_dir = PROJECT_ROOT / "data"
    sys.path.insert(0, str(data_dir))
    from gaokao_client import GaokaoClient  # type: ignore
    from sync_bupt_data import (  # type: ignore
        fetch_all_province_score_pages,
        fetch_all_special_plan_pages,
        fetch_all_special_score_pages,
        fetch_grouped_special_scores,
    )

    method = item.get("http_method", "GET").upper()
    params = item.get("request_params_json") or {}
    headers = item.get("request_headers_json") or {}
    body = build_api_body(item, args)
    uri = body.get("uri", "")
    client = create_rate_limited_gaokao_client(
        GaokaoClient,
        float(getattr(args, "request_delay_seconds", 0.8) or 0),
    )
    school_id = int(body["school_id"])
    province_id = int(require_arg(body.get("local_province_id"), "--province-id", uri))
    type_id = int(require_arg(body.get("local_type_id"), "--type-id", uri))
    year = int(require_arg(body.get("year"), "--year", uri))

    if uri == "v1/school/province_score":
        response_json = fetch_all_province_score_pages(
            client,
            school_id=school_id,
            province_id=province_id,
            type_id=type_id,
            year=year,
            page_size=args.size,
        )
        strategy = "fetch_all_province_score_pages"
    elif uri == "v1/school/special_score":
        meta_bundle = load_existing_meta_bundle()
        if meta_bundle:
            response_json = fetch_grouped_special_scores(
                client,
                school_id=school_id,
                province_id=province_id,
                type_id=type_id,
                batch_id=int(require_arg(body.get("local_batch_id"), "--batch-id", uri)),
                year=year,
                page_size=args.size,
                meta_bundle=meta_bundle,
            )
            strategy = "fetch_grouped_special_scores_with_plan_supplement"
        else:
            response_json = fetch_all_special_score_pages(
                client,
                school_id=school_id,
                province_id=province_id,
                type_id=type_id,
                batch_id=int(require_arg(body.get("local_batch_id"), "--batch-id", uri)),
                year=year,
                page_size=args.size,
            )
            strategy = "fetch_all_special_score_pages_with_plan_supplement"
    elif uri == "v1/school/special_plan":
        items = fetch_all_special_plan_pages(
            client,
            school_id=school_id,
            province_id=province_id,
            type_id=type_id,
            batch_id=int(require_arg(body.get("local_batch_id"), "--batch-id", uri)),
            year=year,
            page_size=args.size,
        )
        response_json = {
            "code": 0,
            "message": "success",
            "data": {
                "item": items,
                "numFound": len(items),
            },
        }
        strategy = "fetch_all_special_plan_pages"
    else:
        response_json = client.call_school_api(body)
        strategy = "single_call_fallback"

    body["page"] = "all"
    total_count, item_count = extract_response_page_stats(response_json)
    return build_api_fetched(
        item,
        method,
        params,
        body,
        headers,
        response_json,
        metadata_extra={
            "all_pages": True,
            "pagination_strategy": strategy,
            "total_count": total_count,
            "item_count": item_count,
        },
    )


def fetch_via_registry(item: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    url = item["url"]
    method = item.get("http_method", "GET").upper()
    params = item.get("request_params_json") or {}
    body = item.get("request_body_json") or {}
    headers = item.get("request_headers_json") or {}

    if "api-gaokao.zjzw.cn/apidata/web" in url:
        import sys

        sys.path.insert(0, str(PROJECT_ROOT))
        from data.gaokao_client import GaokaoClient  # type: ignore

        gaokao_client = create_rate_limited_gaokao_client(
            GaokaoClient,
            float(getattr(args, "request_delay_seconds", 0.8) or 0),
        )
        body = build_api_body(item, args)
        response_json = gaokao_client.call_school_api(body)
        return build_api_fetched(item, method, params, body, headers, response_json)

    response = requests.request(
        method=method,
        url=url,
        params=params,
        json=body if method == "POST" else None,
        headers=headers,
        timeout=60,
    )
    response.raise_for_status()
    content_type = response.headers.get("Content-Type", "")

    if "application/json" in content_type or item.get("content_format") == "json":
        response_json = response.json()
        raw_text = json.dumps(response_json, ensure_ascii=False, indent=2)
        title = body.get("uri", "") or params.get("uri", "") or ""
        return {
            "response_status": response.status_code,
            "response_format": "json",
            "canonical_url": response.url,
            "title": title,
            "raw_json": response_json,
            "raw_html": None,
            "raw_text": raw_text,
            "clean_text": raw_text,
            "metadata_json": {
                "response_headers": dict(response.headers),
            },
            "content_bytes": response.content,
        }

    html = response.text
    return {
        "response_status": response.status_code,
        "response_format": "html",
        "canonical_url": response.url,
        "title": extract_title(html),
        "raw_json": None,
        "raw_html": html,
        "raw_text": clean_html_text(html),
        "clean_text": clean_html_text(html),
        "metadata_json": {
            "response_headers": dict(response.headers),
        },
        "content_bytes": response.content,
    }


def extract_response_page_stats(raw_json: Any) -> tuple[int | None, int]:
    if not isinstance(raw_json, dict):
        return None, 0
    data = raw_json.get("data")
    if not isinstance(data, dict):
        return None, 0

    total = data.get("numFound")
    try:
        total_count = int(total) if total is not None else None
    except (TypeError, ValueError):
        total_count = None

    items = data.get("item")
    item_count = len(items) if isinstance(items, list) else 0
    return total_count, item_count


def extract_api_page_stats(fetched: dict[str, Any]) -> tuple[int | None, int]:
    return extract_response_page_stats(fetched.get("raw_json"))


def build_document_row(item: dict[str, Any], fetched: dict[str, Any]) -> dict[str, Any]:
    sha256 = hashlib.sha256(fetched["content_bytes"]).hexdigest()
    document_id = f"{item['url_id']}-{sha256[:16]}"
    fetched_at = datetime.now(timezone.utc).isoformat()
    raw_json_value, raw_json_truncated = prepare_json_field(fetched["raw_json"])
    raw_html_value = truncate_text(fetched["raw_html"])
    raw_text_value = truncate_text(fetched["raw_text"])
    clean_text_value = truncate_text(fetched["clean_text"]) or "empty"
    metadata_json = dict(fetched["metadata_json"] or {})
    metadata_json["raw_json_truncated"] = raw_json_truncated
    metadata_json["raw_html_truncated"] = fetched["raw_html"] is not None and raw_html_value != fetched["raw_html"]
    metadata_json["raw_text_truncated"] = fetched["raw_text"] is not None and raw_text_value != fetched["raw_text"]
    metadata_json["clean_text_truncated"] = fetched["clean_text"] is not None and clean_text_value != fetched["clean_text"]
    return {
        "document_id": document_id,
        "url_id": item["url_id"],
        "school_id": item["school_id"],
        "school_name": item["school_name"],
        "page_type": item["page_type"],
        "source_kind": item["source_kind"],
        "source_url": item["url"],
        "canonical_url": fetched["canonical_url"],
        "response_status": fetched["response_status"],
        "response_format": fetched["response_format"],
        "fetched_at": fetched_at,
        "content_sha256": sha256,
        "title": fetched["title"],
        "raw_json": raw_json_value,
        "raw_html": raw_html_value,
        "raw_text": raw_text_value,
        "clean_text": clean_text_value,
        "metadata_json": metadata_json,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="从 gaokao_url_registry 抓取一条记录并写入 gaokao_raw_document")
    parser.add_argument("--url-id", default="gaokao-province-dict")
    parser.add_argument("--province-id", type=int, help="省份 ID，例如北京是 11")
    parser.add_argument("--year", type=int, help="招生年份，例如 2025")
    parser.add_argument("--type-id", type=int, help="科类 ID，例如北京综合是 3")
    parser.add_argument("--batch-id", type=int, help="批次 ID，例如北京本科批是 14")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--size", type=int, default=20)
    parser.add_argument("--special-group", default="")
    parser.add_argument("--like-spname", default="")
    parser.add_argument("--sg-xuanke", default="")
    parser.add_argument("--all-pages", action="store_true", help="接口类 URL 自动抓取全部分页")
    parser.add_argument("--max-pages", type=int, default=50, help="分页抓取安全上限")
    parser.add_argument("--request-delay-seconds", type=float, default=0.8, help="掌上高考 API 内部请求间隔秒数")
    args = parser.parse_args()

    client = create_client()
    item = get_registry_item(client, args.url_id)

    if args.all_pages and "api-gaokao.zjzw.cn/apidata/web" in item["url"]:
        fetched = fetch_all_api_via_existing_pipeline(item, args)
        total_count, item_count = extract_api_page_stats(fetched)
        row = build_document_row(item, fetched)
        result = client.upsert(collection_name="gaokao_raw_document", data=[row])
        print(
            f"已聚合抓取全部分页，接口记录数={item_count}，总记录数={total_count}，"
            f"url_id={args.url_id}"
        )
        print(f"document_id={row['document_id']}")
        print(f"upsert 返回: {result}")
        return

    rows: list[dict[str, Any]] = []
    total_count: int | None = None
    fetched_count = 0
    start_page = args.page
    while True:
        fetched = fetch_via_registry(item, args)
        row = build_document_row(item, fetched)
        rows.append(row)

        page_total, item_count = extract_api_page_stats(fetched)
        if page_total is not None:
            total_count = page_total
        fetched_count += item_count
        print(
            f"page={args.page} 已抓取，接口记录数={item_count}，"
            f"累计记录数={fetched_count}，总记录数={total_count}"
        )

        if not args.all_pages:
            break
        if total_count is not None and fetched_count >= total_count:
            break
        if item_count == 0:
            break
        if args.page - start_page + 1 >= args.max_pages:
            raise RuntimeError(f"分页数量超过安全上限: {args.max_pages}")
        args.page += 1

    result = client.upsert(collection_name="gaokao_raw_document", data=rows)
    print(f"已抓取并写入 {len(rows)} 条 raw_document，url_id={args.url_id}")
    for row in rows:
        print(f"document_id={row['document_id']}")
    print(f"upsert 返回: {result}")


if __name__ == "__main__":
    main()
